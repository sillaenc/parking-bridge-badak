package httpapi

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"strconv"
	"time"

	"badak_control/internal/config"
	"badak_control/internal/db"
	"badak_control/internal/storage"

	"github.com/go-chi/chi/v5"
	"github.com/go-chi/chi/v5/middleware"
)

// Deps groups constructor dependencies.
type Deps struct {
	DB      *sql.DB
	Storage *storage.Storage
	Config  config.Config
	Logger  Logger
}

// Logger is a minimal logger interface to keep it framework-agnostic.
type Logger interface {
	Println(v ...any)
}

// NewRouter builds the HTTP router with all endpoints and middleware.
func NewRouter(deps Deps) http.Handler {
	s := &Server{
		db:      deps.DB,
		storage: deps.Storage,
		cfg:     deps.Config,
		log:     deps.Logger,
	}

	r := chi.NewRouter()
	r.Use(middleware.RequestID)
	r.Use(middleware.RealIP)
	r.Use(middleware.Recoverer)
	r.Use(middleware.Timeout(deps.Config.RequestTimeout))

	r.Get("/healthz", s.handleHealth)

	r.Route("/v1", func(r chi.Router) {
		// event
		r.Post("/event/events", s.handleCreateEvent)
		r.Post("/event/events/{event_id}/upload", s.handleUploadEvent)
		r.Post("/event/parking/enter", s.handleParkingEnter)
		r.Post("/event/parking/exit", s.handleParkingExit)
		r.Post("/event/parking/payment_result", s.handlePaymentResult)
		// now (실시간 현황)
		r.Get("/now/parking/lots", s.handleListLots)
		r.Get("/now/parking/lots/{lot_id}/devices", s.handleListDevices)
		// stats
		r.Get("/stats/parking/lots/{lot_id}", s.handleLotStats)
		r.Get("/stats/parking/lots", s.handleAllLotStats)
		// admin (주차장/디바이스 관리)
		r.Post("/admin/parking/lots", s.handleCreateLot)
		r.Put("/admin/parking/lots/{lot_id}", s.handleUpdateLot)
		r.Delete("/admin/parking/lots/{lot_id}", s.handleDeleteLot)
		r.Post("/admin/parking/devices", s.handleCreateDevice)
		r.Put("/admin/parking/devices/{device_id}", s.handleUpdateDevice)
		r.Delete("/admin/parking/devices/{device_id}", s.handleDeleteDevice)
		r.Get("/admin/parking/lots/{lot_id}/pricing", s.handleGetPricing)
		r.Put("/admin/parking/lots/{lot_id}/pricing", s.handleUpsertPricing)
	})

	r.Get("/swagger/openapi.yaml", serveOpenAPI)
	r.Get("/swagger/index.html", serveSwaggerUI)
	r.Get("/swagger", func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, "/swagger/index.html", http.StatusFound)
	})

	return r
}

type Server struct {
	db      *sql.DB
	storage *storage.Storage
	cfg     config.Config
	log     Logger
}

type createEventRequest struct {
	DeviceID       string         `json:"device_id"`
	PlateNumber    string         `json:"plate_number"`
	EventTime      string         `json:"event_time"`
	EventType      string         `json:"event_type"`
	IdempotencyKey string         `json:"idempotency_key"`
	Payload        map[string]any `json:"payload"`
}

type createEventResponse struct {
	EventID int64  `json:"event_id"`
	Status  string `json:"status"`
}

func (s *Server) handleCreateEvent(w http.ResponseWriter, r *http.Request) {
	defer r.Body.Close()
	r.Body = http.MaxBytesReader(w, r.Body, 1<<20)

	var req createEventRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, fmt.Sprintf("invalid json: %v", err))
		return
	}
	if req.DeviceID == "" || req.PlateNumber == "" || req.EventTime == "" {
		writeError(w, http.StatusBadRequest, "device_id, plate_number, event_time are required")
		return
	}

	// In a full implementation, authenticate API Key, resolve client_id, and insert into events table.
	eventID := time.Now().UnixNano()
	resp := createEventResponse{
		EventID: eventID,
		Status:  "accepted",
	}
	writeJSON(w, http.StatusOK, resp)
}

