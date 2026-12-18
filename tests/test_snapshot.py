import pytest

from fraud_loss_etl.inspect_file import file_sha256
from fraud_loss_etl.snapshot import snapshot_file


def test_snapshot_preserves_bytes_and_hash(tmp_path):
    source = tmp_path / "transactions.csv"
    original = b"step,type\r\n1,PAYMENT\r\n"
    source.write_bytes(original)

    with snapshot_file(source) as snapshot:
        snapshot_path = snapshot.path

        assert snapshot.path != source
        assert snapshot.path.read_bytes() == original
        assert snapshot.source_filename == "transactions.csv"
        assert snapshot.sha256 == file_sha256(source)

        # Changes to the original after copying must not affect the snapshot.
        source.write_bytes(b"changed")

        assert snapshot.path.read_bytes() == original
        assert snapshot.sha256 == file_sha256(snapshot.path)

    assert not snapshot_path.exists()


def test_snapshot_is_removed_after_failure(tmp_path):
    source = tmp_path / "transactions.csv"
    source.write_bytes(b"example")

    with pytest.raises(RuntimeError, match="Simulated loading failure"):
        with snapshot_file(source) as snapshot:
            snapshot_path = snapshot.path

            raise RuntimeError("Simulated loading failure")

    assert not snapshot_path.exists()
    assert source.read_bytes() == b"example"