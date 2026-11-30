"""Editorial provenance is separate from the published DocumentMetadata contract."""

import hashlib
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from fourgoats_assistant.modules.knowledge.contracts import DocumentMetadata


class IntakeBlocked(Exception):
    def __init__(self, category: str = "editorial_approval_required") -> None:
        self.category = category
        super().__init__("source intake blocked: " + category)


class EditorialValue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)


class SourceSpan(EditorialValue):
    file: Literal["Flutter.md", "4GOATS_knowledge_base.md", "4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md"]
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    first_line: Annotated[int, Field(strict=True, ge=1)]
    last_line: Annotated[int, Field(strict=True, ge=1)]

    @model_validator(mode="after")
    def ordered_range(self) -> "SourceSpan":
        if self.last_line < self.first_line:
            raise ValueError("source range must be ordered")
        return self


class ReviewedDraft(EditorialValue):
    id: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,80}$")]
    title: Annotated[str, Field(min_length=1, max_length=200)]
    content: Annotated[str, Field(min_length=1, max_length=8000, repr=False)]
    sources: Annotated[tuple[SourceSpan, ...], Field(min_length=1, max_length=8)]
    transformations: Annotated[tuple[str, ...], Field(min_length=1)]
    reviewer: str | None = None
    review_status: Literal["pending", "held", "reviewed"] = "pending"
    blockers: tuple[str, ...] = ()

    @property
    def digest(self) -> str:
        # Includes editorial decisions as well as exact derivative text and source bindings.
        return hashlib.sha256(self.model_dump_json().encode("utf-8")).hexdigest()


class IntakeApproval(EditorialValue):
    draft_digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    reviewer: Annotated[str, Field(min_length=1)]
    metadata: DocumentMetadata


class ReviewUnit(EditorialValue):
    id: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,80}$")]
    source_file: Literal[
        "Backend.md",
        "Flutter.md",
        "4GOATS_knowledge_base.md",
        "4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md",
    ]
    source_lines: Annotated[str, Field(pattern=r"^[0-9]+-[0-9]+(?:;[0-9]+-[0-9]+)*$")]
    proposed_use: Literal[
        "exclude_internal",
        "draft_customer_candidate",
        "draft_release_scoped_candidate",
        "design_reference_only",
        "hold_conflict",
        "hold_policy",
        "draft_review_required",
        "hold_placeholder",
        "prompt_and_eval_reference_only",
        "hold_planned",
        "draft_support_candidate",
        "editorial_reference_only",
    ]
    release_evidence: Annotated[str, Field(min_length=1, max_length=100)]
    blocker: Annotated[str, Field(min_length=1, max_length=1000)]
    publication_approved: Literal[False]


class IntakeManifest(EditorialValue):
    schema_version: Literal[1]
    raw_sources: dict[str, Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]]
    units: Annotated[tuple[ReviewUnit, ...], Field(min_length=1)]
    drafts: Annotated[tuple[ReviewedDraft, ...], Field(min_length=1)]


class IntakePublicationPlan(EditorialValue):
    """Trusted owner decisions; never a grant of publisher authorization."""

    schema_version: Literal[1]
    owner: Annotated[str, Field(min_length=1, max_length=200)]
    decision_ref: Annotated[str, Field(min_length=1, max_length=200)]
    approvals: tuple[IntakeApproval, ...]


class IntakeImportResult(EditorialValue):
    document_id: str
    revision: str
    publication_state: Literal["published", "withdrawn"]
    ingestion_id: str | None = None