type parkingEnterRequest struct {
	DeviceCode    string         `json:"device_code"`
	PlateNumber   string         `json:"plate_number"`
	EventTime     string         `json:"event_time"` // RFC3339
	IsDiscountCar bool           `json:"is_discount_car"`
	Payload       map[string]any `json:"payload"`
}

func (s *Server) handleParkingEnter(w http.ResponseWriter, r *http.Request) {
	defer r.Body.Close()
	var req parkingEnterRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, fmt.Sprintf("invalid json: %v", err))
		return
	}
	if req.DeviceCode == "" || req.PlateNumber == "" || req.EventTime == "" {
		writeError(w, http.StatusBadRequest, "device_code, plate_number, event_time required")
		return
	}
	t, err := time.Parse(time.RFC3339, req.EventTime)
	if err != nil {
		writeError(w, http.StatusBadRequest, "event_time must be RFC3339")
		return
	}

	eventID, err := db.RecordEntry(r.Context(), s.db, db.EnterParams{
		DeviceCode:    req.DeviceCode,
		EventTime:     t,
		PlateNumber:   req.PlateNumber,
		IsDiscountCar: req.IsDiscountCar,
		Payload:       req.Payload,
	})
	if err != nil {
		status := http.StatusInternalServerError
		if errors.Is(err, db.ErrDeviceNotFound) || errors.Is(err, db.ErrClientNotFound) {
			status = http.StatusBadRequest
		}
		writeError(w, status, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{
		"event_id": eventID,
		"status":   "parking_in_recorded",
	})
}

type parkingExitRequest struct {
	DeviceCode string         `json:"device_code"`
	EventTime  string         `json:"event_time"`
	Payload    map[string]any `json:"payload"`
}

func (s *Server) handleParkingExit(w http.ResponseWriter, r *http.Request) {
	defer r.Body.Close()
	var req parkingExitRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, fmt.Sprintf("invalid json: %v", err))
		return
	}
	if req.DeviceCode == "" || req.EventTime == "" {
		writeError(w, http.StatusBadRequest, "device_code, event_time required")
		return
	}
	t, err := time.Parse(time.RFC3339, req.EventTime)
	if err != nil {
		writeError(w, http.StatusBadRequest, "event_time must be RFC3339")
		return
	}
	eventID, err := db.RecordExitRequest(r.Context(), s.db, db.ExitRequestParams{
		DeviceCode: req.DeviceCode,
		EventTime:  t,
		Payload:    req.Payload,
	})
	if err != nil {
		status := http.StatusInternalServerError
		if errors.Is(err, db.ErrDeviceNotFound) || errors.Is(err, db.ErrClientNotFound) {
			status = http.StatusBadRequest
		}
		writeError(w, status, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{
		"event_id": eventID,
		"status":   "exit_requested",
	})
}

type paymentResultRequest struct {
	DeviceCode string         `json:"device_code"`
	EventTime  string         `json:"event_time"`
	Success    bool           `json:"success"`
	Payload    map[string]any `json:"payload"`
}

func (s *Server) handlePaymentResult(w http.ResponseWriter, r *http.Request) {
	defer r.Body.Close()
	var req paymentResultRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, fmt.Sprintf("invalid json: %v", err))
		return
	}
	if req.DeviceCode == "" || req.EventTime == "" {
		writeError(w, http.StatusBadRequest, "device_code, event_time required")
		return
	}
	t, err := time.Parse(time.RFC3339, req.EventTime)
	if err != nil {
		writeError(w, http.StatusBadRequest, "event_time must be RFC3339")
		return
	}
	eventID, err := db.RecordPaymentResult(r.Context(), s.db, db.PaymentResultParams{
		DeviceCode: req.DeviceCode,
		EventTime:  t,
		Success:    req.Success,
		Payload:    req.Payload,
	})
	if err != nil {
		status := http.StatusInternalServerError
		if errors.Is(err, db.ErrDeviceNotFound) || errors.Is(err, db.ErrClientNotFound) {
			status = http.StatusBadRequest
		}
		writeError(w, status, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{
		"event_id": eventID,
		"status":   "payment_recorded",
	})
}

