"""Bounded corpus scan with authority before ranking and selected-binding rechecks."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from fourgoats_assistant.chunk_ingestion import (
    ChunkSetIneligible,
    ChunkSetNotFound,
    IngestionReceipt,
    SourceNotFound,
    SourceUnavailable,
)
from fourgoats_assistant.chunk_read_budget import ChunkReadBudget
from fourgoats_assistant.document_chunking import DocumentChunk
from fourgoats_assistant.document_eligibility import RequestContext
from fourgoats_assistant.publication import (
    InvalidPublicationTime,
    PublicationRecord,
    RevisionIdentity,
    _audit_time,
)
from fourgoats_assistant.search_analysis import (
    ANALYZER_VERSION,
    RANKER_VERSION,
    analyze,
    bm25_scores,
)
from fourgoats_assistant.telemetry import NO_TELEMETRY, Telemetry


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
            instant = _audit_time(self.now)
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


class GuardedChunkReader(Protocol):
    def read_eligible_chunk_set(
        self,
        identity: RevisionIdentity,
        configuration_id: str,
        context: RequestContext,
        *,
        now: datetime,
        budget: ChunkReadBudget | None = None,
    ) -> IngestionReceipt: ...


_UNAVAILABLE = (SourceNotFound, SourceUnavailable, ChunkSetIneligible, ChunkSetNotFound)


def _retrieve_guarded(
    reader: GuardedChunkReader,
    scope: RevisionScope,
    request: RetrievalRequest,
    score: Callable[[str, tuple[str, ...]], tuple[float, ...]],
    *,
    analyzer_version: str = ANALYZER_VERSION,
    ranker_version: str = RANKER_VERSION,
    embedding_profile_id: str | None = None,
    positive_only: bool = True,
    telemetry: Telemetry = NO_TELEMETRY,
) -> RetrievalResult:
    """Shared bounded authority/reselection path for the two explicit reference rankers."""
    limits = scope.limits
    if len(request.query) > limits.max_query_characters or request.top_k > limits.max_top_k:
        raise InvalidRetrievalInput()
    budget = ChunkReadBudget(
        limits.max_source_bytes,
        limits.max_chunks,
        limits.max_text_bytes,
        limits.max_record_bytes,
        limits.max_window_characters,
    )
    corpus: dict[RevisionIdentity, IngestionReceipt] = {}

    def guarded(identity: RevisionIdentity) -> IngestionReceipt:
        return reader.read_eligible_chunk_set(
            identity, request.configuration_id, request.context, now=request.now, budget=budget
        )

    for identity in scope.revisions:
        try:
            corpus[identity] = guarded(identity)
        except _UNAVAILABLE:
            continue
    # Each failed recheck permanently removes a revision; at most scope_size+1 rounds.
    for round_number in range(len(scope.revisions) + 1):
        if not corpus:
            telemetry.annotate_current(
                candidate_count=0,
                ranking_round=round_number + 1,
                scoped_revisions=len(scope.revisions),
            )
            return RetrievalResult(
                RetrievalStatus.NO_ELIGIBLE_CORPUS,
                (),
                analyzer_version,
                ranker_version,
                embedding_profile_id,
            )
        candidates = [
            (receipt, chunk) for receipt in corpus.values() for chunk in receipt.chunk_set.chunks
        ]
        telemetry.annotate_current(
            candidate_count=len(candidates),
            ranking_round=round_number + 1,
            scoped_revisions=len(scope.revisions),
        )
        scores = score(request.query, tuple(chunk.text for _, chunk in candidates))
        ranked = sorted(
            (
                (score, receipt, chunk)
                for score, (receipt, chunk) in zip(scores, candidates, strict=True)
                if not positive_only or score > 0
            ),
            key=lambda item: (
                -item[0],
                item[2].document_id,
                item[2].revision,
                item[2].start_byte,
                item[2].end_byte,
                item[2].chunk_id,
            ),
        )[: request.top_k]
        if not ranked:
            return RetrievalResult(
                RetrievalStatus.NO_LEXICAL_MATCHES,
                (),
                analyzer_version,
                ranker_version,
                embedding_profile_id,
            )
        invalid: set[RevisionIdentity] = set()
        selected = {receipt.chunk_set.source.revision_identity: receipt for _, receipt, _ in ranked}
        for identity, expected in selected.items():
            try:
                current = guarded(identity)
            except _UNAVAILABLE:
                invalid.add(identity)
                continue
            if current != expected:
                invalid.add(identity)
        if invalid:
            for identity in invalid:
                del corpus[identity]
            continue
        return RetrievalResult(
            RetrievalStatus.MATCHES,
            tuple(
                RetrievedPassage(
                    rank,
                    score,
                    chunk,
                    receipt.chunk_set.source,
                    receipt.chunk_set.ingestion_id,
                    receipt.ingested_at,
                    analyzer_version,
                    ranker_version,
                    embedding_profile_id,
                )
                for rank, (score, receipt, chunk) in enumerate(ranked, 1)
            ),
            analyzer_version,
            ranker_version,
            embedding_profile_id,
        )
    raise AssertionError("bounded retrieval did not converge")


class LexicalRetrieval:
    backend_name = "bm25"

    def __init__(
        self,
        reader: GuardedChunkReader,
        scope: RevisionScope,
        *,
        telemetry: Telemetry = NO_TELEMETRY,
    ) -> None:
        self._reader, self.scope = reader, scope
        self.telemetry = telemetry

    def retrieve(self, request: RetrievalRequest) -> RetrievalResult:
        if (
            len(request.query) > self.scope.limits.max_query_characters
            or request.top_k > self.scope.limits.max_top_k
        ):
            raise InvalidRetrievalInput()
        if not analyze(request.query):
            raise InvalidRetrievalInput()

        def score(query: str, passages: tuple[str, ...]) -> tuple[float, ...]:
            return bm25_scores(analyze(query), tuple(analyze(text) for text in passages))

        return _retrieve_guarded(self._reader, self.scope, request, score, telemetry=self.telemetry)
