"""Knowledge-owned immutable values and policy; no orchestration or storage."""

from dataclasses import dataclass, field
from datetime import datetime

from fourgoats_assistant.modules.knowledge._domain.chunking import (
    ChunkingConfig,
    DocumentChunk,
    chunk_document,
)
from fourgoats_assistant.modules.knowledge._domain.documents.eligibility import EligibilityReason
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
    LifecycleStatus,
    Visibility,
)
from fourgoats_assistant.modules.knowledge._domain.publication import (
    PublicationRecord,
    PublicationState,
    normalize_publication_time,
)
from fourgoats_assistant.shared.identity import deterministic_identity


class IngestionError(Exception):
    message = "chunk ingestion failed"

    def __init__(self) -> None:
        super().__init__(self.message)


class SourceNotFound(IngestionError):
    message = "source publication does not exist"


class SourceUnavailable(IngestionError):
    message = "source publication is withdrawn"


class SourceNotAdmissible(IngestionError):
    message = "ingestion requires public and approved source metadata"


class SourceChanged(IngestionError):
    message = "source publication changed during ingestion"


class ChunkSetNotFound(IngestionError):
    message = "chunk set does not exist for the requested configuration"


class ChunkSetConflict(IngestionError):
    message = "ingestion identity is already bound to a different result"


class ChunkSetIneligible(IngestionError):
    message = "source publication is ineligible for this request"

    def __init__(self, reason: EligibilityReason) -> None:
        super().__init__()
        self.reason = reason


def require_published(source: PublicationRecord | None) -> PublicationRecord:
    if source is None:
        raise SourceNotFound()
    if source.state is not PublicationState.PUBLISHED:
        raise SourceUnavailable()
    return source


def require_admissible(source: PublicationRecord | None) -> PublicationRecord:
    source = require_published(source)
    if (
        source.artifact.metadata.visibility is not Visibility.PUBLIC
        or source.artifact.metadata.status is not LifecycleStatus.APPROVED
    ):
        raise SourceNotAdmissible()
    return source


@dataclass(frozen=True, slots=True)
class ChunkSet:
    """Complete deterministic proposal, computed before the final storage transaction.

    Identity binds revision, publication and configuration. Full source and ordered
    output are compared separately, so conflicting results cannot replace that identity.
    """

    source: PublicationRecord = field(repr=False)
    config: ChunkingConfig
    chunks: tuple[DocumentChunk, ...] = field(init=False, repr=False)
    ingestion_id: str = field(init=False)

    def __post_init__(self) -> None:
        require_admissible(self.source)
        chunks = chunk_document(self.source.artifact, self.config)
        object.__setattr__(self, "chunks", chunks)
        identity = self.source.revision_identity
        object.__setattr__(
            self,
            "ingestion_id",
            deterministic_identity(
                [
                    "fourgoats.ingestion",
                    "1",
                    identity.document_id,
                    identity.revision,
                    self.source.publication_id,
                    self.config.configuration_id,
                ]
            ),
        )

    @property
    def expected_chunk_count(self) -> int:
        return len(self.chunks)

    @property
    def chunk_ids(self) -> tuple[str, ...]:
        return tuple(chunk.chunk_id for chunk in self.chunks)


@dataclass(frozen=True, slots=True)
class IngestionReceipt:
    """Persisted set and original ingestion audit time; never a lasting availability grant."""

    chunk_set: ChunkSet = field(repr=False)
    ingested_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "ingested_at", normalize_publication_time(self.ingested_at))
