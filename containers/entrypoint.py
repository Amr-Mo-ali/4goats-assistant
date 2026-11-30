"""Copy a mounted libpq secret to private tmpfs, then replace this launcher."""

import os
import sys
from pathlib import Path


def prepare_pgpass(source: Path, destination: Path) -> None:
    data = source.read_bytes()
    if not data or len(data) > 16_000:
        raise ValueError("invalid password file")
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(data)


def main() -> None:
    try:
        source = Path("/run/secrets/pgpass")
        if source.exists():
            prepare_pgpass(source, Path("/run/fourgoats/pgpass"))
    except (ValueError, OSError):
        raise SystemExit("Container credential preparation failed.") from None
    if len(sys.argv) < 2:
        raise SystemExit("An explicit command is required.")
    os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == "__main__":
    main()
