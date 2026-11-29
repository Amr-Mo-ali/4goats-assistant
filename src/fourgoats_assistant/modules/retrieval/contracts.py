"""Algorithm-neutral retrieval values and guarded-reader contract; no ranker imports."""

import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from fourgoats_assistant.modules.knowledge.contracts import (
    DocumentChunk,
    InvalidPublicationTime,
    PublicationRecord,
    RequestContext,
    RevisionIdentity,
    normalize_publication_time,
)
from fourgoats_assistant.modules.knowledge.ports import GuardedChunkReader as GuardedChunkReader
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    E5_MODEL_IDENTITY as E5_MODEL_IDENTITY,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import E5_PROFILE as E5_PROFILE
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    MODEL_REVISION as MODEL_REVISION,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    EmbeddingBatch as EmbeddingBatch,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    EmbeddingBudgetExceeded as EmbeddingBudgetExceeded,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    EmbeddingError as EmbeddingError,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    EmbeddingInferenceError as EmbeddingInferenceError,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    EmbeddingLimits as EmbeddingLimits,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    EmbeddingModelIdentity as EmbeddingModelIdentity,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    EmbeddingModelUnavailable as EmbeddingModelUnavailable,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    EmbeddingProfile as EmbeddingProfile,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    EmbeddingProfileMismatch as EmbeddingProfileMismatch,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    EmbeddingRuntimeUnavailable as EmbeddingRuntimeUnavailable,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    EmbeddingTokenLimitExceeded as EmbeddingTokenLimitExceeded,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import EmbeddingWork as EmbeddingWork
from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    InvalidEmbedding as InvalidEmbedding,
)
from fourgoats_assistant.modules.retrieval._domain.embeddings import Role as Role
from fourgoats_assistant.modules.retrieval._domain.embeddings import cosine_scores as cosine_scores
from fourgoats_assistant.modules.retrieval._domain.embeddings import input_ids as input_ids
from fourgoats_assistant.modules.retrieval.provenance import ANALYZER_VERSION as ANALYZER_VERSION
from fourgoats_assistant.modules.retrieval.provenance import RANKER_VERSION as RANKER_VERSION


class InvalidRetrievalInput(Exception):
    def __init__(self) -> None:
        super().__init__("invalid lexical retrieval input or limits")


@dataclass(frozen=True, slots=True)
class RetrievalLimits:
    max_query_characters: int = 512
    max_top_k: int = 20
    max_revisions: int = 32
    max_source_bytes: int = 2 * 1024 * 1024
    max_chunks: int = 2000
    max_text_bytes: int = 4 * 1024 * 1024
    max_record_bytes: int = 4 * 1024 * 1024
    max_window_characters: int = 4_000_000

    def __post_init__(self) -> None:
        for name in self.__dataclass_fields__:
            value = getattr(self, name)
            if type(value) is not int or value <= 0:
                raise InvalidRetrievalInput()


@dataclass(frozen=True, slots=True)
class RevisionScope:
    """Trusted composition-time allowlist; never derive it from query text."""

    revisions: tuple[RevisionIdentity, ...]
    limits: RetrievalLimits = field(default_factory=RetrievalLimits)

    def __post_init__(self) -> None:
        if (
            type(self.revisions) is not tuple
            or not isinstance(self.limits, RetrievalLimits)
            or not 1 <= len(self.revisions) <= self.limits.max_revisions
            or any(not isinstance(item, RevisionIdentity) for item in self.revisions)
            or len(set(self.revisions)) != len(self.revisions)
        ):
            raise InvalidRetrievalInput()
        object.__setattr__(
            self,
            "revisions",
            tuple(sorted(self.revisions, key=lambda i: (i.document_id, i.revision))),
        )


@dataclass(frozen=True, slots=True)
class RetrievalRequest:
    query: str = field(repr=False)
    context: RequestContext
    now: datetime
    configuration_id: str
    top_k: int = 5

    def __post_init__(self) -> None:
        if (
            type(self.query) is not str
            or not self.query.strip()
            or not isinstance(self.context, RequestContext)
            or type(self.configuration_id) is not str
            or re.fullmatch(r"[0-9a-f]{64}", self.configuration_id) is None
            or type(self.top_k) is not int
            or self.top_k <= 0
        ):
            raise InvalidRetrievalInput()
        try:
            instant = normalize_publication_time(self.now)
        except InvalidPublicationTime:
            pass
        else:
            object.__setattr__(self, "now", instant)
            return
        raise InvalidRetrievalInput()


class RetrievalStatus(StrEnum):
    MATCHES = "matches"
    NO_ELIGIBLE_CORPUS = "no_eligible_corpus"
    NO_LEXICAL_MATCHES = "no_lexical_matches"


@dataclass(frozen=True, slots=True)
class RetrievedPassage:
    rank: int
    score: float
    chunk: DocumentChunk = field(repr=False)
    publication: PublicationRecord = field(repr=False)
    ingestion_id: str
    ingested_at: datetime
    analyzer_version: str = ANALYZER_VERSION
    ranker_version: str = RANKER_VERSION
    embedding_profile_id: str | None = None


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    status: RetrievalStatus
    passages: tuple[RetrievedPassage, ...] = ()
    analyzer_version: str = ANALYZER_VERSION
    ranker_version: str = RANKER_VERSION
    embedding_profile_id: str | None = None
