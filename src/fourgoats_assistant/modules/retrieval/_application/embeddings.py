"""Explicit local E5 runtime and validated embeddings; importing this module loads no ML code."""

import math
from time import perf_counter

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
from fourgoats_assistant.modules.retrieval.ports import EmbeddingRuntime as EmbeddingRuntime


class E5Embedder:
    """Apply prefixes once to original text, preflight tokens, validate ordered unit vectors."""

    def __init__(
        self,
        runtime: EmbeddingRuntime,
        *,
        profile: EmbeddingProfile = E5_PROFILE,
        limits: EmbeddingLimits = EmbeddingLimits(),  # noqa: B008 - frozen captured default
    ) -> None:
        runtime.model_identity.require_compatible(profile)
        self.runtime, self.profile, self.limits = runtime, profile, limits
        self.query_seconds = self.passage_seconds = 0.0
        self.query_count = self.passage_count = self.token_count = 0

    def embed(self, role: Role, texts: tuple[str, ...], work: EmbeddingWork) -> EmbeddingBatch:
        self.runtime.model_identity.require_compatible(self.profile)
        if (
            role not in ("query", "passage")
            or type(texts) is not tuple
            or any(type(text) is not str or not text.strip() for text in texts)
        ):
            raise InvalidEmbedding()
        prefix = self.profile.query_prefix if role == "query" else self.profile.passage_prefix
        work.reserve_inputs(len(texts), sum(len(text) + len(prefix) for text in texts))
        formatted = tuple(prefix + text for text in texts)
        counts: tuple[int, ...] | None = None
        try:
            counts = self.runtime.token_counts(formatted)
        except Exception:
            pass
        if counts is None:
            raise EmbeddingInferenceError()
        if (
            type(counts) is not tuple
            or len(counts) != len(texts)
            or any(type(count) is not int or count <= 0 for count in counts)
        ):
            raise InvalidEmbedding()
        if any(count > self.profile.max_tokens for count in counts):
            raise EmbeddingTokenLimitExceeded()
        work.reserve_tokens(sum(counts))
        raw: object = None
        started = perf_counter()
        try:
            raw = self.runtime.encode(formatted, batch_size=self.limits.batch_size)
        except Exception:
            pass
        elapsed = perf_counter() - started
        if raw is None:
            raise EmbeddingInferenceError()
        vectors: tuple[tuple[float, ...], ...] | None = None
        try:
            if not isinstance(raw, (tuple, list)) or len(raw) != len(texts):
                raise ValueError("invalid vector count")
            normalized = []
            for row in raw:
                if not isinstance(row, (tuple, list)) or len(row) != self.profile.dimension:
                    raise ValueError("invalid dimension")
                if any(
                    type(value) not in (int, float) or not math.isfinite(value) for value in row
                ):
                    raise ValueError("invalid numeric value")
                norm = math.hypot(*row)
                if not math.isfinite(norm) or norm == 0:
                    raise ValueError("invalid norm")
                normalized.append(tuple(float(value / norm) for value in row))
            vectors = tuple(normalized)
        except (ValueError, TypeError, OverflowError):
            pass
        if vectors is None:
            raise InvalidEmbedding()
        if role == "query":
            self.query_seconds += elapsed
            self.query_count += len(texts)
        else:
            self.passage_seconds += elapsed
            self.passage_count += len(texts)
        self.token_count += sum(counts)
        return EmbeddingBatch(self.profile, role, input_ids(role, texts), vectors)
