BEGIN;

CREATE SCHEMA IF NOT EXISTS ingestion;
CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE ingestion.loaded_files (
    file_sha256 TEXT PRIMARY KEY,
    source_filename TEXT NOT NULL,
    row_count BIGINT NOT NULL CHECK (row_count >= 0),
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT valid_sha256
        CHECK (file_sha256 ~ '^[0-9a-f]{64}$')
);

CREATE TABLE raw.paysim_transactions (
    source_file_sha256 TEXT NOT NULL
        REFERENCES ingestion.loaded_files (file_sha256),
    source_row_number BIGINT NOT NULL
        CHECK (source_row_number >= 1),

    step INTEGER NOT NULL CHECK (step >= 0),
    type TEXT NOT NULL,
    amount NUMERIC(18, 2) NOT NULL CHECK (amount >= 0),
    name_orig TEXT NOT NULL,
    old_balance_orig NUMERIC(18, 2) NOT NULL,
    new_balance_orig NUMERIC(18, 2) NOT NULL,
    name_dest TEXT NOT NULL,
    old_balance_dest NUMERIC(18, 2) NOT NULL,
    new_balance_dest NUMERIC(18, 2) NOT NULL,
    is_fraud BOOLEAN NOT NULL,
    is_flagged_fraud BOOLEAN NOT NULL,

    PRIMARY KEY (source_file_sha256, source_row_number)
);

COMMIT;