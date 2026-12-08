import os
from uuid import uuid4

import psycopg2
import pytest


@pytest.fixture
def database():
    dsn = os.environ.get("TEST_WAREHOUSE_DSN")

    if not dsn:
        pytest.skip("TEST_WAREHOUSE_DSN is not set")

    connection = psycopg2.connect(dsn, connect_timeout=10)

    try:
        yield connection
    finally:
        connection.rollback()
        connection.close()


def test_failed_transaction_rolls_back_file_record(database):
    # Generate an isolated test identity without using a real file.
    file_hash = uuid4().hex + uuid4().hex

    with pytest.raises(psycopg2.errors.CheckViolation):
        with database:
            with database.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO ingestion.loaded_files (
                        file_sha256,
                        source_filename,
                        row_count
                    )
                    VALUES (%s, %s, %s)
                    """,
                    (file_hash, "rollback-test.csv", 0),
                )

                # Deliberately violate CHECK (row_count >= 0).
                cursor.execute(
                    """
                    UPDATE ingestion.loaded_files
                    SET row_count = -1
                    WHERE file_sha256 = %s
                    """,
                    (file_hash,),
                )

    # The earlier INSERT must also have been rolled back.
    with database.cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(*)
            FROM ingestion.loaded_files
            WHERE file_sha256 = %s
            """,
            (file_hash,),
        )

        assert cursor.fetchone() == (0,)