"""Owner decisions do not grant publisher authority or bypass immutable source bindings."""

import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from fourgoats_assistant.modules.knowledge.api import (
    ChunkIngestionService,
    PublicationService,
    import_reviewed_intake,
    prepare_intake_plan,
)
from fourgoats_assistant.modules.knowledge.contracts import (
    IngestionReceipt,
    PublicationAuthorization,
    PublicationDenied,
    PublicationState,
)
from fourgoats_assistant.modules.knowledge.intake_contracts import (
    IntakeBlocked,
    IntakeManifest,
    IntakePublicationPlan,
)
from fourgoats_assistant.modules.knowledge.ports import ChunkSetStorage
from scripts.evaluate_curated_corpus import CONFIG

DIRECTORY = Path(__file__).resolve().parents[1] / "docs/source-intake"


def approved_inputs() -> tuple[IntakeManifest, IntakePublicationPlan]:
    return (
        IntakeManifest.model_validate_json((DIRECTORY / "curated-corpus.json").read_bytes()),
        IntakePublicationPlan.model_validate_json(
            (DIRECTORY / "publication-plan.json").read_bytes()
        ),
    )


def services(catalog):
    publications = PublicationService(
        catalog, PublicationAuthorization(frozenset({"publisher"}), frozenset({"withdrawer"}))
    )
    storage = MagicMock(spec=ChunkSetStorage)
    storage.get_source.side_effect = catalog.get
    receipts = {}

    def finalize(proposed, *, now):
        key = proposed.ingestion_id
        if key not in receipts:
            receipts[key] = IngestionReceipt(proposed, now)
        return receipts[key]

    storage.finalize.side_effect = finalize
    return publications, ChunkIngestionService(storage)


def test_complete_plan_has_frozen_owner_scope_and_small_self_contained_units() -> None:
    manifest, plan = approved_inputs()
    artifacts = prepare_intake_plan(manifest, plan)
    assert len(artifacts) == 38 and len(manifest.drafts) == 48
    assert plan.owner == "Amr Mohamed"
    for artifact in artifacts:
        m = artifact.metadata
        assert m.owner == "Amr Mohamed" and m.revision == "approved-general-1"
        assert m.applicability.kind == "version_independent"
        assert tuple(p.value for p in m.applicability.platforms) == ("android", "ios", "website")
        assert len(artifact.content.decode("utf8")) <= CONFIG.max_characters
        assert "Backend.md" not in {
            s.file for d in manifest.drafts if d.id == m.document_id for s in d.sources
        }
    assert all(d.blockers for d in manifest.drafts if d.review_status == "held")


def test_owner_is_not_an_authorized_publishing_actor(publication_catalog) -> None:
    manifest, plan = approved_inputs()
    publications, ingestion = services(publication_catalog)
    now = max(a.metadata.effective_from for a in plan.approvals)
    with pytest.raises(PublicationDenied):
        import_reviewed_intake(
            manifest, plan, publications, ingestion, CONFIG, actor="Amr Mohamed", now=now
        )
    assert all(
        publications.get_revision(a.metadata.document_id, a.metadata.revision) is None
        for a in plan.approvals
    )


def test_import_retries_preserve_metadata_and_withdrawal(publication_catalog) -> None:
    manifest, plan = approved_inputs()
    publications, ingestion = services(publication_catalog)
    now = max(a.metadata.effective_from for a in plan.approvals)
    first = import_reviewed_intake(
        manifest, plan, publications, ingestion, CONFIG, actor="publisher", now=now
    )
    original = [publications.get_revision(r.document_id, r.revision) for r in first]
    assert (
        import_reviewed_intake(
            manifest,
            plan,
            publications,
            ingestion,
            CONFIG,
            actor="publisher",
            now=now + timedelta(days=1),
        )
        == first
    )
    assert [publications.get_revision(r.document_id, r.revision) for r in first] == original
    target = first[0]
    publications.withdraw(target.document_id, target.revision, actor="withdrawer", now=now)
    retry = import_reviewed_intake(
        manifest,
        plan,
        publications,
        ingestion,
        CONFIG,
        actor="publisher",
        now=now + timedelta(days=1),
    )
    assert retry[0].publication_state == PublicationState.WITHDRAWN
    assert retry[0].ingestion_id is None
    assert all(
        publications.get_revision(d.id, "approved-general-1") is None
        for d in manifest.drafts
        if d.review_status == "held"
    )


@pytest.mark.parametrize("kind", ["digest", "owner", "approval", "blocker", "duplicate", "orphan"])
def test_invalid_complete_plan_is_rejected_before_any_write(kind: str) -> None:
    manifest, plan = approved_inputs()
    first = plan.approvals[0]
    if kind == "digest":
        plan = plan.model_copy(
            update={
                "approvals": (first.model_copy(update={"draft_digest": "0" * 64}),)
                + plan.approvals[1:]
            }
        )
    elif kind == "owner":
        plan = plan.model_copy(update={"owner": "another-owner"})
    elif kind == "approval":
        plan = plan.model_copy(update={"approvals": plan.approvals[1:]})
    elif kind == "duplicate":
        plan = plan.model_copy(update={"approvals": plan.approvals + (first,)})
    elif kind == "orphan":
        metadata = first.metadata.model_copy(update={"document_id": "unknown"})
        plan = plan.model_copy(
            update={
                "approvals": (first.model_copy(update={"metadata": metadata}),) + plan.approvals[1:]
            }
        )
    else:
        draft = manifest.drafts[0].model_copy(update={"blockers": ("explicitly_unconfirmed",)})
        manifest = manifest.model_copy(update={"drafts": (draft,) + manifest.drafts[1:]})
    publications = MagicMock(spec=PublicationService)
    ingestion = MagicMock(spec=ChunkIngestionService)
    with pytest.raises(IntakeBlocked):
        import_reviewed_intake(
            manifest,
            plan,
            publications,
            ingestion,
            CONFIG,
            actor="publisher",
            now=first.metadata.effective_from,
        )
    publications.publish.assert_not_called()
    ingestion.ingest.assert_not_called()


