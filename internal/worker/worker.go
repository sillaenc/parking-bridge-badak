package worker

import (
	"context"
)

// Worker placeholder for async job processing (image 검증/썸네일 등).
type Worker struct{}

func New() *Worker {
	return &Worker{}
}

func (w *Worker) Start(ctx context.Context) error {
	<-ctx.Done()
	return ctx.Err()
}
