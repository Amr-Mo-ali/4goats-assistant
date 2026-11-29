"""Embedding identity, profiles, work bounds and validation; no model loading."""

import math
import re
from dataclasses import dataclass, field
from typing import Literal

from fourgoats_assistant.shared.identity import deterministic_identity

Role = Literal["query", "passage"]


MODEL_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"


class EmbeddingError(Exception):
    message = "local embedding operation failed"

    def __init__(self) -> None:
        super().__init__(self.message)


class EmbeddingRuntimeUnavailable(EmbeddingError):
    message = "optional semantic runtime is unavailable; install the locked semantic group"


class EmbeddingModelUnavailable(EmbeddingError):
    message = "pinned local embedding model could not be loaded"


class EmbeddingInferenceError(EmbeddingError):
    message = "local embedding inference or tokenization failed"


class EmbeddingTokenLimitExceeded(EmbeddingError):
    message = "formatted input exceeds the embedding profile token limit; text was not truncated"


class EmbeddingBudgetExceeded(EmbeddingError):
    message = "local embedding work budget exceeded"


class InvalidEmbedding(EmbeddingError):
    message = "embedding count, ordering, dimensions, or numeric values are invalid"


class EmbeddingProfileMismatch(EmbeddingError):
    message = "embedding profiles are incompatible"


@dataclass(frozen=True, slots=True)
class EmbeddingProfile:
    model_id: str = "intfloat/multilingual-e5-small"
    revision: str = MODEL_REVISION
    dimension: int = 384
    max_tokens: int = 512
    query_prefix: str = "query: "
    passage_prefix: str = "passage: "
    normalization: str = "l2-unit"
    similarity: str = "cosine"
    preprocessing_version: str = "e5-original-prefix/1"
    adapter_version: str = "sentence-transformers-e5/1"
    profile_id: str = field(init=False)

    def __post_init__(self) -> None:
        if (
            type(self.revision) is not str
            or re.fullmatch(r"[0-9a-f]{40}", self.revision) is None
            or type(self.dimension) is not int
            or self.dimension <= 0
            or type(self.max_tokens) is not int
            or not 1 <= self.max_tokens <= 512
            or any(
                type(value) is not str or not value
                for value in (
                    self.model_id,
                    self.query_prefix,
                    self.passage_prefix,
                    self.normalization,
                    self.similarity,
                    self.preprocessing_version,
                    self.adapter_version,
                )
            )
            or self.normalization != "l2-unit"
            or self.similarity != "cosine"
        ):
            raise EmbeddingProfileMismatch()
        object.__setattr__(
            self,
            "profile_id",
            deterministic_identity(
                [
                    "fourgoats.embedding-profile",
                    self.model_id,
                    self.revision,
                    self.dimension,
                    self.max_tokens,
                    self.query_prefix,
                    self.passage_prefix,
                    self.normalization,
                    self.similarity,
                    self.preprocessing_version,
                    self.adapter_version,
                ]
            ),
        )


E5_PROFILE = EmbeddingProfile()


@dataclass(frozen=True, slots=True)
class EmbeddingModelIdentity:
    """Runtime-owned model properties; token capacity is not a preprocessing limit."""

    model_id: str
    revision: str
    dimension: int
    max_tokens: int

    def require_compatible(self, profile: EmbeddingProfile) -> None:
        if (profile.model_id, profile.revision, profile.dimension) != (
            self.model_id,
            self.revision,
            self.dimension,
        ) or profile.max_tokens > self.max_tokens:
            raise EmbeddingProfileMismatch()


E5_MODEL_IDENTITY = EmbeddingModelIdentity(
    E5_PROFILE.model_id, E5_PROFILE.revision, E5_PROFILE.dimension, E5_PROFILE.max_tokens
)


@dataclass(frozen=True, slots=True)
class EmbeddingLimits:
    batch_size: int = 8
    cpu_threads: int = 2
    max_texts: int = 512
    max_input_characters: int = 1_000_000
    max_total_tokens: int = 262_144

    def __post_init__(self) -> None:
        if any(
            type(getattr(self, name)) is not int or getattr(self, name) <= 0
            for name in self.__dataclass_fields__
        ):
            raise EmbeddingBudgetExceeded()


@dataclass(slots=True)
class EmbeddingWork:
    limits: EmbeddingLimits
    texts: int = 0
    characters: int = 0
    tokens: int = 0

    def reserve_inputs(self, count: int, characters: int) -> None:
        if (
            self.texts + count > self.limits.max_texts
            or self.characters + characters > self.limits.max_input_characters
        ):
            raise EmbeddingBudgetExceeded()
        self.texts += count
        self.characters += characters

    def reserve_tokens(self, count: int) -> None:
        if self.tokens + count > self.limits.max_total_tokens:
            raise EmbeddingBudgetExceeded()
        self.tokens += count


def input_ids(role: Role, texts: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(
        deterministic_identity(["fourgoats.embedding-input", role, text]) for text in texts
    )


@dataclass(frozen=True, slots=True)
class EmbeddingBatch:
    profile: EmbeddingProfile
    role: Role
    input_ids: tuple[str, ...]
    vectors: tuple[tuple[float, ...], ...] = field(repr=False)

    def __post_init__(self) -> None:
        if (
            self.role not in ("query", "passage")
            or type(self.input_ids) is not tuple
            or type(self.vectors) is not tuple
            or len(self.input_ids) != len(self.vectors)
        ):
            raise InvalidEmbedding()
        for identifier, vector in zip(self.input_ids, self.vectors, strict=True):
            if (
                type(identifier) is not str
                or re.fullmatch(r"[0-9a-f]{64}", identifier) is None
                or type(vector) is not tuple
                or len(vector) != self.profile.dimension
                or any(type(value) is not float or not math.isfinite(value) for value in vector)
                or not math.isclose(math.hypot(*vector), 1.0, rel_tol=1e-5, abs_tol=1e-5)
            ):
                raise InvalidEmbedding()


def cosine_scores(query: EmbeddingBatch, passages: EmbeddingBatch) -> tuple[float, ...]:
    if query.profile != passages.profile:
        raise EmbeddingProfileMismatch()
    if query.role != "query" or passages.role != "passage" or len(query.vectors) != 1:
        raise InvalidEmbedding()
    return tuple(
        max(-1.0, min(1.0, math.fsum(a * b for a, b in zip(query.vectors[0], vector, strict=True))))
        for vector in passages.vectors
    )
