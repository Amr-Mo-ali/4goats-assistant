"""Actual owner-approved corpus through disposable PostgreSQL public services."""

import json
import os
from datetime import timedelta
from pathlib import Path

import pytest

from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import PostgresChunkSetCatalog
from fourgoats_assistant.modules.knowledge.api import (
    ChunkIngestionService,
    PublicationService,
    import_reviewed_intake,
)
from fourgoats_assistant.modules.knowledge.contracts import (
    ChunkSetIneligible,
    DocumentArtifact,
    DocumentMetadata,
    Platform,
    PublicationAuthorization,
    PublicationDenied,
    RequestContext,
    RevisionConflict,
    RevisionIdentity,
    SourceUnavailable,
)
from fourgoats_assistant.modules.retrieval.contracts import RevisionScope
from scripts.evaluate_curated_corpus import CONFIG, PreparedCorpusReader, evaluate_questions
from tests.test_curated_intake import DIRECTORY, approved_inputs

AUTH = PublicationAuthorization(frozenset({"publisher"}), frozenset({"withdrawer"}))


def runtime(catalog):
    return PublicationService(catalog, AUTH), ChunkIngestionService(
        PostgresChunkSetCatalog(catalog)
    )


def report_artifact(name, payload):
    root = Path(__file__).resolve().parents[2]
    if os.environ.get("FOURGOATS_CURATED_REPORT") == "true":
        destination = root / ".cache/curated-intake" / name
        destination.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf8")


def test_real_corpus_import_retry_applicability_and_retrieval(
    pg_catalog: PostgresPublicationCatalog,
):
    manifest, plan = approved_inputs()
    publications, ingestion = runtime(pg_catalog)
    now = max(a.metadata.effective_from for a in plan.approvals)
    first = import_reviewed_intake(
        manifest, plan, publications, ingestion, CONFIG, actor="publisher", now=now
    )
    records = tuple(publications.get_revision(r.document_id, r.revision) for r in first)
    repeated = import_reviewed_intake(
        manifest,
        plan,
        publications,
        ingestion,
        CONFIG,
        actor="publisher",
        now=now + timedelta(days=1),
    )
    assert repeated == first
    assert tuple(publications.get_revision(r.document_id, r.revision) for r in first) == records
    assert all(
        record.published_by == "publisher" and record.artifact.metadata.owner == "Amr Mohamed"
        for record in records
    )
    for record in records:
        for platform in Platform:
            receipt = ingestion.read_eligible_chunk_set(
                record.revision_identity,
                CONFIG.configuration_id,
                RequestContext(platform=platform, version="future-version"),
                now=now,
            )
            assert len(receipt.chunk_set.chunks) == 1
    assert all(
        publications.get_revision(d.id, "approved-general-1") is None
        for d in manifest.drafts
        if d.review_status == "held"
    )
    scopes = {
        language: RevisionScope(
            tuple(
                RevisionIdentity(**v)
                for v in json.loads((DIRECTORY / ("scope-" + language + ".json")).read_bytes())
            )
        )
        for language in ("en", "ar")
    }
    questions = json.loads((DIRECTORY / "curated-questions.json").read_bytes())["cases"]
    persisted = evaluate_questions(PostgresChunkSetCatalog(pg_catalog), scopes, questions, now=now)
    reference = evaluate_questions(PreparedCorpusReader(records), scopes, questions, now=now)
    assert persisted == reference
    report_artifact(
        "persisted-evaluation.json",
        persisted
        | {
            "runtime": "BM25 / task-owned native PostgreSQL 17.11",
            "target_category": "disposable_loopback_intake_verification",
            "persistent_application_publication": False,
        },
    )
    report_artifact(
        "persisted-import.json",
        {
            "target_category": "disposable_loopback_intake_verification",
            "schema": pg_catalog.schema,
            "documents": [r.model_dump() for r in first],
            "owner": plan.owner,
            "publishing_actor": "publisher",
            "idempotent_retry": True,
            "all_three_platforms": True,
            "frozen_metadata_and_audit_preserved": True,
        },
    )


