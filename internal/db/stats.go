package db

import (
	"context"
	"database/sql"
	"fmt"
	"time"
)

// RecomputeStats aggregates events into hourly/daily/weekly/monthly buckets for the given window [from, to).
// The caller can choose the window (예: 최근 31일 등). Buckets outside the window are untouched.
func RecomputeStats(ctx context.Context, db *sql.DB, from, to time.Time) error {
	buckets := []struct {
		table string
		trunc string
	}{
		{"parking_stats_hour", "hour"},
		{"parking_stats_day", "day"},
		{"parking_stats_week", "week"},
		{"parking_stats_month", "month"},
	}
	for _, b := range buckets {
		if err := upsertStats(ctx, db, b.table, b.trunc, from, to); err != nil {
			return err
		}
	}
	return nil
}

// UpdateStatsBucket aggregates events into a single bucket table for [from, to).
func UpdateStatsBucket(ctx context.Context, db *sql.DB, bucket string, from, to time.Time) error {
	table, trunc, err := statsTableAndTrunc(bucket)
	if err != nil {
		return err
	}
	return upsertStats(ctx, db, table, trunc, from, to)
}

func upsertStats(ctx context.Context, db *sql.DB, table, trunc string, from, to time.Time) error {
	// entry_count: parking_in, exit_count: parking_out_request, payment_*: payment_result status
	// discount_count: parking_in with is_discount_car=true
	q := fmt.Sprintf(`
WITH agg AS (
  SELECT
    parking_lot_id,
    date_trunc('%[1]s', event_time) AS bucket_start,
    COUNT(*) FILTER (WHERE event_type = 'parking_in') AS entry_count,
    COUNT(*) FILTER (WHERE event_type = 'parking_out_request') AS exit_count,
    COUNT(*) FILTER (WHERE event_type = 'payment_result' AND status = 1) AS payment_success_count,
    COUNT(*) FILTER (WHERE event_type = 'payment_result' AND status <> 1) AS payment_fail_count,
    COUNT(*) FILTER (WHERE event_type = 'parking_in' AND is_discount_car) AS discount_count
  FROM events
  WHERE event_time >= $1 AND event_time < $2
  GROUP BY 1, 2
)
INSERT INTO %[2]s (parking_lot_id, bucket_start, entry_count, exit_count, payment_success_count, payment_fail_count, discount_count)
SELECT parking_lot_id, bucket_start, entry_count, exit_count, payment_success_count, payment_fail_count, discount_count
FROM agg
ON CONFLICT (parking_lot_id, bucket_start) DO UPDATE SET
  entry_count = EXCLUDED.entry_count,
  exit_count = EXCLUDED.exit_count,
  payment_success_count = EXCLUDED.payment_success_count,
  payment_fail_count = EXCLUDED.payment_fail_count,
  discount_count = EXCLUDED.discount_count;
`, trunc, table)

	_, err := db.ExecContext(ctx, q, from, to)
	return err
}

type StatRow struct {
	BucketStart         time.Time `json:"bucket_start"`
	EntryCount          int       `json:"entry_count"`
	ExitCount           int       `json:"exit_count"`
	PaymentSuccessCount int       `json:"payment_success_count"`
	PaymentFailCount    int       `json:"payment_fail_count"`
	DiscountCount       int       `json:"discount_count"`
}

// GetStats returns stats for a lot and bucket table within [from, to), limited rows ordered desc by bucket_start.
func GetStats(ctx context.Context, db *sql.DB, lotID int64, bucket string, from, to time.Time, limit int) ([]StatRow, error) {
	table, err := statsTable(bucket)
	if err != nil {
		return nil, err
	}
	if limit <= 0 {
		limit = 200
	}
	q := fmt.Sprintf(`
SELECT bucket_start, entry_count, exit_count, payment_success_count, payment_fail_count, discount_count
FROM %s
WHERE parking_lot_id = $1 AND bucket_start >= $2 AND bucket_start < $3
ORDER BY bucket_start DESC
LIMIT %d
`, table, limit)
	rows, err := db.QueryContext(ctx, q, lotID, from, to)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var res []StatRow
	for rows.Next() {
		var r StatRow
		if err := rows.Scan(&r.BucketStart, &r.EntryCount, &r.ExitCount, &r.PaymentSuccessCount, &r.PaymentFailCount, &r.DiscountCount); err != nil {
			return nil, err
		}
		res = append(res, r)
	}
	return res, rows.Err()
}

func statsTable(bucket string) (string, error) {
	table, _, err := statsTableAndTrunc(bucket)
	return table, err
}

func statsTableAndTrunc(bucket string) (string, string, error) {
	switch bucket {
	case "hour":
		return "parking_stats_hour", "hour", nil
	case "day":
		return "parking_stats_day", "day", nil
	case "week":
		return "parking_stats_week", "week", nil
	case "month":
		return "parking_stats_month", "month", nil
	default:
		return "", "", fmt.Errorf("invalid bucket: %s", bucket)
	}
}

type LotStatRow struct {
	ParkingLotID        int64     `json:"parking_lot_id"`
	ParkingLotName      string    `json:"parking_lot_name"`
	BucketStart         time.Time `json:"bucket_start"`
	EntryCount          int       `json:"entry_count"`
	ExitCount           int       `json:"exit_count"`
	PaymentSuccessCount int       `json:"payment_success_count"`
	PaymentFailCount    int       `json:"payment_fail_count"`
	DiscountCount       int       `json:"discount_count"`
}

// GetAllLotStats returns aggregated stats for all lots for a bucket within [from, to).
func GetAllLotStats(ctx context.Context, db *sql.DB, bucket string, from, to time.Time, limit int) ([]LotStatRow, error) {
	table, err := statsTable(bucket)
	if err != nil {
		return nil, err
	}
	if limit <= 0 {
		limit = 200
	}
	q := fmt.Sprintf(`
SELECT s.parking_lot_id, pl.name, s.bucket_start,
       s.entry_count, s.exit_count, s.payment_success_count, s.payment_fail_count, s.discount_count
FROM %s s
JOIN parking_lots pl ON pl.id = s.parking_lot_id
WHERE s.bucket_start >= $1 AND s.bucket_start < $2
ORDER BY s.bucket_start DESC, s.parking_lot_id
LIMIT %d
`, table, limit)
	rows, err := db.QueryContext(ctx, q, from, to)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var res []LotStatRow
	for rows.Next() {
		var r LotStatRow
		if err := rows.Scan(&r.ParkingLotID, &r.ParkingLotName, &r.BucketStart, &r.EntryCount, &r.ExitCount, &r.PaymentSuccessCount, &r.PaymentFailCount, &r.DiscountCount); err != nil {
			return nil, err
		}
		res = append(res, r)
	}
	return res, rows.Err()
}
