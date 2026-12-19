import pytest

from fraud_loss_etl.sampling import reservoir_sample


def records(count):
    for number in range(1, count + 1):
        yield {"source_row_number": number}


def test_same_seed_produces_same_sample():
    first = reservoir_sample(records(100), 10, seed=42)
    second = reservoir_sample(records(100), 10, seed=42)

    assert first == second
    assert len(first) == 10

    numbers = [row["source_row_number"] for row in first]
    assert numbers == sorted(numbers)
    assert len(set(numbers)) == 10
    assert all(1 <= number <= 100 for number in numbers)


def test_sample_consumes_entire_source():
    visited = []

    def source():
        for row in records(20):
            visited.append(row["source_row_number"])
            yield row

    reservoir_sample(source(), 5)

    assert visited == list(range(1, 21))


def test_sample_can_include_entire_source():
    assert reservoir_sample(records(5), 5) == list(records(5))


def test_rejects_insufficient_records():
    with pytest.raises(ValueError, match="source contains 3"):
        reservoir_sample(records(3), 5)


@pytest.mark.parametrize("size", [0, -1, 1.5, True])
def test_rejects_invalid_sample_size(size):
    with pytest.raises(ValueError):
        reservoir_sample(records(10), size)