import hashlib
import re
from datetime import datetime, timedelta, timezone


SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")


def make_transaction_id(
    source_file_sha256: str,
    source_row_number: int,
) -> str:
    if SHA256_PATTERN.fullmatch(source_file_sha256) is None:
        raise ValueError("Expected a lowercase SHA-256 hex digest")

    if type(source_row_number) is not int or source_row_number < 1:
        raise ValueError("Source row number must be a positive integer")

    identity = (
        f"paysim:v1:{source_file_sha256}:{source_row_number}"
    )

    return hashlib.sha256(identity.encode("ascii")).hexdigest()


def derive_event_time(
    step: int,
    simulation_start: datetime,
) -> datetime:
    if type(step) is not int or step < 0:
        raise ValueError("Step must be a nonnegative integer")

    if (
        simulation_start.tzinfo is None
        or simulation_start.utcoffset() is None
    ):
        raise ValueError("Simulation start must include a timezone")

    utc_start = simulation_start.astimezone(timezone.utc)

    return utc_start + timedelta(hours=step)