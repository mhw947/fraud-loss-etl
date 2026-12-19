import csv
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values

from fraud_loss_etl.identity import (
    derive_event_time,
    make_transaction_id,
)
from fraud_loss_etl.snapshot import snapshot_file
from fraud_loss_etl.validation import parse_money, parse_step
from fraud_loss_etl.csv_reader import FIELD_SPECS

EXPECTED_SAMPLE_HEADER = (
    "source_file_sha256",
    "source_row_number",
    "transaction_id",
    "event_time",
    *(target for _, target, _ in FIELD_SPECS),
)

COLUMNS = (
    "transaction_id",
    "source_file_sha256",
    "source_row_number",
    "source_step",
    "simulation_start",
    "event_time",
    "transaction_type",
    "amount",
    "name_orig",
    "name_dest",
    "is_fraud_source",
)

COLUMN_SQL = ", ".join(COLUMNS)

TRANSACTION_TYPES = {
    "CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER",
}


def parse_sample_row(row: dict, manifest: dict) -> tuple:
    source_hash = manifest["source_sha256"]

    if row["source_file_sha256"] != source_hash:
        raise ValueError("Source hash does not match manifest")

    row_number_text = row["source_row_number"]

    if (
        not row_number_text.isascii()
        or not row_number_text.isdecimal()
    ):
        raise ValueError("Invalid source row number")

    row_number = int(row_number_text)
    expected_id = make_transaction_id(source_hash, row_number)

    if row["transaction_id"] != expected_id:
        raise ValueError("Transaction ID does not match source identity")

    step = parse_step(row["step"])
    start = datetime.fromisoformat(manifest["simulation_start"])
    expected_time = derive_event_time(step, start)
    event_time = datetime.fromisoformat(row["event_time"])

    if event_time != expected_time:
        raise ValueError("Event time does not match simulation mapping")

    if row["type"] not in TRANSACTION_TYPES:
        raise ValueError("Unknown transaction type")

    if not row["name_orig"].strip() or not row["name_dest"].strip():
        raise ValueError("Empty account identifier")

    # csv.DictWriter serialized Python booleans as True / False.
    if row["is_fraud"] not in {"True", "False"}:
        raise ValueError("Expected is_fraud to be True or False")

    amount: Decimal = parse_money(row["amount"], nonnegative=True)

    return (
        expected_id,
        source_hash,
        row_number,
        step,
        start,
        expected_time,
        row["type"],
        amount,
        row["name_orig"],
        row["name_dest"],
        row["is_fraud"] == "True",
    )


def load_core_sample(
    sample_path: str | Path,
    manifest_path: str | Path,
    dsn: str,
) -> dict:
    manifest = json.loads(
        Path(manifest_path).read_text(encoding="utf-8")
    )

    if manifest["sampling_algorithm"] != "reservoir-v1":
        raise ValueError("Unsupported sampling algorithm")

    if manifest["time_mapping"] != "simulation_start + step hours":
        raise ValueError("Unsupported time mapping")

    expected_count = manifest["sample_size"]

    if type(expected_count) is not int or expected_count < 1:
        raise ValueError("Invalid manifest sample size")

    with snapshot_file(sample_path) as snapshot:
        if snapshot.sha256 != manifest["sample_sha256"]:
            raise ValueError("Sample checksum does not match manifest")

        database = psycopg2.connect(dsn, connect_timeout=10)

        try:
            with database:
                with database.cursor() as cursor:
                    # Staging is private to this connection and disappears
                    # at commit. It inherits types, defaults and NOT NULL.
                    cursor.execute(
                        """
                        CREATE TEMP TABLE sample_stage
                        (LIKE core.transactions INCLUDING DEFAULTS)
                        ON COMMIT DROP
                        """
                    )
                    cursor.execute(
                        """
                        ALTER TABLE sample_stage
                        ADD PRIMARY KEY (transaction_id),
                        ADD UNIQUE (
                            source_file_sha256,
                            source_row_number
                        )
                        """
                    )

                    count = 0
                    batch = []

                    with snapshot.path.open(
                        encoding="utf-8",
                        newline="",
                    ) as source:
                        reader = csv.DictReader(source, strict=True)

                        if tuple(reader.fieldnames or ()) != EXPECTED_SAMPLE_HEADER:
                            raise ValueError(
                                f"Unexpected sample header: {reader.fieldnames!r}"
    )

                        for record_number, row in enumerate(reader, start=1):
                            if None in row or any(
                                value is None for value in row.values()
                            ):
                                raise ValueError(
                                    f"Record {record_number}: invalid column count"
                                )

                            try:
                                batch.append(
                                    parse_sample_row(row, manifest)
                                )
                            except (KeyError, ValueError) as exc:
                                raise ValueError(
                                    f"Record {record_number}: {exc}"
                                ) from exc

                            count += 1

                            if len(batch) == 1_000:
                                execute_values(
                                    cursor,
                                    f"INSERT INTO sample_stage "
                                    f"({COLUMN_SQL}) VALUES %s",
                                    batch,
                                )
                                batch.clear()

                    if batch:
                        execute_values(
                            cursor,
                            f"INSERT INTO sample_stage "
                            f"({COLUMN_SQL}) VALUES %s",
                            batch,
                        )

                    if count != expected_count:
                        raise ValueError(
                            f"Expected {expected_count} rows, got {count}"
                        )

                    cursor.execute(
                        f"""
                        INSERT INTO core.transactions ({COLUMN_SQL})
                        SELECT {COLUMN_SQL}
                        FROM sample_stage
                        ON CONFLICT (transaction_id) DO NOTHING
                        """
                    )
                    inserted = cursor.rowcount

                    # Every staged business row must match the final table,
                    # including transactions skipped as already present.
                    cursor.execute(
                        f"""
                        SELECT COUNT(*)
                        FROM (
                            SELECT {COLUMN_SQL} FROM sample_stage
                            EXCEPT
                            SELECT {COLUMN_SQL} FROM core.transactions
                        ) AS unmatched
                        """
                    )

                    if cursor.fetchone()[0] != 0:
                        raise ValueError(
                            "Existing transactions differ from sample; "
                            "all changes will be rolled back"
                        )

            return {
                "validated_rows": count,
                "inserted_rows": inserted,
                "existing_rows": count - inserted,
                "sample_sha256": snapshot.sha256,
            }
        finally:
            database.close()