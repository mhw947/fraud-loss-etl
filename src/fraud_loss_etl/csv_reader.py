import csv
from collections.abc import Iterator
from pathlib import Path

from fraud_loss_etl.validation import (
    EXPECTED_HEADER,
    parse_flag,
    parse_money,
    parse_step,
    validate_header,
)


TRANSACTION_TYPES = {
    "CASH_IN",
    "CASH_OUT",
    "DEBIT",
    "PAYMENT",
    "TRANSFER",
}


def parse_type(value: str) -> str:
    if value not in TRANSACTION_TYPES:
        raise ValueError(f"Unknown transaction type: {value!r}")
    return value


def parse_account(value: str) -> str:
    if not value.strip():
        raise ValueError("Account identifier must not be empty")
    return value


# Source field, database field, conversion function.
FIELD_SPECS = (
    ("step", "step", parse_step),
    ("type", "type", parse_type),
    ("amount", "amount", lambda value: parse_money(value, nonnegative=True)),
    ("nameOrig", "name_orig", parse_account),
    ("oldbalanceOrg", "old_balance_orig", parse_money),
    ("newbalanceOrig", "new_balance_orig", parse_money),
    ("nameDest", "name_dest", parse_account),
    ("oldbalanceDest", "old_balance_dest", parse_money),
    ("newbalanceDest", "new_balance_dest", parse_money),
    ("isFraud", "is_fraud", parse_flag),
    ("isFlaggedFraud", "is_flagged_fraud", parse_flag),
)


def iter_transactions(path: str | Path) -> Iterator[dict]:
    with Path(path).open(
        mode="r",
        encoding="utf-8-sig",
        newline="",
    ) as source:
        reader = csv.reader(source, strict=True)

        try:
            validate_header(next(reader, None))
        except (ValueError, csv.Error) as exc:
            raise ValueError(f"CSV header: {exc}") from exc

        record_number = 0

        while True:
            try:
                values = next(reader)
            except StopIteration:
                return
            except csv.Error as exc:
                raise ValueError(
                    f"Record {record_number + 1}: malformed CSV: {exc}"
                ) from exc

            record_number += 1

            if len(values) != len(EXPECTED_HEADER):
                raise ValueError(
                    f"Record {record_number}: expected "
                    f"{len(EXPECTED_HEADER)} columns, got {len(values)}"
                )

            transaction = {"source_row_number": record_number}

            for (source_name, target_name, parser), value in zip(
                FIELD_SPECS, values, strict=True
            ):
                try:
                    transaction[target_name] = parser(value)
                except ValueError as exc:
                    raise ValueError(
                        f"Record {record_number}, field {source_name}: {exc}"
                    ) from exc

            yield transaction