"""Bound the small startup suite so a broken local event loop cannot hang checks forever."""

import subprocess
import sys


def main() -> int:
    try:
        completed = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", *sys.argv[1:]],
            timeout=45,
            check=False,
        )
    except subprocess.TimeoutExpired:
        print(
            "Startup tests exceeded 45 seconds. Check the local Python runtime and "
            "asyncio/socketpair; see docs/verification.md. The test suite has NOT passed.",
            file=sys.stderr,
        )
        return 124
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
