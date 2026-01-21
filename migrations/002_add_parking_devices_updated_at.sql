-- Add missing updated_at column to parking_devices to match application updates.
-- This prevents runtime SQL errors when the server updates occupancy state.

ALTER TABLE parking_devices
  ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ;

UPDATE parking_devices
SET updated_at = COALESCE(created_at, now())
WHERE updated_at IS NULL;

ALTER TABLE parking_devices
  ALTER COLUMN updated_at SET DEFAULT now();

ALTER TABLE parking_devices
  ALTER COLUMN updated_at SET NOT NULL;

CREATE INDEX IF NOT EXISTS idx_parking_devices_updated_at ON parking_devices(updated_at DESC);

