import argparse
import hashlib
import time
from pathlib import Path

from fraud_loss_etl.csv_reader import iter_transactions


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Hash and validate a PaySim CSV without loading a database."
    )
    parser.add_argument("path", type=Path)
    args = parser.parse_args()

    started = time.perf_counter()

    print(f"File: {args.path.name}", flush=True)
    digest = file_sha256(args.path)
    print(f"SHA-256: {digest}", flush=True)

    row_count = 0

    for transaction in iter_transactions(args.path):
        row_count = transaction["source_row_number"]

        if row_count % 500_000 == 0:
            print(f"Validated {row_count:,} records...", flush=True)

    if row_count == 0:
        raise ValueError("CSV contains no transaction records")

    elapsed = time.perf_counter() - started

    print(f"Validation succeeded: {row_count:,} records", flush=True)
    print(f"Elapsed: {elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    main()