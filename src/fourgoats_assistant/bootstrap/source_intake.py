"""Bounded, explicit offline raw verification and editorial dry runs. No database access."""

import csv
import hashlib
from pathlib import Path
from typing import Any

from fourgoats_assistant.modules.knowledge.api import prepare_intake_plan, prepare_reviewed_artifact
from fourgoats_assistant.modules.knowledge.intake_contracts import (
    IntakeBlocked,
    IntakeManifest,
    IntakePublicationPlan,
    ReviewedDraft,
)


def bounded_read(root: Path, relative: str, limit: int = 100_000) -> bytes:
    base = root.resolve(strict=True)
    path = (base / relative).resolve(strict=True)
    if not path.is_relative_to(base) or not path.is_file():
        raise IntakeBlocked("invalid_input_path")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise IntakeBlocked("input_too_large")
    return data


def duplicate_inputs(inputs: dict[str, bytes]) -> list[list[str]]:
    groups: dict[str, list[str]] = {}
    for name, content in inputs.items():
        groups.setdefault(hashlib.sha256(content).hexdigest(), []).append(name)
    return [sorted(names) for names in groups.values() if len(names) > 1]


def load_verified_intake(bundle: Path, sidecar: Path) -> IntakeManifest:
    # The reviewed sidecar is local editorial input; raw content never selects paths.
    manifest = IntakeManifest.model_validate_json(
        bounded_read(sidecar.parent, sidecar.name, 200_000)
    )
    data = manifest.model_dump(mode="json")
    raw: dict[str, bytes] = {}
    digests: dict[str, str] = {}
    for name, expected in data["raw_sources"].items():
        if name not in {
            "Backend.md",
            "Flutter.md",
            "4GOATS_knowledge_base.md",
            "4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md",
        }:
            raise IntakeBlocked("invalid_source")
        content = bounded_read(bundle, "raw/" + name)
        digest = hashlib.sha256(content).hexdigest()
        if digest != expected:
            raise IntakeBlocked("raw_digest_mismatch")
        raw[name], digests[name] = content, digest
    if len(raw) != 4:
        raise IntakeBlocked("incomplete_raw_inventory")
    worksheet = list(
        csv.DictReader(
            bounded_read(bundle, "review/review-units.csv").decode("utf-8-sig").splitlines()
        )
    )
    expected_units = {row["unit_id"]: row for row in worksheet}
    if len(expected_units) != len(worksheet) or set(expected_units) != {
        u["id"] for u in data["units"]
    }:
        raise IntakeBlocked("worksheet_mismatch")
    for unit in data["units"]:
        row = expected_units[unit["id"]]
        if (
            unit["source_file"] != row["source_file"]
            or unit["source_lines"] != row["source_lines"]
            or unit["proposed_use"] != row["proposed_use"]
            or row["publication_approved"] != "false"
            or unit["publication_approved"] is not False
        ):
            raise IntakeBlocked("worksheet_requires_new_review")
    seen: set[str] = set()
    for value in data["drafts"]:
        draft = ReviewedDraft.model_validate(value)
        if draft.id in seen:
            raise IntakeBlocked("duplicate_draft_id")
        seen.add(draft.id)
        for span in draft.sources:
            if (
                span.file not in raw
                or span.sha256 != digests[span.file]
                or span.last_line < span.first_line
                or span.last_line > len(raw[span.file].splitlines())
            ):
                raise IntakeBlocked("invalid_source_mapping")
    return manifest


def dry_run(bundle: Path, sidecar: Path, approval_plan: Path | None = None) -> dict[str, Any]:
    manifest = load_verified_intake(bundle, sidecar)
    plan = (
        IntakePublicationPlan.model_validate_json(
            bounded_read(approval_plan.parent, approval_plan.name, 250_000)
        )
        if approval_plan is not None
        else None
    )
    artifacts = prepare_intake_plan(manifest, plan) if plan is not None else ()
    prepared = {artifact.metadata.document_id: artifact for artifact in artifacts}
    result: list[dict[str, Any]] = []
    for draft in manifest.drafts:
        artifact = prepared.get(draft.id)
        if artifact is not None:
            result.append(
                {
                    "id": draft.id,
                    "digest": draft.digest,
                    "status": "ready",
                    "document_id": artifact.metadata.document_id,
                    "revision": artifact.metadata.revision,
                    "content_sha256": artifact.content_sha256,
                    "effective_from": artifact.metadata.effective_from.isoformat(),
                    "owner": artifact.metadata.owner,
                }
            )
        else:
            try:
                prepare_reviewed_artifact(draft, None)
            except IntakeBlocked as error:
                result.append(
                    {
                        "id": draft.id,
                        "digest": draft.digest,
                        "status": "blocked",
                        "category": error.category,
                        "blockers": list(draft.blockers),
                    }
                )
            else:
                raise IntakeBlocked("unexpected_publication_approval")
    raw = {name: bounded_read(bundle, "raw/" + name) for name in manifest.raw_sources}
    return {
        "schema_version": 1,
        "raw_verified": sorted(raw),
        "duplicate_sources": duplicate_inputs(raw),
        "units": manifest.model_dump(mode="json")["units"],
        "drafts": result,
        "published": 0,
        "database_access": False,
    }