func (s *Server) handleUploadEvent(w http.ResponseWriter, r *http.Request) {
	eventIDStr := chi.URLParam(r, "event_id")
	if eventIDStr == "" {
		writeError(w, http.StatusBadRequest, "event_id is required")
		return
	}
	eventID, err := strconv.ParseInt(eventIDStr, 10, 64)
	if err != nil {
		writeError(w, http.StatusBadRequest, "invalid event_id")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), s.cfg.HoldForUpload)
	defer cancel()

	limit := s.cfg.MaxUploadBytes + 1024
	r.Body = http.MaxBytesReader(w, r.Body, limit)

	if err := r.ParseMultipartForm(limit); err != nil {
		writeError(w, http.StatusBadRequest, fmt.Sprintf("multipart parse error: %v", err))
		return
	}
	deviceID := r.FormValue("device_id")
	if deviceID == "" {
		writeError(w, http.StatusBadRequest, "device_id is required")
		return
	}

	file, header, err := r.FormFile("file")
	if err != nil {
		writeError(w, http.StatusBadRequest, "file part is required")
		return
	}
	defer file.Close()

	meta, err := s.storage.Save(ctx, deviceID, file)
	if err != nil {
		if errors.Is(err, context.DeadlineExceeded) {
			writeError(w, http.StatusRequestTimeout, "upload deadline exceeded")
			return
		}
		writeError(w, http.StatusBadRequest, fmt.Sprintf("save failed: %v", err))
		return
	}

	_ = header // placeholder for future metadata checks

	resp := map[string]any{
		"event_id":     eventID,
		"device_id":    deviceID,
		"storage_path": meta.StoragePath,
		"sha256":       meta.SHA256,
		"size_bytes":   meta.SizeBytes,
		"mime_type":    meta.MIMEType,
		"ext":          meta.Ext,
		"status":       "stored",
	}
	writeJSON(w, http.StatusOK, resp)
}

