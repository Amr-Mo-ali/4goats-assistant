"""Runtime launcher behavior; actual container checks establish Linux permissions."""

import os

import pytest

from containers.entrypoint import prepare_pgpass


@pytest.mark.skipif(os.name != "posix", reason="Mode 0600 is a Linux container boundary")
def test_mounted_password_is_copied_to_private_file(tmp_path):
    source = tmp_path / "mounted"
    source.write_bytes(b"db:5432:example:user:synthetic-password\n")
    source.chmod(0o644)
    destination = tmp_path / "private/pgpass"
    prepare_pgpass(source, destination)
    assert destination.read_bytes() == source.read_bytes()
    assert destination.stat().st_mode & 0o777 == 0o600
    destination.chmod(0o644)
    prepare_pgpass(source, destination)
    assert destination.stat().st_mode & 0o777 == 0o600


@pytest.mark.skipif(os.name != "posix", reason="Runtime launcher executes inside Linux")
def test_empty_password_file_fails_without_copying(tmp_path):
    source = tmp_path / "empty"
    source.write_bytes(b"")
    with pytest.raises(ValueError, match="invalid password file"):
        prepare_pgpass(source, tmp_path / "output")
