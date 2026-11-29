"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.modules.retrieval._adapters.sentence_transformers import (
    SentenceTransformerRuntime as SentenceTransformerRuntime,
)
from fourgoats_assistant.modules.retrieval._application.embeddings import E5Embedder as E5Embedder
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
