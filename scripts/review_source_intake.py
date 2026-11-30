"""Verify raw sources and report approved-plan readiness without publishing or printing bodies."""

import argparse
import json
from pathlib import Path

from fourgoats_assistant.bootstrap.source_intake import dry_run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument(
        "--sidecar",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "docs/source-intake/corpus.json",
    )
    parser.add_argument("--approval-plan", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = (
        json.dumps(
            dry_run(args.bundle, args.sidecar, args.approval_plan), ensure_ascii=False, indent=2
        )
        + "\n"
    )
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