func (s *Server) handleHealth(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func writeError(w http.ResponseWriter, status int, msg string) {
	writeJSON(w, status, map[string]string{"error": msg})
}

func (s *Server) handleListLots(w http.ResponseWriter, r *http.Request) {
	list, err := db.ListLotOccupancy(r.Context(), s.db)
	if err != nil {
		writeError(w, http.StatusInternalServerError, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"lots": list})
}

func (s *Server) handleListDevices(w http.ResponseWriter, r *http.Request) {
	lotIDStr := chi.URLParam(r, "lot_id")
	lotID, err := strconv.ParseInt(lotIDStr, 10, 64)
	if err != nil {
		writeError(w, http.StatusBadRequest, "invalid lot_id")
		return
	}
	devs, err := db.ListDevicesByLot(r.Context(), s.db, lotID)
	if err != nil {
		writeError(w, http.StatusInternalServerError, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"devices": devs})
}

func (s *Server) handleLotStats(w http.ResponseWriter, r *http.Request) {
	lotIDStr := chi.URLParam(r, "lot_id")
	lotID, err := strconv.ParseInt(lotIDStr, 10, 64)
	if err != nil {
		writeError(w, http.StatusBadRequest, "invalid lot_id")
		return
	}
	bucket := r.URL.Query().Get("bucket")
	if bucket == "" {
		bucket = "day"
	}

	to := time.Now().In(time.FixedZone("KST", 9*60*60))
	if v := r.URL.Query().Get("to"); v != "" {
		if t, err := time.Parse(time.RFC3339, v); err == nil {
			to = t
		}
	}
	from := to.Add(-30 * 24 * time.Hour)
	if v := r.URL.Query().Get("from"); v != "" {
		if t, err := time.Parse(time.RFC3339, v); err == nil {
			from = t
		}
	}
	limit := 200
	if v := r.URL.Query().Get("limit"); v != "" {
		if n, err := strconv.Atoi(v); err == nil && n > 0 {
			limit = n
		}
	}

	rows, err := db.GetStats(r.Context(), s.db, lotID, bucket, from, to, limit)
	if err != nil {
		writeError(w, http.StatusBadRequest, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{
		"bucket": bucket,
		"from":   from,
		"to":     to,
		"stats":  rows,
	})
}

func (s *Server) handleAllLotStats(w http.ResponseWriter, r *http.Request) {
	bucket := r.URL.Query().Get("bucket")
	if bucket == "" {
		bucket = "day"
	}
	to := time.Now().In(time.FixedZone("KST", 9*60*60))
	if v := r.URL.Query().Get("to"); v != "" {
		if t, err := time.Parse(time.RFC3339, v); err == nil {
			to = t
		}
	}
	from := to.Add(-30 * 24 * time.Hour)
	if v := r.URL.Query().Get("from"); v != "" {
		if t, err := time.Parse(time.RFC3339, v); err == nil {
			from = t
		}
	}
	limit := 200
	if v := r.URL.Query().Get("limit"); v != "" {
		if n, err := strconv.Atoi(v); err == nil && n > 0 {
			limit = n
		}
	}
	rows, err := db.GetAllLotStats(r.Context(), s.db, bucket, from, to, limit)
	if err != nil {
		writeError(w, http.StatusBadRequest, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{
		"bucket": bucket,
		"from":   from,
		"to":     to,
		"stats":  rows,
	})
}

type createLotRequest struct {
	Name    string `json:"name"`
	Address string `json:"address"`
}

type updateLotRequest struct {
	Name    string `json:"name"`
	Address string `json:"address"`
}

func (s *Server) handleCreateLot(w http.ResponseWriter, r *http.Request) {
	defer r.Body.Close()
	var req createLotRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, fmt.Sprintf("invalid json: %v", err))
		return
	}
	if req.Name == "" || req.Address == "" {
		writeError(w, http.StatusBadRequest, "name, address required")
		return
	}
	id, err := db.CreateParkingLot(r.Context(), s.db, req.Name, req.Address)
	if err != nil {
		writeError(w, http.StatusInternalServerError, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"parking_lot_id": id, "status": "created"})
}

func (s *Server) handleUpdateLot(w http.ResponseWriter, r *http.Request) {
	defer r.Body.Close()
	lotIDStr := chi.URLParam(r, "lot_id")
	lotID, err := strconv.ParseInt(lotIDStr, 10, 64)
	if err != nil {
		writeError(w, http.StatusBadRequest, "invalid lot_id")
		return
	}
	var req updateLotRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, fmt.Sprintf("invalid json: %v", err))
		return
	}
	if req.Name == "" || req.Address == "" {
		writeError(w, http.StatusBadRequest, "name, address required")
		return
	}
	if err := db.UpdateParkingLot(r.Context(), s.db, lotID, req.Name, req.Address); err != nil {
		status := http.StatusInternalServerError
		if errors.Is(err, sql.ErrNoRows) {
			status = http.StatusNotFound
		}
		writeError(w, status, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"parking_lot_id": lotID, "status": "updated"})
}

func (s *Server) handleDeleteLot(w http.ResponseWriter, r *http.Request) {
	lotIDStr := chi.URLParam(r, "lot_id")
	lotID, err := strconv.ParseInt(lotIDStr, 10, 64)
	if err != nil {
		writeError(w, http.StatusBadRequest, "invalid lot_id")
		return
	}
	if err := db.DeleteParkingLot(r.Context(), s.db, lotID); err != nil {
		status := http.StatusInternalServerError
		if errors.Is(err, sql.ErrNoRows) {
			status = http.StatusNotFound
		}
		writeError(w, status, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"parking_lot_id": lotID, "status": "deleted"})
}

type createDeviceRequest struct {
	ParkingLotID int64  `json:"parking_lot_id"`
	DeviceCode   string `json:"device_code"`
}

type updateDeviceRequest struct {
	ParkingLotID int64  `json:"parking_lot_id"`
	DeviceCode   string `json:"device_code"`
}

type pricingRequest struct {
	BaseMinutes int  `json:"base_minutes"`
	BasePrice   int  `json:"base_price"`
	StepMinutes int  `json:"step_minutes"`
	StepPrice   int  `json:"step_price"`
	DailyMax    *int `json:"daily_max"`
}

