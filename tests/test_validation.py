from decimal import Decimal

import pytest

from fraud_loss_etl.validation import (
    EXPECTED_HEADER,
    parse_flag,
    parse_money,
    parse_step,
    validate_header,
)


def test_valid_header():
    validate_header(list(EXPECTED_HEADER))


@pytest.mark.parametrize(
    "header",
    [
        None,
        [],
        list(EXPECTED_HEADER[:-1]),
        list(reversed(EXPECTED_HEADER)),
    ],
)
def test_invalid_header(header):
    with pytest.raises(ValueError):
        validate_header(header)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0", 0),
        ("1", 1),
        ("744", 744),
    ],
)
def test_valid_step(raw, expected):
    assert parse_step(raw) == expected


@pytest.mark.parametrize("raw", ["", "-1", "1.5", "abc", "2147483648"])
def test_invalid_step(raw):
    with pytest.raises(ValueError):
        parse_step(raw)


@pytest.mark.parametrize("raw", ["0", "12.34", "-12.34"])
def test_valid_money(raw):
    result = parse_money(raw)

    assert isinstance(result, Decimal)
    assert result == Decimal(raw)


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "abc",
        "NaN",
        "Infinity",
        "1.001",
        "1.230",
        "10000000000000000.00",
    ],
)
def test_invalid_money(raw):
    with pytest.raises(ValueError):
        parse_money(raw)


def test_negative_transaction_amount():
    with pytest.raises(ValueError):
        parse_money("-0.01", nonnegative=True)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("0", False), ("1", True)],
)
def test_valid_flag(raw, expected):
    assert parse_flag(raw) is expected


@pytest.mark.parametrize("raw", ["", "2", "-1", "true", "False"])
def test_invalid_flag(raw):
    with pytest.raises(ValueError):
        parse_flag(raw)