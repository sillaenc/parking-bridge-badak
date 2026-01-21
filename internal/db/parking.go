package db

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"time"
)

var (
	ErrDeviceNotFound = errors.New("parking device not found")
	ErrClientNotFound = errors.New("client not found for device")
)

type ParkingDevice struct {
	ID           int64
	ParkingLotID int64
	DeviceCode   string
}

type LotOccupancy struct {
	LotID             int64
	Name              string
	Address           string
	TotalDevices      int
	OccupiedDevices   int
	DiscountedDevices int
}

type DeviceState struct {
	ID             int64      `json:"id"`
	DeviceCode     string     `json:"device_code"`
	IsOccupied     bool       `json:"is_occupied"`
	OccupiedSince  *time.Time `json:"occupied_since,omitempty"`
	PlateNumber    *string    `json:"plate_number,omitempty"`
	StartedAt      *time.Time `json:"started_at,omitempty"`
	IsDiscountCar  bool       `json:"is_discount_car"`
	ParkingLotID   int64      `json:"parking_lot_id"`
	ParkingLotName string     `json:"parking_lot_name,omitempty"`
}

type PricingRule struct {
	ParkingLotID int64 `json:"parking_lot_id"`
	BaseMinutes  int   `json:"base_minutes"`
	BasePrice    int   `json:"base_price"`
	StepMinutes  int   `json:"step_minutes"`
	StepPrice    int   `json:"step_price"`
	DailyMax     *int  `json:"daily_max,omitempty"`
}

func CreateParkingLot(ctx context.Context, db *sql.DB, name, address string) (int64, error) {
	var id int64
	err := db.QueryRowContext(ctx, `
		INSERT INTO parking_lots (name, address)
		VALUES ($1, $2)
		RETURNING id
	`, name, address).Scan(&id)
	return id, err
}

func UpdateParkingLot(ctx context.Context, db *sql.DB, id int64, name, address string) error {
	res, err := db.ExecContext(ctx, `
		UPDATE parking_lots
		SET name=$2, address=$3
		WHERE id=$1
	`, id, name, address)
	if err != nil {
		return err
	}
	affected, _ := res.RowsAffected()
	if affected == 0 {
		return sql.ErrNoRows
	}
	return nil
}

func DeleteParkingLot(ctx context.Context, db *sql.DB, id int64) error {
	res, err := db.ExecContext(ctx, `DELETE FROM parking_lots WHERE id=$1`, id)
	if err != nil {
		return err
	}
	affected, _ := res.RowsAffected()
	if affected == 0 {
		return sql.ErrNoRows
	}
	return nil
}

func CreateParkingDevice(ctx context.Context, db *sql.DB, lotID int64, deviceCode string) (int64, error) {
	var id int64
	err := db.QueryRowContext(ctx, `
		INSERT INTO parking_devices (parking_lot_id, device_code)
		VALUES ($1, $2)
		RETURNING id
	`, lotID, deviceCode).Scan(&id)
	return id, err
}

func UpdateParkingDevice(ctx context.Context, db *sql.DB, id int64, lotID int64, deviceCode string) error {
	res, err := db.ExecContext(ctx, `
		UPDATE parking_devices
		SET parking_lot_id=$2, device_code=$3
		WHERE id=$1
	`, id, lotID, deviceCode)
	if err != nil {
		return err
	}
	affected, _ := res.RowsAffected()
	if affected == 0 {
		return sql.ErrNoRows
	}
	return nil
}

func DeleteParkingDevice(ctx context.Context, db *sql.DB, id int64) error {
	res, err := db.ExecContext(ctx, `DELETE FROM parking_devices WHERE id=$1`, id)
	if err != nil {
		return err
	}
	affected, _ := res.RowsAffected()
	if affected == 0 {
		return sql.ErrNoRows
	}
	return nil
}

