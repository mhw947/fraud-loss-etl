import csv
import os
from uuid import uuid4

import psycopg2
import pytest

from fraud_loss_etl.inspect_file import file_sha256
from fraud_loss_etl.loader import load_file
from fraud_loss_etl.validation import EXPECTED_HEADER


@pytest.fixture
def warehouse_dsn():
    dsn = os.environ.get("TEST_WAREHOUSE_DSN")

    if not dsn:
        pytest.skip("TEST_WAREHOUSE_DSN is not set")

    return dsn


@pytest.fixture
def sample_file(tmp_path, warehouse_dsn):
    path = tmp_path / "sample.csv"
    account = f"C{uuid4().hex}"

    row = [
        "1", "PAYMENT", "12.34", account,
        "100.00", "87.66", "M456",
        "0.00", "0.00", "0", "0",
    ]

    with path.open("w", encoding="utf-8", newline="") as source:
        writer = csv.writer(source)
        writer.writerow(EXPECTED_HEADER)
        writer.writerows([row, row])

    file_hash = file_sha256(path)

    try:
        yield path, file_hash
    finally:
        # Remove only this test's records, children before parent.
        database = psycopg2.connect(warehouse_dsn, connect_timeout=10)

        try:
            with database:
                with database.cursor() as cursor:
                    cursor.execute(
                        """
                        DELETE FROM raw.paysim_transactions
                        WHERE source_file_sha256 = %s
                        """,
                        (file_hash,),
                    )
                    cursor.execute(
                        """
                        DELETE FROM ingestion.loaded_files
                        WHERE file_sha256 = %s
                        """,
                        (file_hash,),
                    )
        finally:
            database.close()


def read_counts(dsn, file_hash):
    database = psycopg2.connect(dsn, connect_timeout=10)

    try:
        with database.cursor() as cursor:
            cursor.execute(
                """
                SELECT row_count
                FROM ingestion.loaded_files
                WHERE file_sha256 = %s
                """,
                (file_hash,),
            )
            file_record = cursor.fetchone()

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM raw.paysim_transactions
                WHERE source_file_sha256 = %s
                """,
                (file_hash,),
            )
            transaction_count = cursor.fetchone()[0]

            return file_record, transaction_count
    finally:
        database.close()


def test_load_commits_all_rows(sample_file, warehouse_dsn):
    path, file_hash = sample_file

    result = load_file(path, warehouse_dsn, batch_size=1)

    assert result == {
        "status": "loaded",
        "sha256": file_hash,
        "row_count": 2,
    }
    assert read_counts(warehouse_dsn, file_hash) == ((2,), 2)


def test_duplicate_file_is_skipped(sample_file, warehouse_dsn):
    path, file_hash = sample_file

    load_file(path, warehouse_dsn, batch_size=1)
    result = load_file(path, warehouse_dsn, batch_size=1)

    assert result["status"] == "skipped"
    assert result["row_count"] == 2
    assert read_counts(warehouse_dsn, file_hash) == ((2,), 2)


def test_failure_rolls_back_and_retry_succeeds(
    sample_file,
    warehouse_dsn,
    monkeypatch,
):
    from fraud_loss_etl import loader

    path, file_hash = sample_file
    original_copy = loader.copy_batch
    calls = 0

    def failing_copy(cursor, digest, batch):
        nonlocal calls
        calls += 1

        if calls == 2:
            raise RuntimeError("Simulated second-batch failure")

        original_copy(cursor, digest, batch)

    with monkeypatch.context() as patch:
        patch.setattr(loader, "copy_batch", failing_copy)

        with pytest.raises(RuntimeError, match="second-batch failure"):
            load_file(path, warehouse_dsn, batch_size=1)

    assert calls == 2
    assert read_counts(warehouse_dsn, file_hash) == (None, 0)

    result = load_file(path, warehouse_dsn, batch_size=1)

    assert result["status"] == "loaded"
    assert read_counts(warehouse_dsn, file_hash) == ((2,), 2)