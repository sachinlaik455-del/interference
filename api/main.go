package main

import (
	"context"
	"fmt"
	"strings"
	"log/slog"
	"net/http"
	"os"
	"strconv"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/jackc/pgx/v5/pgxpool"

	"github.com/minio/minio-go/v7"
)

var (
	log    = slog.New(slog.NewJSONHandler(os.Stdout, nil))
	cfg    Config
	pool   *pgxpool.Pool
	store  *Storage
	limits *rateLimiter
)

func logEvent(c *gin.Context, event string, kv ...any) {
	fields := []any{"event", event, "request_id", c.GetString("request_id")}
	fields = append(fields, kv...)
	log.Info("event", fields...)
}

func main() {
	cfg = LoadConfig()
	gin.SetMode(gin.ReleaseMode)
	log.Info("Image Card API starting", "port", cfg.Port, "s3", cfg.S3Endpoint)

	if err := run(); err != nil {
		log.Error("startup failed", "error", err.Error())
		os.Exit(1)
	}
}

func run() error {
	var err error
	pool, err = pgxpool.New(context.Background(), cfg.DatabaseURL)
	if err != nil {
		return fmt.Errorf("postgres: %w", err)
	}
	defer pool.Close()
	if err := ensureDatabase(); err != nil {
		return fmt.Errorf("database bootstrap: %w", err)
	}
	if err := runMigrations(context.Background(), pool); err != nil {
		return fmt.Errorf("migrations: %w", err)
	}
	store, err = NewStorage(cfg)
	if err != nil {
		return fmt.Errorf("storage: %w", err)
	}
	limits = newRateLimiter()

	r := gin.New()
	r.Use(gin.Recovery(), requestID(), jsonLogger())

	r.GET("/healthz", Health(pool, store))

	v1 := r.Group("/api/v1")
	v1.GET("/public-config", PublicConfig(cfg))
	v1.POST("/contact", Contact(pool, limits))

	auth := v1.Group("/auth")
	{
		auth.POST("/guest", GuestAuth(pool, limits, cfg))
		auth.POST("/register", Register(pool, limits, cfg))
		auth.POST("/token", Login(pool, limits, cfg))
	}
	authed := v1.Group("")
	authed.Use(AuthMiddleware(pool))
	{
		authed.GET("/auth/me", Me(pool))
		authed.PUT("/auth/password", ChangePassword(pool, limits))
		authed.DELETE("/auth/account", DeleteAccount(pool, limits, store))
		authed.POST("/images", UploadImages(pool, store, limits, cfg))
		authed.GET("/images", ListImages(pool))
		authed.GET("/images/:image_id/content", ImageContent(pool, store))
		authed.GET("/images/:image_id/download-url", DownloadURL(pool, store))
		authed.GET("/images/:image_id", ImageDetail(pool))
		authed.DELETE("/images/:image_id", DeleteImage(pool, store))
		authed.POST("/jobs", CreateJob(pool, limits, cfg))
		authed.GET("/jobs", ListJobs(pool))
		authed.GET("/jobs/:job_id", GetJob(pool))
		authed.GET("/jobs/:job_id/report", JobReport(pool))
		authed.POST("/jobs/:job_id/cancel", CancelJob(pool))
		authed.POST("/jobs/:job_id/retry", RetryJob(pool))
		authed.DELETE("/jobs/:job_id", DeleteJob(pool, store))
		authed.GET("/stats", Stats(pool))
		authed.GET("/config", ConfigRoute(cfg))
	}

	srv := &http.Server{
		Addr:              cfg.Host + ":" + cfg.Port,
		Handler:           r,
		ReadHeaderTimeout: 15 * time.Second,
	}
	log.Info("listening", "addr", srv.Addr)
	return srv.ListenAndServe()
}

func requestID() gin.HandlerFunc {
	return func(c *gin.Context) {
		id := strconv.FormatInt(time.Now().UnixNano(), 36)
		c.Set("request_id", id)
		c.Header("X-Request-Id", id)
		c.Next()
	}
}

func jsonLogger() gin.HandlerFunc {
	return func(c *gin.Context) {
		start := time.Now()
		c.Next()
		log.Info("http",
			"request_id", c.GetString("request_id"),
			"method", c.Request.Method,
			"path", c.Request.URL.Path,
			"status", c.Writer.Status(),
			"ms", time.Since(start).Milliseconds(),
		)
	}
}

// ensureDatabase creates the application database when connecting to a fresh cluster.
func ensureDatabase() error {
	// Parse the DSN, replace the dbname with postgres, create the target DB if missing.
	dsn := cfg.DatabaseURL
	target := "imagecard"
	if i := indexOfParam(dsn, "dbname"); i >= 0 {
		target = paramValue(dsn[i:])
	}
	adminDSN := replaceDBName(dsn, "postgres")
	admin, err := pgxpool.New(context.Background(), adminDSN)
	if err != nil {
		return err
	}
	defer admin.Close()
	var exists bool
	if err := admin.QueryRow(context.Background(),
		`SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname=$1)`, target).Scan(&exists); err != nil {
		return err
	}
	if !exists {
		if _, err := admin.Exec(context.Background(), `CREATE DATABASE `+target); err != nil {
			return err
		}
	}
	return nil
}

func indexOfParam(dsn, key string) int {
	return strings.Index(strings.ToLower(dsn), strings.ToLower(key+"="))
}

func paramValue(dsnSub string) string {
	eq := strings.Index(dsnSub, "=")
	if eq < 0 {
		return ""
	}
	rest := dsnSub[eq+1:]
	if sp := strings.Index(rest, " "); sp >= 0 {
		return rest[:sp]
	}
	return rest
}

func replaceDBName(dsn, newDB string) string {
	i := indexOfParam(dsn, "dbname")
	if i < 0 {
		return dsn
	}
	val := paramValue(dsn[i:])
	return dsn[:i] + "dbname=" + newDB + dsn[i+len("dbname=")+len(val):]
}

var _ = minio.PutObjectOptions{}