def test_explicit_scopes_respect_existing_budget_and_cover_only_approvals() -> None:
    from fourgoats_assistant.modules.knowledge.contracts import RevisionIdentity
    from fourgoats_assistant.modules.retrieval.contracts import RevisionScope

    _, plan = approved_inputs()
    scopes = [
        RevisionScope(
            tuple(
                RevisionIdentity(**v)
                for v in json.loads((DIRECTORY / ("scope-" + language + ".json")).read_bytes())
            )
        )
        for language in ("en", "ar")
    ]
    assert all(len(s.revisions) <= s.limits.max_revisions == 32 for s in scopes)
    assert {v for s in scopes for v in s.revisions} == {
        RevisionIdentity(a.metadata.document_id, a.metadata.revision) for a in plan.approvals
    }


def test_new_effective_times_are_persisted_not_recomputed() -> None:
    manifest, plan = approved_inputs()
    first = prepare_intake_plan(manifest, plan)
    second = prepare_intake_plan(*approved_inputs())
    assert first == second
    before = (DIRECTORY / "publication-plan.json").read_bytes()
    prepare_intake_plan(*approved_inputs())
    assert (DIRECTORY / "publication-plan.json").read_bytes() == before
    assert [a.metadata.model_dump() for a in first] == [a.metadata.model_dump() for a in second]


def test_approved_plan_dry_run_verifies_provenance_before_readiness(tmp_path, metadata) -> None:
    import csv
    import hashlib

    from fourgoats_assistant.bootstrap.source_intake import dry_run
    from fourgoats_assistant.modules.knowledge.intake_contracts import (
        IntakeApproval,
        ReviewedDraft,
        SourceSpan,
    )

    bundle = tmp_path / "bundle"
    (bundle / "raw").mkdir(parents=True)
    (bundle / "review").mkdir()
    names = (
        "Backend.md",
        "Flutter.md",
        "4GOATS_knowledge_base.md",
        "4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md",
    )
    content = b"Source material.\n"
    digest = hashlib.sha256(content).hexdigest()
    for name in names:
        (bundle / "raw" / name).write_bytes(content)
    with (bundle / "review/review-units.csv").open("w", newline="") as stream:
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
                unit_id="topic",
                source_file="4GOATS_knowledge_base.md",
                source_lines="1-1",
                proposed_use="draft_customer_candidate",
                publication_approved="false",
            )
        )
    draft = ReviewedDraft(
        id=metadata.document_id,
        title=metadata.title,
        content="Reviewed topic.",
        sources=(
            SourceSpan(file="4GOATS_knowledge_base.md", sha256=digest, first_line=1, last_line=1),
        ),
        transformations=("Reviewed derivative.",),
        reviewer="Amr Mohamed",
        review_status="reviewed",
    )
    approved_metadata = type(metadata).model_validate(
        metadata.model_dump() | {"owner": "Amr Mohamed"}
    )
    approval = IntakeApproval(
        draft_digest=draft.digest, reviewer="Amr Mohamed", metadata=approved_metadata
    )
    manifest = IntakeManifest.model_validate(
        dict(
            schema_version=1,
            raw_sources={name: digest for name in names},
            units=[
                dict(
                    id="topic",
                    source_file="4GOATS_knowledge_base.md",
                    source_lines="1-1",
                    proposed_use="draft_customer_candidate",
                    publication_approved=False,
                    release_evidence="general",
                    blocker="historical worksheet approval absent",
                )
            ],
            drafts=[draft.model_dump(mode="json")],
        )
    )
    plan = IntakePublicationPlan(
        schema_version=1, owner="Amr Mohamed", decision_ref="test-scope", approvals=(approval,)
    )
    sidecar = tmp_path / "sidecar.json"
    approval_file = tmp_path / "approval.json"
    sidecar.write_text(manifest.model_dump_json(), encoding="utf8")
    approval_file.write_text(plan.model_dump_json(), encoding="utf8")
    assert dry_run(bundle, sidecar)["drafts"][0]["status"] == "blocked"
    report = dry_run(bundle, sidecar, approval_file)
    assert report["drafts"][0]["status"] == "ready" and report["published"] == 0
    assert not report["database_access"]
    (bundle / "raw/4GOATS_knowledge_base.md").write_bytes(b"Unreviewed replacement.")
    with pytest.raises(IntakeBlocked, match="raw_digest_mismatch"):
        dry_run(bundle, sidecar, approval_file)


def test_arabic_national_vision_case_is_a_real_arabic_question():
    question_set = json.loads((DIRECTORY / "curated-questions.json").read_bytes())
    case = next(item for item in question_set["cases"] if item["id"] == "national-vision-ar")
    assert case["question"] == "كيف ترتبط أهداف 4GOATS الرياضية برؤية المملكة 2030؟"
    assert any(0x0600 <= ord(character) <= 0x06FF for character in case["question"])
    assert case["expected_sources"] == ["general-national-vision-ar"]
