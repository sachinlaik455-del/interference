package main

import (
	"context"
	"net/http"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/jackc/pgx/v5/pgxpool"
)

func PublicConfig(cfg Config) gin.HandlerFunc {
	return func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{
			"product": "Image Card",
			"profiles": []gin.H{
				{"name": "balanced", "label": "Balanced", "method": "encoder_attack",
					"description": "Shorter optimization at the reference perturbation bound.",
					"max_delta_8bit": 8, "iters": 250},
				{"name": "strong", "label": "Strong", "method": "encoder_attack",
					"description": "The reference PhotoGuard demo configuration.",
					"max_delta_8bit": 8, "iters": 1000},
				{"name": "research", "label": "Research", "method": "encoder_attack",
					"description": "Experimental: larger bound and longer optimization.",
					"max_delta_8bit": 13, "iters": 2000},
			},
			"limits": gin.H{
				"max_upload_mb": cfg.MaxUploadMB, "max_pixels": cfg.MaxPixels,
				"max_batch_files": cfg.MaxBatchFiles, "guest_max_files": cfg.GuestMaxFiles,
				"formats": []string{"JPEG", "PNG", "WebP"},
			},
			"guest":                 gin.H{"retention_hours": cfg.GuestRetentionH, "uploads_per_day": cfg.GuestUploadsDay},
			"account_retention_days": cfg.RetentionDays,
		})
	}
}

func Stats(pool *pgxpool.Pool) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		limits := limitsFor(cfg, user.Plan)
		var images int
		var storage int64
		if err := pool.QueryRow(c,
			`SELECT COUNT(*), COALESCE(SUM(size_bytes),0) FROM images WHERE user_id=$1 AND kind='original'`,
			user.ID).Scan(&images, &storage); err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		byStatus := gin.H{}
		rows, err := pool.Query(c,
			`SELECT status, COUNT(*) FROM jobs WHERE user_id=$1 GROUP BY status`, user.ID)
		if err == nil {
			defer rows.Close()
			for rows.Next() {
				var s string
				var n int
				if rows.Scan(&s, &n) == nil {
					byStatus[s] = n
				}
			}
		}
		var monthly int
		_ = pool.QueryRow(c,
			`SELECT COUNT(*) FROM jobs WHERE user_id=$1 AND created_at >= date_trunc('month', now())`,
			user.ID).Scan(&monthly)
		c.JSON(http.StatusOK, gin.H{
			"images": images, "storage_bytes": storage,
			"storage_quota_bytes": limits.StorageMB * 1024 * 1024,
			"jobs_by_status":      byStatus,
			"jobs_this_month":     monthly,
			"monthly_quota":       limits.MonthlyJobs,
			"plan":                user.Plan,
		})
	}
}

func Contact(pool *pgxpool.Pool, limiter *rateLimiter) gin.HandlerFunc {
	return func(c *gin.Context) {
		if !limiter.allow("contact:"+clientIP(c), 5, time.Hour) {
			failErr(c, errRateLimited)
			return
		}
		var body struct {
			Email   string `json:"email" binding:"required"`
			Message string `json:"message" binding:"required"`
		}
		if err := c.ShouldBindJSON(&body); err != nil || len(body.Email) < 5 || len(body.Message) < 10 {
			fail(c, 422, "invalid_request", "Email and a message of at least 10 characters are required.")
			return
		}
		if _, err := pool.Exec(c,
			`INSERT INTO contact_messages (email, message) VALUES ($1,$2)`,
			truncate(body.Email, 254), truncate(body.Message, 5000)); err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		c.JSON(http.StatusCreated, gin.H{"ok": true})
	}
}

func Health(pool *pgxpool.Pool, store *Storage) gin.HandlerFunc {
	return func(c *gin.Context) {
		checks := gin.H{"database": false, "storage": false}
		if err := pool.Ping(c); err == nil {
			checks["database"] = true
		}
		ctx, cancel := context.WithTimeout(c, 3*time.Second)
		defer cancel()
		exists, err := store.client.BucketExists(ctx, store.bucket)
		if err == nil && exists {
			checks["storage"] = true
		}
		ok := checks["database"] == true && checks["storage"] == true
		status := 200
		state := "ok"
		if !ok {
			status = 503
			state = "degraded"
		}
		c.JSON(status, gin.H{"status": state, "checks": checks})
	}
}
