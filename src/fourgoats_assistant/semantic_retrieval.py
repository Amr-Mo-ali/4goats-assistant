"""Exact local cosine reference scan with the same authority path as BM25."""

from time import perf_counter
from typing import Protocol

from fourgoats_assistant.lexical_retrieval import (
    GuardedChunkReader,
    RetrievalRequest,
    RetrievalResult,
    RevisionScope,
    _retrieve_guarded,
)
from fourgoats_assistant.local_embeddings import (
    EmbeddingBatch,
    EmbeddingLimits,
    EmbeddingProfile,
    EmbeddingProfileMismatch,
    EmbeddingWork,
    InvalidEmbedding,
    Role,
    cosine_scores,
    input_ids,
)
from fourgoats_assistant.telemetry import NO_TELEMETRY, Telemetry

RANKER_VERSION = "exact-cosine/1"


class LocalEmbedder(Protocol):
    profile: EmbeddingProfile
    limits: EmbeddingLimits

    def embed(self, role: Role, texts: tuple[str, ...], work: EmbeddingWork) -> EmbeddingBatch: ...


class DenseRetrieval:
    backend_name = "e5"

    def __init__(
        self,
        reader: GuardedChunkReader,
        scope: RevisionScope,
        embedder: LocalEmbedder,
        *,
        telemetry: Telemetry = NO_TELEMETRY,
    ) -> None:
        self._reader, self.scope, self.embedder = reader, scope, embedder
        self.ranking_seconds = 0.0
        self.ranking_rounds = 0
        self.telemetry = telemetry

    def retrieve(self, request: RetrievalRequest) -> RetrievalResult:
        work = EmbeddingWork(self.embedder.limits)

        def checked(role: Role, texts: tuple[str, ...]) -> EmbeddingBatch:
            result = self.embedder.embed(role, texts, work)
            if result.profile != self.embedder.profile:
                raise EmbeddingProfileMismatch()
            if result.role != role or result.input_ids != input_ids(role, texts):
                raise InvalidEmbedding()
            return result

        def score(query: str, passages: tuple[str, ...]) -> tuple[float, ...]:
            # Requests own all vectors; no cross-request embedding/authority cache.
            query_vector = checked("query", (query,))
            passage_vectors = checked("passage", passages)
            started = perf_counter()
            scores = cosine_scores(query_vector, passage_vectors)
            self.ranking_seconds += perf_counter() - started
            self.ranking_rounds += 1
            return scores

        return _retrieve_guarded(
            self._reader,
            self.scope,
            request,
            score,
            analyzer_version=self.embedder.profile.preprocessing_version,
            ranker_version=RANKER_VERSION,
            embedding_profile_id=self.embedder.profile.profile_id,
            positive_only=False,
            telemetry=self.telemetry,
        )
