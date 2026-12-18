import os
from uuid import uuid4

import psycopg2
import pytest

from fraud_loss_etl.loader import claim_file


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


def test_same_file_can_only_be_claimed_once(database):
    file_hash = uuid4().hex + uuid4().hex

    with database.cursor() as cursor:
        assert claim_file(
            cursor,
            file_sha256=file_hash,
            source_filename="original.csv",
        ) is True

        # Renaming identical content does not create a new file identity.
        assert claim_file(
            cursor,
            file_sha256=file_hash,
            source_filename="renamed.csv",
        ) is False

        cursor.execute(
            """
            SELECT source_filename, row_count
            FROM ingestion.loaded_files
            WHERE file_sha256 = %s
            """,
            (file_hash,),
        )

        assert cursor.fetchone() == ("original.csv", 0)


def test_rolled_back_claim_can_be_retried(database):
    file_hash = uuid4().hex + uuid4().hex

    with database.cursor() as cursor:
        assert claim_file(
            cursor,
            file_sha256=file_hash,
            source_filename="retry.csv",
        ) is True

    database.rollback()

    with database.cursor() as cursor:
        assert claim_file(
            cursor,
            file_sha256=file_hash,
            source_filename="retry.csv",
        ) is True