func (s *Server) handleCreateDevice(w http.ResponseWriter, r *http.Request) {
	defer r.Body.Close()
	var req createDeviceRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, fmt.Sprintf("invalid json: %v", err))
		return
	}
	if req.ParkingLotID == 0 || req.DeviceCode == "" {
		writeError(w, http.StatusBadRequest, "parking_lot_id, device_code required")
		return
	}
	id, err := db.CreateParkingDevice(r.Context(), s.db, req.ParkingLotID, req.DeviceCode)
	if err != nil {
		writeError(w, http.StatusInternalServerError, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"device_id": id, "status": "created"})
}

func (s *Server) handleUpdateDevice(w http.ResponseWriter, r *http.Request) {
	defer r.Body.Close()
	deviceIDStr := chi.URLParam(r, "device_id")
	deviceID, err := strconv.ParseInt(deviceIDStr, 10, 64)
	if err != nil {
		writeError(w, http.StatusBadRequest, "invalid device_id")
		return
	}
	var req updateDeviceRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, fmt.Sprintf("invalid json: %v", err))
		return
	}
	if req.ParkingLotID == 0 || req.DeviceCode == "" {
		writeError(w, http.StatusBadRequest, "parking_lot_id, device_code required")
		return
	}
	if err := db.UpdateParkingDevice(r.Context(), s.db, deviceID, req.ParkingLotID, req.DeviceCode); err != nil {
		status := http.StatusInternalServerError
		if errors.Is(err, sql.ErrNoRows) {
			status = http.StatusNotFound
		}
		writeError(w, status, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"device_id": deviceID, "status": "updated"})
}

func (s *Server) handleDeleteDevice(w http.ResponseWriter, r *http.Request) {
	deviceIDStr := chi.URLParam(r, "device_id")
	deviceID, err := strconv.ParseInt(deviceIDStr, 10, 64)
	if err != nil {
		writeError(w, http.StatusBadRequest, "invalid device_id")
		return
	}
	if err := db.DeleteParkingDevice(r.Context(), s.db, deviceID); err != nil {
		status := http.StatusInternalServerError
		if errors.Is(err, sql.ErrNoRows) {
			status = http.StatusNotFound
		}
		writeError(w, status, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"device_id": deviceID, "status": "deleted"})
}

func (s *Server) handleGetPricing(w http.ResponseWriter, r *http.Request) {
	lotIDStr := chi.URLParam(r, "lot_id")
	lotID, err := strconv.ParseInt(lotIDStr, 10, 64)
	if err != nil {
		writeError(w, http.StatusBadRequest, "invalid lot_id")
		return
	}
	pr, err := db.GetPricing(r.Context(), s.db, lotID)
	if err != nil {
		status := http.StatusInternalServerError
		if errors.Is(err, sql.ErrNoRows) {
			status = http.StatusNotFound
		}
		writeError(w, status, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, pr)
}

func (s *Server) handleUpsertPricing(w http.ResponseWriter, r *http.Request) {
	defer r.Body.Close()
	lotIDStr := chi.URLParam(r, "lot_id")
	lotID, err := strconv.ParseInt(lotIDStr, 10, 64)
	if err != nil {
		writeError(w, http.StatusBadRequest, "invalid lot_id")
		return
	}
	var req pricingRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, fmt.Sprintf("invalid json: %v", err))
		return
	}
	if req.BaseMinutes <= 0 || req.BasePrice < 0 || req.StepMinutes <= 0 || req.StepPrice < 0 {
		writeError(w, http.StatusBadRequest, "base_minutes/step_minutes must be >0, prices >=0")
		return
	}
	pr := db.PricingRule{
		ParkingLotID: lotID,
		BaseMinutes:  req.BaseMinutes,
		BasePrice:    req.BasePrice,
		StepMinutes:  req.StepMinutes,
		StepPrice:    req.StepPrice,
		DailyMax:     req.DailyMax,
	}
	if err := db.UpsertPricing(r.Context(), s.db, pr); err != nil {
		status := http.StatusInternalServerError
		writeError(w, status, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"parking_lot_id": lotID, "status": "updated"})
}
