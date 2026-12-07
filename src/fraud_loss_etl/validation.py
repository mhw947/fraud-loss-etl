from decimal import Decimal, InvalidOperation


EXPECTED_HEADER = (
    "step",
    "type",
    "amount",
    "nameOrig",
    "oldbalanceOrg",
    "newbalanceOrig",
    "nameDest",
    "oldbalanceDest",
    "newbalanceDest",
    "isFraud",
    "isFlaggedFraud",
)

MAX_MONEY = Decimal("9999999999999999.99")


def validate_header(fieldnames: list[str] | None) -> None:
    if tuple(fieldnames or ()) != EXPECTED_HEADER:
        raise ValueError(
            f"Unexpected CSV header: {fieldnames!r}; "
            f"expected {EXPECTED_HEADER!r}"
        )


def parse_step(value: str) -> int:
    if not value or not value.isascii() or not value.isdecimal():
        raise ValueError(f"Invalid step: {value!r}")

    result = int(value)

    if result > 2_147_483_647:
        raise ValueError(f"Step exceeds PostgreSQL INTEGER range: {value!r}")

    return result


def parse_money(value: str, *, nonnegative: bool = False) -> Decimal:
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid monetary value: {value!r}") from exc

    if not result.is_finite():
        raise ValueError(f"Monetary value must be finite: {value!r}")

    if abs(result) > MAX_MONEY:
        raise ValueError(f"Monetary value exceeds NUMERIC(18,2): {value!r}")

    if result.as_tuple().exponent < -2:
        raise ValueError(f"More than two decimal places: {value!r}")

    if nonnegative and result < 0:
        raise ValueError(f"Monetary value must be nonnegative: {value!r}")

    return result


def parse_flag(value: str) -> bool:
    if value == "0":
        return False
    if value == "1":
        return True

    raise ValueError(f"Expected fraud flag '0' or '1', got {value!r}")