CREATE TABLE IF NOT EXISTS bouts (
    code VARCHAR(20) PRIMARY KEY,
    division VARCHAR(20) NOT NULL,
    piste VARCHAR(12) NOT NULL,
    left_name VARCHAR(50) NOT NULL,
    right_name VARCHAR(50) NOT NULL,
    slot VARCHAR(5) NOT NULL,
    left_score INTEGER NOT NULL CHECK (left_score BETWEEN 0 AND 15),
    right_score INTEGER NOT NULL CHECK (right_score BETWEEN 0 AND 15),
    ledger_state VARCHAR(12) NOT NULL DEFAULT 'open' CHECK (ledger_state IN ('open','locked'))
);
CREATE TABLE IF NOT EXISTS seats (
    code VARCHAR(12) PRIMARY KEY,
    display_name VARCHAR(45) NOT NULL,
    can_review BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS calls (
    bout_code VARCHAR(20) NOT NULL REFERENCES bouts(code),
    touch INTEGER NOT NULL CHECK (touch BETWEEN 1 AND 30),
    seat_code VARCHAR(12) NOT NULL REFERENCES seats(code),
    bout_second INTEGER NOT NULL CHECK (bout_second BETWEEN 0 AND 540),
    verdict VARCHAR(12) NOT NULL CHECK (verdict IN ('left','right','double','none')),
    measured_ms INTEGER NOT NULL CHECK (measured_ms BETWEEN -250 AND 250),
    reference_ms INTEGER CHECK (reference_ms BETWEEN -250 AND 250),
    PRIMARY KEY (bout_code, touch, seat_code)
);
CREATE TABLE IF NOT EXISTS review_cases (
    bout_code VARCHAR(20) NOT NULL REFERENCES bouts(code),
    touch INTEGER NOT NULL CHECK (touch BETWEEN 1 AND 30),
    review_seat VARCHAR(12) REFERENCES seats(code),
    resolution VARCHAR(12) CHECK (resolution IN ('left','right','double','none')),
    memo VARCHAR(400) NOT NULL DEFAULT '',
    status VARCHAR(12) NOT NULL CHECK (status IN ('queued','assigned','resolved')),
    PRIMARY KEY (bout_code, touch),
    CHECK (
        (status = 'queued' AND review_seat IS NULL AND resolution IS NULL)
        OR (status = 'assigned' AND review_seat IS NOT NULL AND resolution IS NULL)
        OR (status = 'resolved' AND review_seat IS NOT NULL AND resolution IS NOT NULL AND memo <> '')
    )
);
CREATE TABLE IF NOT EXISTS calibrations (
    signature VARCHAR(64) PRIMARY KEY,
    sample_count INTEGER NOT NULL CHECK (sample_count >= 6),
    rmse REAL NOT NULL CHECK (rmse >= 0),
    result TEXT NOT NULL,
    saved_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
