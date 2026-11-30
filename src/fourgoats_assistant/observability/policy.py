"""SDK-free observation allowlists, redaction and identifier policy."""

import re
from typing import Literal

Kind = Literal["span", "retriever", "embedding", "generation"]


Scalar = str | int | float | bool


OPERATIONS = frozenset(
    {
        "answer-question",
        "retrieve-context",
        "prepare-context",
        "embed-query",
        "embed-passages",
        "generate-answer",
        "validate-evidence",
        "recheck-authority",
    }
)


METADATA = frozenset(
    {
        "component",
        "correlation_id",
        "environment",
        "release",
        "backend",
        "configuration_id",
        "embedding_profile_id",
        "embedding_revision",
        "scoped_revisions",
        "candidate_count",
        "selected_count",
        "ranking_round",
        "text_count",
        "formatted_tokens",
        "duration_ms",
        "final_outcome",
        "error_category",
        "phase",
        "configured_model",
        "returned_model",
        "provider",
        "provider_request_id",
        "system_fingerprint",
        "provider_latency_ms",
        "prompt_version",
        "prompt_name",
        "prompt_numeric_version",
        "prompt_hash",
        "prompt_source",
        "prompt_fallback",
        "schema_version",
        "cost_status",
    }
)


ERRORS = frozenset(
    {
        "InvalidAnswerInput",
        "PromptUnavailable",
        "ContextBudgetExceeded",
        "InvalidGeneration",
        "EvidenceChanged",
        "GenerationUnavailable",
        "MissingGenerationCredentials",
        "GenerationUnauthorized",
        "GenerationRateLimited",
        "GenerationTimeout",
        "GenerationContextRejected",
        "GenerationTruncated",
        "GenerationRefused",
        "GenerationProviderFailure",
        "InvalidRetrievalInput",
        "ChunkReadBudgetExceeded",
        "CatalogStorageError",
        "CatalogSchemaError",
        "InvalidStoredPublication",
        "InvalidStoredChunkSet",
        "UnsupportedStoredChunker",
        "EmbeddingRuntimeUnavailable",
        "EmbeddingModelUnavailable",
        "EmbeddingInferenceError",
        "EmbeddingTokenLimitExceeded",
        "EmbeddingBudgetExceeded",
        "InvalidEmbedding",
        "EmbeddingProfileMismatch",
        "LiveCallBudgetExceeded",
    }
)


def sanitize_text(text: str, secrets: tuple[str, ...] = ()) -> str:
    text = text[:8000]
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[redacted]")
    patterns = (
        r"(?:https?|postgres(?:ql)?|redis)://\S+",
        r"\b(?:sk-lf-|pk-lf-|gsk_)[A-Za-z0-9_-]+",
        r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",
        r"\b\+?\d[\d ()-]{7,}\d\b",
        r"(?i)(?:api[_ -]?key|secret|password|authorization)\s*[:=]\s*\S+",
    )
    for pattern in patterns:
        text = re.sub(pattern, "[redacted]", text)
    return text[:2000]


def clean_identifier(value: str, secrets: tuple[str, ...]) -> str:
    if (
        len(value) > 256
        or "://" in value
        or any(secret in value for secret in secrets if secret)
        or re.fullmatch(r"[A-Za-z0-9_.:/-]{1,256}", value) is None
    ):
        return "redacted"
    return value
