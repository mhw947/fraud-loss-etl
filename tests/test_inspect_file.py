from fraud_loss_etl.inspect_file import file_sha256


def test_file_sha256_matches_known_value(tmp_path):
    path = tmp_path / "example.txt"
    path.write_bytes(b"abc")

    assert file_sha256(path) == (
        "ba7816bf8f01cfea414140de5dae2223"
        "b00361a396177a9cb410ff61f20015ad"
    )