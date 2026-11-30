"""Prepare approved derivatives; publishing authority remains in PublicationService."""

from fourgoats_assistant.modules.knowledge.contracts import (
    DocumentArtifact,
    LifecycleStatus,
    Visibility,
)
from fourgoats_assistant.modules.knowledge.intake_contracts import (
    IntakeApproval,
    IntakeBlocked,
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
