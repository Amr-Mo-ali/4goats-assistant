"""Retrieval operation and embedding ports; no orchestration definitions."""

from typing import Protocol

from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    EmbeddingBatch,
    EmbeddingLimits,
    EmbeddingModelIdentity,
    EmbeddingProfile,
    EmbeddingWork,
    Role,
)
from fourgoats_assistant.modules.retrieval.contracts import RetrievalRequest, RetrievalResult


class AnswerRetriever(Protocol):
    def retrieve(self, request: RetrievalRequest) -> RetrievalResult: ...


class LocalEmbedder(Protocol):
    profile: EmbeddingProfile
    limits: EmbeddingLimits

    def embed(self, role: Role, texts: tuple[str, ...], work: EmbeddingWork) -> EmbeddingBatch: ...


class EmbeddingRuntime(Protocol):
    @property
    def model_identity(self) -> EmbeddingModelIdentity: ...

    def token_counts(self, formatted: tuple[str, ...]) -> tuple[int, ...]: ...
    def encode(self, formatted: tuple[str, ...], *, batch_size: int) -> object: ...