func ListLotOccupancy(ctx context.Context, db *sql.DB) ([]LotOccupancy, error) {
	rows, err := db.QueryContext(ctx, `
		SELECT pl.id, pl.name, pl.address,
		       COUNT(pd.id) AS total_devices,
		       COUNT(*) FILTER (WHERE pd.is_occupied) AS occupied_devices,
		       COUNT(*) FILTER (WHERE pd.is_occupied AND pd.is_discount_car) AS discount_devices
		FROM parking_lots pl
		LEFT JOIN parking_devices pd ON pd.parking_lot_id = pl.id
		GROUP BY pl.id, pl.name, pl.address
		ORDER BY pl.id
	`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var result []LotOccupancy
	for rows.Next() {
		var r LotOccupancy
		if err := rows.Scan(&r.LotID, &r.Name, &r.Address, &r.TotalDevices, &r.OccupiedDevices, &r.DiscountedDevices); err != nil {
			return nil, err
		}
		result = append(result, r)
	}
	return result, rows.Err()
}

func ListDevicesByLot(ctx context.Context, db *sql.DB, lotID int64) ([]DeviceState, error) {
	rows, err := db.QueryContext(ctx, `
		SELECT pd.id, pd.device_code, pd.is_occupied, pd.occupied_since, pd.plate_number,
		       pd.started_at, pd.is_discount_car, pd.parking_lot_id, pl.name
		FROM parking_devices pd
		JOIN parking_lots pl ON pl.id = pd.parking_lot_id
		WHERE pd.parking_lot_id = $1
		ORDER BY pd.device_code
	`, lotID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var result []DeviceState
	for rows.Next() {
		var r DeviceState
		if err := rows.Scan(&r.ID, &r.DeviceCode, &r.IsOccupied, &r.OccupiedSince, &r.PlateNumber, &r.StartedAt, &r.IsDiscountCar, &r.ParkingLotID, &r.ParkingLotName); err != nil {
			return nil, err
		}
		result = append(result, r)
	}
	return result, rows.Err()
}

func GetPricing(ctx context.Context, db *sql.DB, lotID int64) (PricingRule, error) {
	var pr PricingRule
	var dailyMax sql.NullInt64
	err := db.QueryRowContext(ctx, `
		SELECT parking_lot_id, base_minutes, base_price, step_minutes, step_price, daily_max
		FROM pricing_rules
		WHERE parking_lot_id=$1
	`, lotID).Scan(&pr.ParkingLotID, &pr.BaseMinutes, &pr.BasePrice, &pr.StepMinutes, &pr.StepPrice, &dailyMax)
	if err != nil {
		return pr, err
	}
	if dailyMax.Valid {
		v := int(dailyMax.Int64)
		pr.DailyMax = &v
	}
	return pr, nil
}

func UpsertPricing(ctx context.Context, db *sql.DB, pr PricingRule) error {
	_, err := db.ExecContext(ctx, `
		INSERT INTO pricing_rules (parking_lot_id, base_minutes, base_price, step_minutes, step_price, daily_max)
		VALUES ($1, $2, $3, $4, $5, $6)
		ON CONFLICT (parking_lot_id) DO UPDATE SET
		  base_minutes = EXCLUDED.base_minutes,
		  base_price   = EXCLUDED.base_price,
		  step_minutes = EXCLUDED.step_minutes,
		  step_price   = EXCLUDED.step_price,
		  daily_max    = EXCLUDED.daily_max,
		  updated_at   = now()
	`, pr.ParkingLotID, pr.BaseMinutes, pr.BasePrice, pr.StepMinutes, pr.StepPrice, pr.DailyMax)
	return err
}

// Resolve client_id (from clients.device_id) and parking device info.
func resolveIDs(ctx context.Context, tx *sql.Tx, deviceCode string) (clientID int64, pd ParkingDevice, err error) {
	row := tx.QueryRowContext(ctx, `SELECT id FROM clients WHERE device_id=$1`, deviceCode)
	if err = row.Scan(&clientID); err != nil {
		if errors.Is(err, sql.ErrNoRows) {
			return 0, pd, ErrClientNotFound
		}
		return 0, pd, err
	}

	row = tx.QueryRowContext(ctx, `SELECT id, parking_lot_id, device_code FROM parking_devices WHERE device_code=$1`, deviceCode)
	if err = row.Scan(&pd.ID, &pd.ParkingLotID, &pd.DeviceCode); err != nil {
		if errors.Is(err, sql.ErrNoRows) {
			return 0, pd, ErrDeviceNotFound
		}
		return 0, pd, err
	}
	return clientID, pd, nil
}

type EnterParams struct {
	DeviceCode    string
	EventTime     time.Time
	PlateNumber   string
	IsDiscountCar bool
	Payload       map[string]any
}

func RecordEntry(ctx context.Context, db *sql.DB, p EnterParams) (int64, error) {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return 0, err
	}
	defer func() {
		_ = tx.Rollback()
	}()

	clientID, pd, err := resolveIDs(ctx, tx, p.DeviceCode)
	if err != nil {
		return 0, err
	}

	if _, err = tx.ExecContext(ctx, `
		UPDATE parking_devices
		SET is_occupied=TRUE,
		    occupied_since=$2,
		    plate_number=$3,
		    started_at=$2,
		    is_discount_car=$4,
		    updated_at=now()
		WHERE id=$1
	`, pd.ID, p.EventTime, p.PlateNumber, p.IsDiscountCar); err != nil {
		return 0, err
	}

	payloadBytes, _ := json.Marshal(p.Payload)
	var eventID int64
	if err := tx.QueryRowContext(ctx, `
		INSERT INTO events (client_id, event_type, event_time, payload, file_id, status, device_id, parking_lot_id, parking_device_id, is_discount_car)
		VALUES ($1, 'parking_in', $2, $3, NULL, 0, $4, $5, $6, $7)
		RETURNING id
	`, clientID, p.EventTime, payloadBytes, p.DeviceCode, pd.ParkingLotID, pd.ID, p.IsDiscountCar).Scan(&eventID); err != nil {
		return 0, err
	}

	if err := tx.Commit(); err != nil {
		return 0, err
	}
	return eventID, nil
}

type ExitRequestParams struct {
	DeviceCode string
	EventTime  time.Time
	Payload    map[string]any
}

func RecordExitRequest(ctx context.Context, db *sql.DB, p ExitRequestParams) (int64, error) {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return 0, err
	}
	defer func() { _ = tx.Rollback() }()

	clientID, pd, err := resolveIDs(ctx, tx, p.DeviceCode)
	if err != nil {
		return 0, err
	}

	payloadBytes, _ := json.Marshal(p.Payload)
	var eventID int64
	if err := tx.QueryRowContext(ctx, `
		INSERT INTO events (client_id, event_type, event_time, payload, status, device_id, parking_lot_id, parking_device_id, is_discount_car)
		VALUES ($1, 'parking_out_request', $2, $3, 0, $4, $5, $6, FALSE)
		RETURNING id
	`, clientID, p.EventTime, payloadBytes, p.DeviceCode, pd.ParkingLotID, pd.ID).Scan(&eventID); err != nil {
		return 0, err
	}

	if err := tx.Commit(); err != nil {
		return 0, err
	}
	return eventID, nil
}