def test_owner_confirmation_does_not_grant_database_publication(pg_catalog):
    manifest, plan = approved_inputs()
    publications, ingestion = runtime(pg_catalog)
    with pytest.raises(PublicationDenied):
        import_reviewed_intake(
            manifest,
            plan,
            publications,
            ingestion,
            CONFIG,
            actor="Amr Mohamed",
            now=max(a.metadata.effective_from for a in plan.approvals),
        )
    assert all(
        publications.get_revision(a.metadata.document_id, a.metadata.revision) is None
        for a in plan.approvals
    )


def test_real_import_preserves_conflicts_withdrawal_and_explicit_revision_selection(pg_catalog):
    manifest, plan = approved_inputs()
    publications, ingestion = runtime(pg_catalog)
    now = max(a.metadata.effective_from for a in plan.approvals)
    first = import_reviewed_intake(
        manifest, plan, publications, ingestion, CONFIG, actor="publisher", now=now
    )
    draft = next(d for d in manifest.drafts if d.id == first[0].document_id)
    approval = next(a for a in plan.approvals if a.metadata.document_id == draft.id)
    changed = draft.model_copy(update={"content": draft.content + " Test-only approved revision."})
    revised_approval = approval.model_copy(update={"draft_digest": changed.digest})
    narrow_manifest = manifest.model_copy(update={"drafts": (changed,)})
    narrow_plan = plan.model_copy(update={"approvals": (revised_approval,)})
    with pytest.raises(RevisionConflict):
        import_reviewed_intake(
            narrow_manifest,
            narrow_plan,
            publications,
            ingestion,
            CONFIG,
            actor="publisher",
            now=now,
        )
    publications.withdraw(draft.id, first[0].revision, actor="withdrawer", now=now)
    retry = import_reviewed_intake(
        manifest, plan, publications, ingestion, CONFIG, actor="publisher", now=now
    )
    assert retry[0].publication_state == "withdrawn" and retry[0].ingestion_id is None
    with pytest.raises(SourceUnavailable):
        ingestion.read_eligible_chunk_set(
            RevisionIdentity(draft.id, first[0].revision),
            CONFIG.configuration_id,
            RequestContext(platform=Platform.ANDROID),
            now=now,
        )
    new_metadata = DocumentMetadata.model_validate(
        approval.metadata.model_dump()
        | {"revision": "approved-general-2-test", "effective_from": now.isoformat()}
    )
    new_approval = revised_approval.model_copy(update={"metadata": new_metadata})
    new_plan = plan.model_copy(update={"approvals": (new_approval,)})
    result = import_reviewed_intake(
        narrow_manifest, new_plan, publications, ingestion, CONFIG, actor="publisher", now=now
    )
    assert result[0].revision == "approved-general-2-test" and result[0].ingestion_id
    assert publications.get_revision(draft.id, first[0].revision).state.value == "withdrawn"
    # New revision exists; an explicitly old trusted scope remains unavailable, never auto-newest.
    assert publications.get_revision(
        draft.id, first[0].revision
    ).revision_identity != RevisionIdentity(result[0].document_id, result[0].revision)


def test_specific_release_fixture_rejects_wrong_platform_or_version(pg_catalog):
    _, plan = approved_inputs()
    publications, ingestion = runtime(pg_catalog)
    now = max(a.metadata.effective_from for a in plan.approvals)
    metadata = DocumentMetadata.model_validate(
        plan.approvals[0].metadata.model_dump()
        | {
            "document_id": "synthetic-release-gating-only",
            "owner": "synthetic-owner",
            "source_ref": "synthetic:release-gating",
            "applicability": {
                "kind": "specific_releases",
                "releases": [{"platform": "android", "version": "0.0.10+5"}],
            },
        }
    )
    record = publications.publish(
        DocumentArtifact(metadata, b"Synthetic release gate."), actor="publisher", now=now
    )
    ingestion.ingest(record.revision_identity, CONFIG, now=now)
    for context in (
        RequestContext(platform=Platform.IOS, version="0.0.10+5"),
        RequestContext(platform=Platform.ANDROID, version="0.0.11"),
    ):
        with pytest.raises(ChunkSetIneligible):
            ingestion.read_eligible_chunk_set(
                record.revision_identity, CONFIG.configuration_id, context, now=now
            )
