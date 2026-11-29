"""Composition wrapper around the actual local embedding boundary, never around source data."""

from fourgoats_assistant.modules.retrieval.contracts import EmbeddingBatch, EmbeddingWork, Role
from fourgoats_assistant.modules.retrieval.ports import LocalEmbedder
from fourgoats_assistant.observability.contracts import Telemetry


class ObservedEmbedder:
    def __init__(self, embedder: LocalEmbedder, telemetry: Telemetry) -> None:
        self.embedder, self.telemetry = embedder, telemetry
        self.profile, self.limits = embedder.profile, embedder.limits

    def embed(self, role: Role, texts: tuple[str, ...], work: EmbeddingWork) -> EmbeddingBatch:
        name = "embed-query" if role == "query" else "embed-passages"
        with self.telemetry.observe(
            name,
            "embedding",
            text_count=len(texts),
            embedding_profile_id=self.profile.profile_id,
            embedding_revision=self.profile.revision,
        ) as operation:
            operation.model(self.profile.model_id)
            before = work.tokens
            result = self.embedder.embed(role, texts, work)
            operation.annotate(formatted_tokens=work.tokens - before)
            return result
