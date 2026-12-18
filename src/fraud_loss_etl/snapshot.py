import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from fraud_loss_etl.inspect_file import file_sha256


@dataclass(frozen=True)
class FileSnapshot:
    path: Path
    source_filename: str
    sha256: str


@contextmanager
def snapshot_file(source_path: str | Path) -> Iterator[FileSnapshot]:
    source_path = Path(source_path)

    with TemporaryDirectory(prefix="paysim-") as directory:
        snapshot_path = Path(directory) / "source.csv"

        with source_path.open("rb") as source:
            with snapshot_path.open("wb") as destination:
                shutil.copyfileobj(
                    source,
                    destination,
                    length=1024 * 1024,
                )

        snapshot = FileSnapshot(
            path=snapshot_path,
            source_filename=source_path.name,
            sha256=file_sha256(snapshot_path),
        )

        yield snapshot