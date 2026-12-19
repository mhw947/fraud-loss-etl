from datetime import datetime, timedelta, timezone

import pytest

from fraud_loss_etl.identity import (
    derive_event_time,
    make_transaction_id,
)


FILE_HASH = "a" * 64


def test_transaction_id_is_stable():
    first = make_transaction_id(FILE_HASH, 100)
    second = make_transaction_id(FILE_HASH, 100)

    assert first == second
    assert len(first) == 64


def test_different_source_records_have_different_ids():
    first = make_transaction_id(FILE_HASH, 100)

    assert first != make_transaction_id(FILE_HASH, 101)
    assert first != make_transaction_id("b" * 64, 100)


@pytest.mark.parametrize("row_number", [0, -1, 1.5, True])
def test_rejects_invalid_row_number(row_number):
    with pytest.raises(ValueError):
        make_transaction_id(FILE_HASH, row_number)


def test_rejects_invalid_file_hash():
    with pytest.raises(ValueError):
        make_transaction_id("not-a-hash", 1)


def test_step_maps_to_declared_simulation_time():
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)

    assert derive_event_time(0, start) == start
    assert derive_event_time(1, start) == (
        start + timedelta(hours=1)
    )
    assert derive_event_time(24, start) == (
        start + timedelta(days=1)
    )


def test_normalizes_start_to_utc():
    start = datetime(
        2025, 1, 1,
        tzinfo=timezone(timedelta(hours=8)),
    )

    assert derive_event_time(0, start) == datetime(
        2024, 12, 31, 16,
        tzinfo=timezone.utc,
    )


def test_rejects_start_without_timezone():
    with pytest.raises(ValueError):
        derive_event_time(1, datetime(2025, 1, 1))


@pytest.mark.parametrize("step", [-1, 1.5, True])
def test_rejects_invalid_step(step):
    with pytest.raises(ValueError):
        derive_event_time(
            step,
            datetime(2025, 1, 1, tzinfo=timezone.utc),
        )