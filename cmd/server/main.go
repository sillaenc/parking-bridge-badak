package main

import (
	"context"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"badak_control/internal/config"
	"badak_control/internal/db"
	"badak_control/internal/httpapi"
	"badak_control/internal/observability"
	"badak_control/internal/storage"
	"badak_control/internal/worker"
)

func main() {
	cfg := config.Load()
	logger := observability.NewLogger(cfg.AppEnv)

	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()

	sqlDB, err := db.Connect(ctx, cfg)
	if err != nil {
		logger.Println("failed to connect db:", err)
		os.Exit(1)
	}
	defer sqlDB.Close()

	store, err := storage.New(cfg.UploadBaseDir, cfg.UploadTmpDir, cfg.MaxUploadBytes, cfg.MaxUploadConcurrency)
	if err != nil {
		logger.Println("failed to init storage:", err)
		os.Exit(1)
	}

	// Start stats aggregator (periodic recompute for hour/day/week/month windows)
	aggregator := worker.NewStatsAggregator(sqlDB, logger, 5*time.Minute)
	go aggregator.Run(ctx)

	router := httpapi.NewRouter(httpapi.Deps{
		DB:      sqlDB,
		Storage: store,
		Config:  cfg,
		Logger:  logger,
	})

	srv := &http.Server{
		Addr:              cfg.HTTPAddr,
		Handler:           router,
		ReadTimeout:       cfg.ReadTimeout,
		ReadHeaderTimeout: cfg.ReadTimeout,
		WriteTimeout:      cfg.WriteTimeout,
		IdleTimeout:       cfg.IdleTimeout,
	}

	go func() {
		logger.Println("server starting on", cfg.HTTPAddr)
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			logger.Println("server error:", err)
			os.Exit(1)
		}
	}()

	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)
	<-quit

	logger.Println("shutting down...")
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := srv.Shutdown(shutdownCtx); err != nil {
		logger.Println("graceful shutdown failed:", err)
	}
	logger.Println("bye")
}
