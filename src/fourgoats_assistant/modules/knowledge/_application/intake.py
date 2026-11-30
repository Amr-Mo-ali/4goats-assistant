"""Prepare approved derivatives; publishing authority remains in PublicationService."""

from datetime import datetime

from fourgoats_assistant.modules.knowledge._application.ingestion import ChunkIngestionService
from fourgoats_assistant.modules.knowledge._application.publication import PublicationService
from fourgoats_assistant.modules.knowledge.contracts import (
    ChunkingConfig,
    DocumentArtifact,
    LifecycleStatus,
    PublicationState,
    Visibility,
)
from fourgoats_assistant.modules.knowledge.intake_contracts import (
    IntakeApproval,
    IntakeBlocked,
    IntakeImportResult,
    IntakeManifest,
    IntakePublicationPlan,
    ReviewedDraft,
)


def prepare_reviewed_artifact(
    draft: ReviewedDraft, approval: IntakeApproval | None
) -> DocumentArtifact:
    if (
        approval is None
        or draft.review_status != "reviewed"
        or draft.blockers
        or not draft.reviewer
        or draft.reviewer != approval.reviewer
        or approval.draft_digest != draft.digest
    ):
        raise IntakeBlocked()
    metadata = approval.metadata
    if (
        metadata.status is not LifecycleStatus.APPROVED
        or metadata.visibility is not Visibility.PUBLIC
        or metadata.title != draft.title
    ):
        raise IntakeBlocked("publication_metadata_required")
    # Applicability and fixed effective intervals are required by the existing constructor.
    return DocumentArtifact(metadata, draft.content.encode("utf-8"))


def prepare_intake_plan(
    manifest: IntakeManifest, plan: IntakePublicationPlan
) -> tuple[DocumentArtifact, ...]:
    drafts = {draft.id: draft for draft in manifest.drafts}
    if len(drafts) != len(manifest.drafts):
        raise IntakeBlocked("duplicate_draft_id")
    approved: set[str] = set()
    artifacts = []
    for approval in plan.approvals:
        identity = approval.metadata.document_id
        draft = drafts.get(identity)
        if (
            draft is None
            or identity in approved
            or approval.reviewer != plan.owner
            or approval.metadata.owner != plan.owner
        ):
            raise IntakeBlocked("invalid_owner_decision_binding")
        # One existing validation path enforces blockers, reviewer, full draft digest and metadata.
        artifacts.append(prepare_reviewed_artifact(draft, approval))
        approved.add(identity)
    reviewed = {draft.id for draft in manifest.drafts if draft.review_status == "reviewed"}
    if reviewed != approved:
        raise IntakeBlocked("incomplete_owner_decisions")
    return tuple(artifacts)


def import_reviewed_intake(
    manifest: IntakeManifest,
    plan: IntakePublicationPlan,
    publications: PublicationService,
    ingestion: ChunkIngestionService,
    config: ChunkingConfig,
    *,
    actor: str,
    now: datetime,
) -> tuple[IntakeImportResult, ...]:
    # Validate the complete plan before any writes. Services retain all storage authority.
    artifacts = prepare_intake_plan(manifest, plan)
    results = []
    for artifact in artifacts:
        record = publications.publish(artifact, actor=actor, now=now)
        metadata = record.artifact.metadata
        ingestion_id = None
        if record.state is PublicationState.PUBLISHED:
            receipt = ingestion.ingest(record.revision_identity, config, now=now)
            ingestion_id = receipt.chunk_set.ingestion_id
        # A retry returning withdrawn is never restored or ingested.
        results.append(
            IntakeImportResult(
                document_id=metadata.document_id,
                revision=metadata.revision,
                publication_state=record.state.value,
                ingestion_id=ingestion_id,
            )
        )
    return tuple(results)
