package config

import (
	"os"
	"strconv"
	"time"
)

// Config holds runtime configuration populated from environment variables with sensible defaults.
type Config struct {
	AppEnv               string
	HTTPAddr             string
	DatabaseURL          string
	DBMaxOpenConns       int
	DBMaxIdleConns       int
	UploadBaseDir        string
	UploadTmpDir         string
	MaxUploadBytes       int64
	MaxUploadConcurrency int
	RequestTimeout       time.Duration
	ReadTimeout          time.Duration
	WriteTimeout         time.Duration
	IdleTimeout          time.Duration
	HoldForUpload        time.Duration
	MaxUploadRetries     int
}

// Load reads environment variables and applies defaults where unspecified.
func Load() Config {
	return Config{
		AppEnv:               getEnv("APP_ENV", "dev"),
		HTTPAddr:             getEnv("HTTP_ADDR", ":8080"),
		DatabaseURL:          getEnv("DATABASE_URL", "postgres://user:pass@127.0.0.1:5432/app?sslmode=disable"),
		DBMaxOpenConns:       getEnvInt("DB_MAX_OPEN_CONNS", 20),
		DBMaxIdleConns:       getEnvInt("DB_MAX_IDLE_CONNS", 10),
		UploadBaseDir:        getEnv("UPLOAD_BASE_DIR", "/data/uploads"),
		UploadTmpDir:         getEnv("UPLOAD_TMP_DIR", "/data/uploads/tmp"),
		MaxUploadBytes:       getEnvInt64("MAX_UPLOAD_BYTES", 1_500_000), // 1.5MB
		MaxUploadConcurrency: getEnvInt("MAX_UPLOAD_CONCURRENCY", 20),
		RequestTimeout:       getEnvDuration("REQUEST_TIMEOUT_MS", 15_000),
		ReadTimeout:          getEnvDuration("READ_TIMEOUT_MS", 15_000),
		WriteTimeout:         getEnvDuration("WRITE_TIMEOUT_MS", 15_000),
		IdleTimeout:          getEnvDuration("IDLE_TIMEOUT_MS", 60_000),
		HoldForUpload:        getEnvDuration("HOLD_FOR_UPLOAD_MS", 5_000),
		MaxUploadRetries:     getEnvInt("MAX_UPLOAD_RETRIES", 10),
	}
}

func getEnv(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func getEnvInt(key string, def int) int {
	if v := os.Getenv(key); v != "" {
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
	}
	return def
}

func getEnvInt64(key string, def int64) int64 {
	if v := os.Getenv(key); v != "" {
		if n, err := strconv.ParseInt(v, 10, 64); err == nil {
			return n
		}
	}
	return def
}

// getEnvDuration reads milliseconds and converts to Duration.
func getEnvDuration(key string, defMillis int64) time.Duration {
	if v := os.Getenv(key); v != "" {
		if n, err := strconv.ParseInt(v, 10, 64); err == nil {
			return time.Duration(n) * time.Millisecond
		}
	}
	return time.Duration(defMillis) * time.Millisecond
}
