-- Core tables for parking ingest + parking lot management

-- 주차장 정보
CREATE TABLE IF NOT EXISTS parking_lots (
  id BIGSERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  address TEXT NOT NULL
);

-- 주차장 내 기기/슬롯 상태
CREATE TABLE IF NOT EXISTS parking_devices (
  id BIGSERIAL PRIMARY KEY,
  parking_lot_id BIGINT NOT NULL REFERENCES parking_lots(id),
  device_code TEXT NOT NULL UNIQUE,          -- "주차장ID-슬롯ID" 등 합성 코드
  is_occupied BOOLEAN NOT NULL DEFAULT FALSE,
  occupied_since TIMESTAMPTZ,
  plate_number TEXT,
  started_at TIMESTAMPTZ,
  is_discount_car BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_parking_devices_lot ON parking_devices(parking_lot_id);

-- 클라이언트(API 키 단위)
CREATE TABLE IF NOT EXISTS clients (
  id BIGSERIAL PRIMARY KEY,
  device_id TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  api_key_hash TEXT NOT NULL UNIQUE,
  is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS files (
  id BIGSERIAL PRIMARY KEY,
  sha256 CHAR(64) NOT NULL,
  size_bytes BIGINT NOT NULL,
  mime_type TEXT NOT NULL,
  ext TEXT NOT NULL,
  storage_path TEXT NOT NULL,
  original_name TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(sha256)
);
CREATE INDEX IF NOT EXISTS idx_files_created_at ON files(created_at DESC);

CREATE TABLE IF NOT EXISTS events (
  id BIGSERIAL PRIMARY KEY,
  client_id BIGINT NOT NULL REFERENCES clients(id),
  event_type TEXT NOT NULL,
  event_time TIMESTAMPTZ,
  received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  idempotency_key TEXT,
  payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  file_id BIGINT REFERENCES files(id),
  status SMALLINT NOT NULL DEFAULT 0,
  device_id TEXT NOT NULL,
  parking_lot_id BIGINT REFERENCES parking_lots(id),
  parking_device_id BIGINT REFERENCES parking_devices(id),
  is_discount_car BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS idx_events_client_recv ON events(client_id, received_at DESC);
CREATE INDEX IF NOT EXISTS idx_events_type_recv ON events(event_type, received_at DESC);
CREATE INDEX IF NOT EXISTS idx_events_file_id ON events(file_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_events_idem ON events(client_id, idempotency_key) WHERE idempotency_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_events_parking_lot ON events(parking_lot_id);
CREATE INDEX IF NOT EXISTS idx_events_parking_device ON events(parking_device_id);

CREATE TABLE IF NOT EXISTS pricing_rules (
  parking_lot_id BIGINT PRIMARY KEY REFERENCES parking_lots(id),
  base_minutes INT NOT NULL,
  base_price INT NOT NULL,
  step_minutes INT NOT NULL,
  step_price INT NOT NULL,
  daily_max INT,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 주차장별 집계 통계 (시간/일/주/월 단위) — 각 버킷별 별도 테이블
CREATE TABLE IF NOT EXISTS parking_stats_hour (
  parking_lot_id BIGINT NOT NULL REFERENCES parking_lots(id),
  bucket_start TIMESTAMPTZ NOT NULL,
  entry_count INT NOT NULL DEFAULT 0,
  exit_count INT NOT NULL DEFAULT 0,
  payment_success_count INT NOT NULL DEFAULT 0,
  payment_fail_count INT NOT NULL DEFAULT 0,
  discount_count INT NOT NULL DEFAULT 0,
  PRIMARY KEY (parking_lot_id, bucket_start)
);
CREATE INDEX IF NOT EXISTS idx_parking_stats_hour ON parking_stats_hour(parking_lot_id, bucket_start DESC);

CREATE TABLE IF NOT EXISTS parking_stats_day (
  parking_lot_id BIGINT NOT NULL REFERENCES parking_lots(id),
  bucket_start TIMESTAMPTZ NOT NULL,
  entry_count INT NOT NULL DEFAULT 0,
  exit_count INT NOT NULL DEFAULT 0,
  payment_success_count INT NOT NULL DEFAULT 0,
  payment_fail_count INT NOT NULL DEFAULT 0,
  discount_count INT NOT NULL DEFAULT 0,
  PRIMARY KEY (parking_lot_id, bucket_start)
);
CREATE INDEX IF NOT EXISTS idx_parking_stats_day ON parking_stats_day(parking_lot_id, bucket_start DESC);

CREATE TABLE IF NOT EXISTS parking_stats_week (
  parking_lot_id BIGINT NOT NULL REFERENCES parking_lots(id),
  bucket_start TIMESTAMPTZ NOT NULL,
  entry_count INT NOT NULL DEFAULT 0,
  exit_count INT NOT NULL DEFAULT 0,
  payment_success_count INT NOT NULL DEFAULT 0,
  payment_fail_count INT NOT NULL DEFAULT 0,
  discount_count INT NOT NULL DEFAULT 0,
  PRIMARY KEY (parking_lot_id, bucket_start)
);
CREATE INDEX IF NOT EXISTS idx_parking_stats_week ON parking_stats_week(parking_lot_id, bucket_start DESC);

CREATE TABLE IF NOT EXISTS parking_stats_month (
  parking_lot_id BIGINT NOT NULL REFERENCES parking_lots(id),
  bucket_start TIMESTAMPTZ NOT NULL,
  entry_count INT NOT NULL DEFAULT 0,
  exit_count INT NOT NULL DEFAULT 0,
  payment_success_count INT NOT NULL DEFAULT 0,
  payment_fail_count INT NOT NULL DEFAULT 0,
  discount_count INT NOT NULL DEFAULT 0,
  PRIMARY KEY (parking_lot_id, bucket_start)
);
CREATE INDEX IF NOT EXISTS idx_parking_stats_month ON parking_stats_month(parking_lot_id, bucket_start DESC);

CREATE TABLE IF NOT EXISTS jobs (
  id BIGSERIAL PRIMARY KEY,
  job_type TEXT NOT NULL,
  payload JSONB NOT NULL,
  state SMALLINT NOT NULL DEFAULT 0, -- 0:queued 1:running 2:done 3:fail
  retry_count INT NOT NULL DEFAULT 0,
  next_run_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_error TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_jobs_run ON jobs(state, next_run_at);
