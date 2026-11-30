"""Editorial decisions and immutable bindings, without storage or model dependencies."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from fourgoats_assistant.bootstrap.source_intake import bounded_read, dry_run, duplicate_inputs
from fourgoats_assistant.modules.knowledge.api import (
    PublicationService,
    prepare_reviewed_artifact,
)
from fourgoats_assistant.modules.knowledge.contracts import (
    DocumentMetadata,
    PublicationAuthorization,
    PublicationState,
)
from fourgoats_assistant.modules.knowledge.intake_contracts import (
    IntakeApproval,
    IntakeBlocked,
    ReviewedDraft,
    SourceSpan,
)

ROOT = Path(__file__).resolve().parents[1]
SIDECAR = ROOT / "docs/source-intake/corpus.json"


def draft(**changes: object) -> ReviewedDraft:
    value = dict(
        id="reviewed-topic",
        title="Product",
        content="Synthetic approved content.",
        sources=(
            SourceSpan(
                file="4GOATS_knowledge_base.md", sha256="a" * 64, first_line=12, last_line=16
            ),
        ),
        transformations=("Reviewed English summary.",),
        reviewer="trusted-reviewer",
        review_status="reviewed",
        blockers=(),
    )
    return ReviewedDraft.model_validate(value | changes)


def test_publication_uses_original_services_and_retry_after_withdrawal(
    metadata: DocumentMetadata, publication_catalog: object
) -> None:
    # The shared fixture also runs against PostgreSQL when explicitly requested.
    from typing import cast

    from fourgoats_assistant.modules.knowledge.ports import PublicationCatalog

    unit = draft(title=metadata.title)
    approval = IntakeApproval(
        draft_digest=unit.digest, reviewer="trusted-reviewer", metadata=metadata
    )
    artifact = prepare_reviewed_artifact(unit, approval)
    service = PublicationService(
        cast(PublicationCatalog, publication_catalog),
        PublicationAuthorization(
            publishers=frozenset({"publisher"}), withdrawers=frozenset({"publisher"})
        ),
    )
    at = metadata.effective_from
    first = service.publish(artifact, actor="publisher", now=at)
    assert (
        service.publish(prepare_reviewed_artifact(unit, approval), actor="publisher", now=at)
        == first
    )
    withdrawn = service.withdraw(metadata.document_id, metadata.revision, actor="publisher", now=at)
    assert service.publish(artifact, actor="publisher", now=at) == withdrawn
    assert withdrawn.state is PublicationState.WITHDRAWN


@pytest.mark.parametrize(
    "changes",
    [
        {"review_status": "pending"},
        {"review_status": "held"},
        {"blockers": ("inherited_pending",)},
        {"blockers": ("placeholder",)},
        {"blockers": ("cross_source_conflict",)},
        {"reviewer": None},
        {"blockers": ("role_context_unenforced",)},
    ],
)
def test_approval_does_not_clear_unresolved_editorial_gates(
    changes: dict[str, object], metadata: DocumentMetadata
) -> None:
    unit = draft(title=metadata.title, **changes)
    approval = IntakeApproval(
        draft_digest=unit.digest, reviewer="trusted-reviewer", metadata=metadata
    )
    with pytest.raises(IntakeBlocked):
        prepare_reviewed_artifact(unit, approval)


def test_content_or_editorial_changes_invalidate_approval(metadata: DocumentMetadata) -> None:
    original = draft(title=metadata.title)
    approval = IntakeApproval(
        draft_digest=original.digest, reviewer="trusted-reviewer", metadata=metadata
    )
    assert original.digest == draft(title=metadata.title).digest
    changed = original.model_copy(update={"content": original.content + " Changed."})
    with pytest.raises(IntakeBlocked):
        prepare_reviewed_artifact(changed, approval)


def test_unknown_applicability_and_effective_time_are_not_invented(
    metadata_payload: dict[str, object],
) -> None:
    for field in ("applicability", "effective_from", "owner", "revision"):
        missing = {k: v for k, v in metadata_payload.items() if k != field}
        with pytest.raises(ValidationError):
            IntakeApproval(draft_digest="a" * 64, reviewer="trusted", metadata=missing)


def test_exclude_internal_source_and_reversed_ranges() -> None:
    for changes in ({"file": "Backend.md"}, {"first_line": 10, "last_line": 2}):
        with pytest.raises(ValidationError):
            SourceSpan.model_validate(
                dict(file="Flutter.md", sha256="a" * 64, first_line=1, last_line=2) | changes
            )


def test_duplicate_detection_is_exact_bytes() -> None:
    assert duplicate_inputs({"a.md": b"same", "copy.md": b"same", "different.md": b"same\r\n"}) == [
        ["a.md", "copy.md"]
    ]


def test_bounded_loader_rejects_escape_and_oversize(tmp_path: Path) -> None:
    inside = tmp_path / "inside"
    inside.mkdir()
    (tmp_path / "outside.md").write_bytes(b"private")
    (inside / "large.md").write_bytes(b"long")
    with pytest.raises(IntakeBlocked):
        bounded_read(inside, "../outside.md")
    with pytest.raises(IntakeBlocked):
        bounded_read(inside, "large.md", limit=3)


def test_committed_drafts_preserve_blockers_and_have_no_approval() -> None:
    sidecar = json.loads(SIDECAR.read_text(encoding="utf-8"))
    assert len(sidecar["units"]) == 18
    assert all(u["publication_approved"] is False for u in sidecar["units"])
    for value in sidecar["drafts"]:
        unit = ReviewedDraft.model_validate(value)
        assert unit.reviewer is None and unit.review_status in ("pending", "held")
        assert unit.blockers
        assert all(s.file != "Backend.md" for s in unit.sources)
        with pytest.raises(IntakeBlocked):
            prepare_reviewed_artifact(unit, None)
    navigation = next(d for d in sidecar["drafts"] if d["id"] == "mobile-packages-navigation")
    assert "role_context_unenforced" in navigation["blockers"]
    assert "damaged_labels" in navigation["blockers"]
    assert (
        next(u for u in sidecar["units"] if u["id"] == "master-instructions-owner-notes")[
            "proposed_use"
        ]
        == "editorial_reference_only"
    )
    assert (
        next(u for u in sidecar["units"] if u["id"] == "arabic-persona-instructions")[
            "proposed_use"
        ]
        == "prompt_and_eval_reference_only"
    )


def test_dry_run_verifies_bytes_and_mappings_without_database(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    (bundle / "raw").mkdir(parents=True)
    (bundle / "review").mkdir()
    import csv
    import hashlib

    names = [
        "Backend.md",
        "Flutter.md",
        "4GOATS_knowledge_base.md",
        "4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md",
    ]
    for name in names:
        (bundle / "raw" / name).write_bytes(b"synthetic\n")
    worksheet = bundle / "review/review-units.csv"
    with worksheet.open("w", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "unit_id",
                "source_file",
                "source_lines",
                "proposed_use",
                "publication_approved",
            ],
        )
        writer.writeheader()
        writer.writerow(
            dict(
                unit_id="unit",
                source_file="Flutter.md",
                source_lines="1-1",
                proposed_use="draft_customer_candidate",
                publication_approved="false",
            )
        )
    unit = draft(
        review_status="pending",
        reviewer=None,
        blockers=("owner_approval",),
        sources=(
            SourceSpan(
                file="Flutter.md",
                sha256=hashlib.sha256(b"synthetic\n").hexdigest(),
                first_line=1,
                last_line=1,
            ),
        ),
    )
    data = dict(
        schema_version=1,
        raw_sources={name: hashlib.sha256(b"synthetic\n").hexdigest() for name in names},
        units=[
            dict(
                id="unit",
                source_file="Flutter.md",
                source_lines="1-1",
                proposed_use="draft_customer_candidate",
                publication_approved=False,
                release_evidence="unknown",
                blocker="owner approval required",
            )
        ],
        drafts=[unit.model_dump(mode="json")],
    )
    sidecar = tmp_path / "sidecar.json"
    sidecar.write_text(json.dumps(data))
    result = dry_run(bundle, sidecar)
    assert result["published"] == 0 and result["database_access"] is False
    assert result["drafts"][0]["status"] == "blocked"
    assert len(result["duplicate_sources"][0]) == 4
    (bundle / "raw/Flutter.md").write_bytes(b"modified")
    with pytest.raises(IntakeBlocked, match="raw_digest_mismatch"):
        dry_run(bundle, sidecar)


def test_arabic_overview_survives_utf8_intake_and_stays_blocked() -> None:
    sidecar = json.loads(SIDECAR.read_bytes().decode("utf-8"))
    draft = ReviewedDraft.model_validate(
        next(value for value in sidecar["drafts"] if value["id"] == "company-overview-ar")
    )
    assert draft.title == "نبذة عن 4GOATS"
    assert draft.content.startswith("مسودة للمراجعة، ليست معلومة معتمدة للنشر.")
    assert sum("\u0600" <= char <= "\u06ff" for char in draft.content) > 100
    assert draft.content.encode("utf-8").decode("utf-8") == draft.content
    assert draft.reviewer is None and draft.review_status == "pending"
    assert {"inherited_pending", "owner_approval", "applicability_unknown"} <= set(draft.blockers)
    report = json.loads((SIDECAR.parent / "dry-run.json").read_text(encoding="utf-8"))
    outcome = next(value for value in report["drafts"] if value["id"] == draft.id)
    assert outcome["digest"] == draft.digest and outcome["status"] == "blocked"
    with pytest.raises(IntakeBlocked):
        prepare_reviewed_artifact(draft, None)
