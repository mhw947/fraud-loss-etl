import random
from collections.abc import Iterable


def reservoir_sample(
    records: Iterable[dict],
    sample_size: int,
    seed: int = 42,
) -> list[dict]:
    if type(sample_size) is not int or sample_size < 1:
        raise ValueError("sample_size must be a positive integer")

    rng = random.Random(seed)
    sample = []
    total = 0

    for total, record in enumerate(records, start=1):
        if total <= sample_size:
            sample.append(record)
        else:
            position = rng.randrange(total)

            if position < sample_size:
                sample[position] = record

    if total < sample_size:
        raise ValueError(
            f"Requested {sample_size} records, but source contains {total}"
        )

    return sorted(sample, key=lambda row: row["source_row_number"])