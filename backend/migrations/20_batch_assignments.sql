CREATE TABLE IF NOT EXISTS batch_assignments (
    idempotency_key VARCHAR(64) PRIMARY KEY,
    calibration_signature VARCHAR(64),
    assigned_count INTEGER NOT NULL DEFAULT 0,
    result TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
