from psycopg2.extensions import cursor

import csv
from io import StringIO
from itertools import islice
from pathlib import Path

import psycopg2

from fraud_loss_etl.csv_reader import FIELD_SPECS, iter_transactions
from fraud_loss_etl.snapshot import snapshot_file

def claim_file(
    database_cursor: cursor,
    *,
    file_sha256: str,
    source_filename: str,
) -> bool:
    database_cursor.execute(
        """
        INSERT INTO ingestion.loaded_files (
            file_sha256,
            source_filename,
            row_count
        )
        VALUES (%s, %s, 0)
        ON CONFLICT (file_sha256) DO NOTHING
        RETURNING file_sha256
        """,
        (file_sha256, source_filename),
    )

    return database_cursor.fetchone() is not None

TRANSACTION_COLUMNS = (
    "source_row_number",
    *(target_name for _, target_name, _ in FIELD_SPECS),
)

COPY_SQL = (
    "COPY raw.paysim_transactions "
    "(source_file_sha256, "
    + ", ".join(TRANSACTION_COLUMNS)
    + ") FROM STDIN WITH (FORMAT CSV)"
)


def copy_batch(database_cursor, file_hash: str, batch: list[dict]) -> None:
    with StringIO(newline="") as buffer:
        writer = csv.writer(buffer)

        for transaction in batch:
            writer.writerow(
                [
                    file_hash,
                    *(
                        transaction[column]
                        for column in TRANSACTION_COLUMNS
                    ),
                ]
            )

        buffer.seek(0)
        database_cursor.copy_expert(COPY_SQL, buffer)


def load_file(
    source_path: str | Path,
    dsn: str,
    *,
    batch_size: int = 5_000,
) -> dict:
    if batch_size < 1:
        raise ValueError("batch_size must be positive")

    with snapshot_file(source_path) as snapshot:
        database = psycopg2.connect(dsn, connect_timeout=10)

        try:
            with database:
                with database.cursor() as database_cursor:
                    claimed = claim_file(
                        database_cursor,
                        file_sha256=snapshot.sha256,
                        source_filename=snapshot.source_filename,
                    )

                    if not claimed:
                        database_cursor.execute(
                            """
                            SELECT row_count
                            FROM ingestion.loaded_files
                            WHERE file_sha256 = %s
                            """,
                            (snapshot.sha256,),
                        )

                        existing = database_cursor.fetchone()

                        if existing is None:
                            raise RuntimeError(
                                "File record disappeared during duplicate check"
                            )

                        result = {
                            "status": "skipped",
                            "sha256": snapshot.sha256,
                            "row_count": existing[0],
                        }

                    else:
                        row_count = 0
                        transactions = iter_transactions(snapshot.path)

                        try:
                            while True:
                                batch = list(
                                    islice(transactions, batch_size)
                                )

                                if not batch:
                                    break

                                copy_batch(
                                    database_cursor,
                                    snapshot.sha256,
                                    batch,
                                )
                                row_count += len(batch)
                        finally:
                            transactions.close()

                        if row_count == 0:
                            raise ValueError(
                                "CSV contains no transaction records"
                            )

                        database_cursor.execute(
                            """
                            SELECT COUNT(*)
                            FROM raw.paysim_transactions
                            WHERE source_file_sha256 = %s
                            """,
                            (snapshot.sha256,),
                        )

                        actual_count = database_cursor.fetchone()[0]

                        if actual_count != row_count:
                            raise RuntimeError(
                                f"Row count mismatch: expected {row_count}, "
                                f"got {actual_count}"
                            )

                        database_cursor.execute(
                            """
                            UPDATE ingestion.loaded_files
                            SET row_count = %s
                            WHERE file_sha256 = %s
                            """,
                            (row_count, snapshot.sha256),
                        )

                        result = {
                            "status": "loaded",
                            "sha256": snapshot.sha256,
                            "row_count": row_count,
                        }

            # The transaction has committed before returning success.
            return result
        finally:
            database.close()