type PaymentResultParams struct {
	DeviceCode string
	EventTime  time.Time
	Success    bool
	Payload    map[string]any
}

func RecordPaymentResult(ctx context.Context, db *sql.DB, p PaymentResultParams) (int64, error) {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return 0, err
	}
	defer func() { _ = tx.Rollback() }()

	clientID, pd, err := resolveIDs(ctx, tx, p.DeviceCode)
	if err != nil {
		return 0, err
	}

	status := 0
	if p.Success {
		status = 1
	}

	if p.Success {
		if _, err := tx.ExecContext(ctx, `
			UPDATE parking_devices
			SET is_occupied=FALSE,
			    occupied_since=NULL,
			    plate_number=NULL,
			    started_at=NULL,
			    is_discount_car=FALSE,
			    updated_at=now()
			WHERE id=$1
		`, pd.ID); err != nil {
			return 0, err
		}
	}

	payloadBytes, _ := json.Marshal(p.Payload)
	var eventID int64
	if err := tx.QueryRowContext(ctx, `
		INSERT INTO events (client_id, event_type, event_time, payload, status, device_id, parking_lot_id, parking_device_id, is_discount_car)
		VALUES ($1, 'payment_result', $2, $3, $4, $5, $6, $7, FALSE)
		RETURNING id
	`, clientID, p.EventTime, payloadBytes, status, p.DeviceCode, pd.ParkingLotID, pd.ID).Scan(&eventID); err != nil {
		return 0, err
	}

	if err := tx.Commit(); err != nil {
		return 0, err
	}
	return eventID, nil
}
