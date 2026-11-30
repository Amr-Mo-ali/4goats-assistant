"""Explicit source-verified local administration; no scanning or startup publication."""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from fourgoats_assistant.bootstrap.intake import (
    CORPUS_CONFIG,
    compose_intake_services,
    load_operator,
    verify_intake,
)
from fourgoats_assistant.bootstrap.source_intake import bounded_read, dry_run, load_verified_intake
from fourgoats_assistant.modules.knowledge.api import import_reviewed_intake, prepare_intake_plan
from fourgoats_assistant.modules.knowledge.contracts import (
    CatalogStorageError,
    IngestionError,
    PublicationError,
)
from fourgoats_assistant.modules.knowledge.intake_contracts import (
    IntakeBlocked,
    IntakePublicationPlan,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--approval-plan", type=Path, required=True)
    parser.add_argument("--operator-config", type=Path, required=True)
    parser.add_argument("--report-dir", type=Path, required=True)
    parser.add_argument("operation", choices=("dry-run", "publish", "verify"))
    args = parser.parse_args(argv)
    try:
        # Every operation performs a fresh source-verified dry run before opening storage.
        readiness = dry_run(args.bundle, args.manifest, args.approval_plan)
        if args.operation == "dry-run":
            report = readiness
        else:
            manifest = load_verified_intake(args.bundle, args.manifest)
            plan = IntakePublicationPlan.model_validate_json(
                bounded_read(args.approval_plan.parent, args.approval_plan.name, 250_000)
            )
            artifacts = prepare_intake_plan(manifest, plan)
            operator = load_operator(args.operator_config)
            publications, ingestion = compose_intake_services(operator)
            now = datetime.now(UTC)
            report = {
                "target_category": operator.target_category,
                "database": operator.database,
                "schema": operator.schema_name,
                "owner": plan.owner,
                "actor": operator.actor,
                "configuration_id": CORPUS_CONFIG.configuration_id,
            }
            if args.operation == "publish":
                results = import_reviewed_intake(
                    manifest,
                    plan,
                    publications,
                    ingestion,
                    CORPUS_CONFIG,
                    actor=operator.actor,
                    now=now,
                )
                report["documents"] = [result.model_dump(mode="json") for result in results]
            else:
                report["documents"] = verify_intake(artifacts, publications, ingestion, now=now)
        args.report_dir.mkdir(parents=True, exist_ok=True)
        destination = args.report_dir / (args.operation + ".json")
        destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
        print(json.dumps({"operation": args.operation, "result": "passed"}))
        return 0
    except (
        IntakeBlocked,
        PublicationError,
        IngestionError,
        CatalogStorageError,
        ValueError,
        OSError,
        TypeError,
    ) as error:
        print("Intake failed: " + type(error).__name__, file=sys.stderr)
        if args.operation == "publish":
            print(
                "Partial or uncertain writes may exist. Reconcile exact frozen identities "
                "before retrying the unchanged plan.",
                file=sys.stderr,
            )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
