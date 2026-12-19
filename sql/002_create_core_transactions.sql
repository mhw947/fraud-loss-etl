BEGIN;

CREATE SCHEMA IF NOT EXISTS core;

CREATE TABLE core.transactions (
    transaction_id TEXT PRIMARY KEY,

    source_file_sha256 TEXT NOT NULL,
    source_row_number BIGINT NOT NULL
        CHECK (source_row_number >= 1),

    source_step INTEGER NOT NULL
        CHECK (source_step >= 0),

    simulation_start TIMESTAMPTZ NOT NULL,
    event_time TIMESTAMPTZ NOT NULL,

    transaction_type TEXT NOT NULL
        CHECK (
            transaction_type IN (
                'CASH_IN',
                'CASH_OUT',
                'DEBIT',
                'PAYMENT',
                'TRANSFER'
            )
        ),

    amount NUMERIC(18, 2) NOT NULL
        CHECK (amount >= 0),

    name_orig TEXT NOT NULL,
    name_dest TEXT NOT NULL,
    is_fraud_source BOOLEAN NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT valid_transaction_id
        CHECK (transaction_id ~ '^[0-9a-f]{64}$'),

    CONSTRAINT valid_source_sha256
        CHECK (source_file_sha256 ~ '^[0-9a-f]{64}$'),

    CONSTRAINT unique_source_record
        UNIQUE (source_file_sha256, source_row_number)
);

CREATE INDEX transactions_event_time_idx
    ON core.transactions (event_time);

COMMIT;