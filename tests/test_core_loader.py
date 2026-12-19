import csv
import json
import os
from uuid import uuid4

import psycopg2
import pytest

from fraud_loss_etl.core_loader import (
    EXPECTED_SAMPLE_HEADER,
    load_core_sample,
)
from fraud_loss_etl.inspect_file import file_sha256
from fraud_loss_etl.identity import make_transaction_id


@pytest.fixture
def sample_case(tmp_path):
    dsn = os.environ.get("TEST_WAREHOUSE_DSN")

    if not dsn:
        pytest.skip("TEST_WAREHOUSE_DSN is not set")

    source_hash = uuid4().hex + uuid4().hex
    sample_path = tmp_path / "sample.csv"
    manifest_path = tmp_path / "manifest.json"

    def make_row(number, amount="12.34"):
        return {
            "source_file_sha256": source_hash,
            "source_row_number": str(number),
            "transaction_id": make_transaction_id(source_hash, number),
            "event_time": "2025-01-01T01:00:00+00:00",
            "step": "1",
            "type": "PAYMENT",
            "amount": amount,
            "name_orig": "C123",
            "name_dest": "M456",
            "is_fraud": "False",
            "old_balance_orig": "100.00",
            "new_balance_orig": "87.66",
            "old_balance_dest": "0.00",
            "new_balance_dest": "0.00",
            "is_flagged_fraud": "False",
        }

    def write_sample(rows):
        with sample_path.open(
            "w", encoding="utf-8", newline=""
        ) as target:
            writer = csv.DictWriter(
                target,
                fieldnames=EXPECTED_SAMPLE_HEADER,
            )
            writer.writeheader()
            writer.writerows(rows)

        manifest = {
            "sampling_algorithm": "reservoir-v1",
            "time_mapping": "simulation_start + step hours",
            "sample_size": len(rows),
            "source_sha256": source_hash,
            "sample_sha256": file_sha256(sample_path),
            "simulation_start": "2025-01-01T00:00:00+00:00",
        }

        manifest_path.write_text(
            json.dumps(manifest),
            encoding="utf-8",
        )

    def read_rows():
        database = psycopg2.connect(dsn, connect_timeout=10)

        try:
            with database.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT source_row_number, amount
                    FROM core.transactions
                    WHERE source_file_sha256 = %s
                    ORDER BY source_row_number
                    """,
                    (source_hash,),
                )
                return cursor.fetchall()
        finally:
            database.close()

    try:
        yield {
            "dsn": dsn,
            "sample": sample_path,
            "manifest": manifest_path,
            "make_row": make_row,
            "write": write_sample,
            "read": read_rows,
        }
    finally:
        database = psycopg2.connect(dsn, connect_timeout=10)

        try:
            with database:
                with database.cursor() as cursor:
                    cursor.execute(
                        """
                        DELETE FROM core.transactions
                        WHERE source_file_sha256 = %s
                        """,
                        (source_hash,),
                    )
        finally:
            database.close()


def load(case):
    return load_core_sample(
        case["sample"],
        case["manifest"],
        case["dsn"],
    )


def test_checksum_mismatch_rejects_file(sample_case):
    case = sample_case
    case["write"]([case["make_row"](1)])

    # Change bytes after recording the expected checksum.
    with case["sample"].open("ab") as target:
        target.write(b"\n")

    with pytest.raises(ValueError, match="checksum"):
        load(case)

    assert case["read"]() == []


def test_invalid_id_leaves_no_rows(sample_case):
    case = sample_case
    valid = case["make_row"](1)
    invalid = case["make_row"](2)
    invalid["transaction_id"] = "0" * 64

    # The manifest matches the file, so field validation must catch it.
    case["write"]([valid, invalid])

    with pytest.raises(ValueError, match="Transaction ID"):
        load(case)

    assert case["read"]() == []


def test_content_conflict_rolls_back_new_rows(sample_case):
    case = sample_case

    case["write"]([case["make_row"](1)])
    first = load(case)

    assert first["inserted_rows"] == 1
    before = case["read"]()

    # Record 1 already exists, but its amount is now different.
    # Record 2 is new and must also be rolled back.
    case["write"]([
        case["make_row"](1, amount="99.99"),
        case["make_row"](2),
    ])

    with pytest.raises(ValueError, match="Existing transactions differ"):
        load(case)

    assert case["read"]() == before

    # Correct the conflict, then verify retry succeeds.
    case["write"]([
        case["make_row"](1),
        case["make_row"](2),
    ])
    retry = load(case)

    assert retry["inserted_rows"] == 1
    assert retry["existing_rows"] == 1
    assert len(case["read"]()) == 2

@pytest.mark.parametrize(
    "change",
    ["missing", "extra", "duplicate", "reordered"],
)
def test_rejects_invalid_header(sample_case, change):
    case = sample_case
    case["write"]([case["make_row"](1)])

    with case["sample"].open(
        encoding="utf-8", newline=""
    ) as source:
        rows = list(csv.reader(source))

    if change == "missing":
        rows = [row[:-1] for row in rows]
    elif change == "extra":
        rows[0].append("unexpected")
        rows[1].append("value")
    elif change == "duplicate":
        rows[0][-1] = rows[0][-2]
    else:
        for row in rows:
            row[0], row[1] = row[1], row[0]

    with case["sample"].open(
        "w", encoding="utf-8", newline=""
    ) as target:
        csv.writer(target).writerows(rows)

    manifest = json.loads(
        case["manifest"].read_text(encoding="utf-8")
    )
    manifest["sample_sha256"] = file_sha256(case["sample"])
    case["manifest"].write_text(
        json.dumps(manifest),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Unexpected sample header"):
        load(case)

    assert case["read"]() == []