import csv
from decimal import Decimal

import pytest

from fraud_loss_etl.csv_reader import iter_transactions
from fraud_loss_etl.validation import EXPECTED_HEADER


VALID_ROW = [
    "1",
    "PAYMENT",
    "12.34",
    "C123",
    "100.00",
    "87.66",
    "M456",
    "0.00",
    "0.00",
    "0",
    "0",
]


def write_csv(tmp_path, rows):
    path = tmp_path / "sample.csv"

    with path.open("w", encoding="utf-8", newline="") as source:
        writer = csv.writer(source)
        writer.writerow(EXPECTED_HEADER)
        writer.writerows(rows)

    return path


def test_reads_and_converts_transactions(tmp_path):
    path = write_csv(tmp_path, [VALID_ROW, VALID_ROW])

    records = list(iter_transactions(path))

    assert [row["source_row_number"] for row in records] == [1, 2]
    assert records[0]["amount"] == Decimal("12.34")
    assert records[0]["name_orig"] == "C123"
    assert records[0]["is_fraud"] is False
    assert records[0]["step"] == 1


@pytest.mark.parametrize(
    ("index", "value", "field"),
    [
        (0, "-1", "step"),
        (1, "UNKNOWN", "type"),
        (2, "1.001", "amount"),
        (3, "   ", "nameOrig"),
        (9, "2", "isFraud"),
    ],
)
def test_error_identifies_record_and_field(tmp_path, index, value, field):
    bad_row = VALID_ROW.copy()
    bad_row[index] = value
    path = write_csv(tmp_path, [VALID_ROW, bad_row])

    records = iter_transactions(path)
    assert next(records)["source_row_number"] == 1

    with pytest.raises(ValueError, match=f"Record 2, field {field}"):
        next(records)


@pytest.mark.parametrize(
    "row",
    [
        VALID_ROW[:-1],
        VALID_ROW + ["extra"],
        [],
    ],
)
def test_rejects_wrong_column_count(tmp_path, row):
    path = write_csv(tmp_path, [row])

    with pytest.raises(ValueError, match="Record 1: expected 11 columns"):
        list(iter_transactions(path))


def test_rejects_wrong_header(tmp_path):
    path = tmp_path / "bad_header.csv"
    path.write_text("step,type\n1,PAYMENT\n", encoding="utf-8")

    with pytest.raises(ValueError, match="CSV header"):
        list(iter_transactions(path))


def test_rejects_malformed_csv(tmp_path):
    path = tmp_path / "malformed.csv"
    path.write_text(
        ",".join(EXPECTED_HEADER) + '\n"unterminated',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Record 1: malformed CSV"):
        list(iter_transactions(path))


def test_accepts_utf8_bom(tmp_path):
    path = tmp_path / "bom.csv"
    path.write_text(
        ",".join(EXPECTED_HEADER) + "\n" + ",".join(VALID_ROW) + "\n",
        encoding="utf-8-sig",
    )

    assert next(iter_transactions(path))["amount"] == Decimal("12.34")