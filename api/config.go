package main

import (
	"os"
	"strconv"
)

type Config struct {
	Host            string
	Port            string
	DatabaseURL     string
	S3Endpoint      string
	S3Bucket        string
	S3AccessKey     string
	S3SecretKey     string
	S3Secure        bool
	SessionTTLHours int
	GuestTTLHours   int

	MaxUploadMB     int
	MaxPixels       int
	MaxBatchFiles   int
	JobTimeoutMin   int
	MaxActiveJobs   int
	FreeMonthlyJobs int
	FreeStorageMB   int
	GuestMaxFiles   int
	GuestStorageMB  int
	GuestActiveJobs int
	GuestUploadsDay int
	RetentionDays   int
	GuestRetentionH int
	rateGuestCreate [2]int

	ModelID string

	SecureCookiesLog bool // informational: tokens are Bearer; cookies are not used
}

func envStr(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func envInt(key string, def int) int {
	if v := os.Getenv(key); v != "" {
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
		log.Error("invalid int env", "key", key, "value", v)
	}
	return def
}

func LoadConfig() Config {
	return Config{
		Host:            envStr("API_HOST", "127.0.0.1"),
		Port:            envStr("API_PORT", "8080"),
		DatabaseURL:     envStr("DATABASE_URL", "postgres://imagecard:imagecard@127.0.0.1:5433/imagecard?sslmode=disable"),
		S3Endpoint:      envStr("S3_ENDPOINT", "127.0.0.1:9000"),
		S3Bucket:        envStr("S3_BUCKET", "imagecard-private"),
		S3AccessKey:     envStr("S3_ACCESS_KEY", "imagecard"),
		S3SecretKey:     envStr("S3_SECRET_KEY", "imagecard-secret"),
		S3Secure:        envStr("S3_SECURE", "") == "1",
		SessionTTLHours: envInt("SESSION_TTL_HOURS", 14*24),
		GuestTTLHours:   envInt("GUEST_TOKEN_TTL_HOURS", 24),
		MaxUploadMB:     envInt("MAX_UPLOAD_MB", 20),
		MaxPixels:       envInt("MAX_PIXELS", 36_000_000),
		MaxBatchFiles:   envInt("MAX_BATCH_FILES", 8),
		JobTimeoutMin:   envInt("JOB_TIMEOUT_MINUTES", 40),
		MaxActiveJobs:   envInt("MAX_ACTIVE_JOBS", 4),
		FreeMonthlyJobs: envInt("FREE_MONTHLY_JOBS", 30),
		FreeStorageMB:   envInt("FREE_STORAGE_MB", 500),
		GuestMaxFiles:   envInt("GUEST_MAX_FILES", 2),
		GuestStorageMB:  envInt("GUEST_STORAGE_MB", 100),
		GuestActiveJobs: envInt("GUEST_ACTIVE_JOBS", 2),
		GuestUploadsDay: envInt("GUEST_UPLOADS_PER_DAY", 6),
		RetentionDays:   envInt("RETENTION_DAYS", 30),
		GuestRetentionH: envInt("GUEST_RETENTION_HOURS", 24),
		rateGuestCreate: [2]int{envInt("RATE_GUEST_CREATE", 6), 3600},
		ModelID:         envStr("SD_MODEL", "stable-diffusion-v1-5/stable-diffusion-v1-5"),
	}
}
