package worker

import (
	"context"
	"database/sql"
	"time"

	"badak_control/internal/db"
)

type Logger interface {
	Println(v ...any)
}

// StatsAggregator periodically recomputes stats tables for recent windows.
type StatsAggregator struct {
	db       *sql.DB
	log      Logger
	interval time.Duration
}

func NewStatsAggregator(db *sql.DB, log Logger, interval time.Duration) *StatsAggregator {
	if interval <= 0 {
		interval = 5 * time.Minute
	}
	return &StatsAggregator{db: db, log: log, interval: interval}
}

func (a *StatsAggregator) Run(ctx context.Context) {
	ticker := time.NewTicker(a.interval)
	defer ticker.Stop()

	a.computeOnce(ctx) // initial run

	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			a.computeOnce(ctx)
		}
	}
}

func (a *StatsAggregator) computeOnce(ctx context.Context) {
	now := time.Now().In(time.FixedZone("KST", 9*60*60))

	ranges := []struct {
		bucket string
		from   time.Time
		to     time.Time
	}{
		{"hour", now.Add(-48 * time.Hour).Truncate(time.Hour), now},
		{"day", now.AddDate(0, 0, -90), now},
		{"week", now.AddDate(0, 0, -365), now},
		{"month", now.AddDate(-2, 0, 0), now},
	}

	for _, r := range ranges {
		if err := db.UpdateStatsBucket(ctx, a.db, r.bucket, r.from, r.to); err != nil {
			a.log.Println("stats agg error", r.bucket, err)
		}
	}
}
