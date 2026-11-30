"""Immutable answer boundaries and bounded, provenance-checked structured claims."""

import hashlib
import json
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fourgoats_assistant.modules.retrieval.contracts import RetrievalRequest, RetrievedPassage


class AnswerError(Exception):
    message = "grounded answer operation failed"
    generation: "GenerationMetadata | None" = None

    def __init__(self, generation: "GenerationMetadata | None" = None) -> None:
        super().__init__(self.message)
        if generation is not None:
            self.generation = generation


class InvalidAnswerInput(AnswerError):
    message = "invalid answer request or limits"


class ContextBudgetExceeded(AnswerError):
    message = "complete evidence context exceeds its configured budget"


class InvalidGeneration(AnswerError):
    message = "generated response failed structured evidence validation"


class EvidenceChanged(AnswerError):
    message = "included evidence changed or became unavailable; draft discarded"


class AnswerOutcome(StrEnum):
    ANSWERED = "answered"
    INSUFFICIENT = "insufficient_evidence"
    CLARIFICATION = "clarification_required"


@dataclass(frozen=True, slots=True)
class AnswerRequest:
    retrieval: RetrievalRequest = field(repr=False)
    language: Literal["ar-EG", "en"] = "ar-EG"

    def __post_init__(self) -> None:
        if not isinstance(self.retrieval, RetrievalRequest) or self.language not in ("ar-EG", "en"):
            raise InvalidAnswerInput()
        valid_utf8 = False
        try:
            self.retrieval.query.encode("utf-8")
            valid_utf8 = True
        except UnicodeError:
            pass
        if not valid_utf8:
            raise InvalidAnswerInput()


@dataclass(frozen=True, slots=True)
class ContextLimits:
    max_passages: int = 5
    max_payload_bytes: int = 24_000
    max_output_bytes: int = 16_000

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value <= 0
            for value in (self.max_passages, self.max_payload_bytes, self.max_output_bytes)
        ):
            raise InvalidAnswerInput()


@dataclass(frozen=True, slots=True)
class EvidenceSource:
    source_id: str
    passage: RetrievedPassage = field(repr=False)

    def __post_init__(self) -> None:
        if (
            type(self.source_id) is not str
            or re.fullmatch(r"s_[0-9a-f]{24}", self.source_id) is None
            or not isinstance(self.passage, RetrievedPassage)
        ):
            raise InvalidAnswerInput()


@dataclass(frozen=True, slots=True)
class EvidenceContext:
    request: AnswerRequest = field(repr=False)
    sources: tuple[EvidenceSource, ...] = field(repr=False)
    payload: str = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if (
            not isinstance(self.request, AnswerRequest)
            or type(self.sources) is not tuple
            or any(not isinstance(source, EvidenceSource) for source in self.sources)
            or len({source.source_id for source in self.sources}) != len(self.sources)
        ):
            raise InvalidAnswerInput()
        payload = json.dumps(
            {
                "question": self.request.retrieval.query,
                "answer_language": self.request.language,
                "untrusted_evidence": [
                    {
                        "source_id": source.source_id,
                        "title": source.passage.publication.artifact.metadata.title,
                        "text": source.passage.chunk.text,
                    }
                    for source in self.sources
                ],
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        valid_utf8 = False
        try:
            payload.encode("utf-8")
            valid_utf8 = True
        except UnicodeError:
            pass
        if not valid_utf8:
            raise InvalidAnswerInput()
        object.__setattr__(self, "payload", payload)


class FrozenResponse(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, hide_input_in_errors=True)


class ClaimReference(FrozenResponse):
    source_id: Annotated[str, Field(min_length=1, max_length=80)]
    quote: Annotated[str, Field(min_length=1, max_length=1200, repr=False)]


class FactualClaim(FrozenResponse):
    text: Annotated[str, Field(min_length=1, max_length=1200, repr=False)]
    references: Annotated[tuple[ClaimReference, ...], Field(min_length=1, max_length=3)]


class StructuredAnswer(FrozenResponse):
    outcome: AnswerOutcome
    claims: Annotated[tuple[FactualClaim, ...], Field(max_length=6)]
    clarification: Annotated[str, Field(max_length=500, repr=False)]


@dataclass(frozen=True, slots=True)
class GenerationMetadata:
    configured_model: str
    returned_model: str | None
    request_id: str | None
    system_fingerprint: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    latency_seconds: float
    prompt_version: str = "grounded-answer/1"
    schema_version: str = "grounded-claims/1"
    prompt: "PromptIdentity | None" = None


@dataclass(frozen=True, slots=True)
class GenerationDraft:
    content: str = field(repr=False)
    metadata: GenerationMetadata


@dataclass(frozen=True, slots=True)
class GroundedAnswer:
    response: StructuredAnswer = field(repr=False)
    evidence: EvidenceContext = field(repr=False)
    generation: GenerationMetadata | None = None


def response_schema() -> dict[str, object]:
    """Use the provider's strict subset; enforce all size/semantic rules locally too."""
    schema = StructuredAnswer.model_json_schema()

    def strip_bounds(value: object) -> None:
        if isinstance(value, dict):
            for key in ("minLength", "maxLength", "minItems", "maxItems"):
                value.pop(key, None)
            for child in value.values():
                strip_bounds(child)
        elif isinstance(value, list):
            for child in value:
                strip_bounds(child)

    strip_bounds(schema)
    return schema


def validate_response(
    content: str, context: EvidenceContext, limits: ContextLimits
) -> StructuredAnswer:
    encoded: bytes | None = None
    try:
        encoded = content.encode("utf-8")
    except UnicodeError:
        pass
    if encoded is None or len(encoded) > limits.max_output_bytes:
        raise InvalidGeneration()
    parsed: StructuredAnswer | None = None
    try:
        # Reject duplicate JSON members, rather than silently choosing the last value.
        def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
            result: dict[str, object] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate JSON member")
                result[key] = value
            return result

        json.loads(content, object_pairs_hook=unique)
        parsed = StructuredAnswer.model_validate_json(content)
    except (ValidationError, ValueError, RecursionError):
        pass
    if parsed is None:
        raise InvalidGeneration()
    if (
        (parsed.outcome is AnswerOutcome.ANSWERED and (not parsed.claims or parsed.clarification))
        or (parsed.outcome is not AnswerOutcome.ANSWERED and bool(parsed.claims))
        or (parsed.outcome is AnswerOutcome.INSUFFICIENT and bool(parsed.clarification))
        or (parsed.outcome is AnswerOutcome.CLARIFICATION and not parsed.clarification.strip())
    ):
        raise InvalidGeneration()
    sources = {source.source_id: source for source in context.sources}
    for text in [claim.text for claim in parsed.claims] + [parsed.clarification]:
        if re.search(r"https?://|www\.|\[|\]|<|>", text, flags=re.IGNORECASE):
            raise InvalidGeneration()
    for claim in parsed.claims:
        if not claim.text.strip():
            raise InvalidGeneration()
        for reference in claim.references:
            source = sources.get(reference.source_id)
            if (
                source is None
                or not reference.quote.strip()
                or reference.quote not in source.passage.chunk.text
            ):
                raise InvalidGeneration()
    return parsed


class GenerationUnavailable(AnswerError):
    message = "optional Groq generation runtime is unavailable"


class MissingGenerationCredentials(AnswerError):
    message = "no project Groq credential configured"


class GenerationUnauthorized(AnswerError):
    message = "Groq authorization failed"


class GenerationRateLimited(AnswerError):
    message = "Groq rate limit reached; no automatic retry was attempted"


class GenerationTimeout(AnswerError):
    message = "Groq request timed out; outcome is uncertain and no retry was attempted"


class GenerationContextRejected(AnswerError):
    message = "Groq rejected the bounded request context"


class GenerationTruncated(AnswerError):
    message = "Groq output was truncated; draft discarded"


class GenerationRefused(AnswerError):
    message = "Groq refused generation; draft discarded"


class GenerationProviderFailure(AnswerError):
    message = "Groq provider operation failed"


class PromptUnavailable(AnswerError):
    message = "managed prompt unavailable"


@dataclass(frozen=True, slots=True)
class PromptIdentity:
    name: str
    version: int | None
    digest: str
    source: Literal["bundled", "langfuse"]
    fallback: bool = False

    def __post_init__(self) -> None:
        if (
            type(self.name) is not str
            or re.fullmatch(r"[A-Za-z0-9_./-]{1,120}", self.name) is None
            or type(self.digest) is not str
            or re.fullmatch(r"[0-9a-f]{64}", self.digest) is None
            or self.source not in ("bundled", "langfuse")
            or type(self.fallback) is not bool
            or (
                self.source == "langfuse"
                and (type(self.version) is not int or self.version < 1 or self.fallback)
            )
            or (self.source == "bundled" and self.version is not None)
        ):
            raise PromptUnavailable()


@dataclass(frozen=True, slots=True)
class PromptMessage:
    role: Literal["system", "user"]
    content: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class PromptSnapshot:
    messages: tuple[PromptMessage, ...] = field(repr=False)
    identity: PromptIdentity

    def __post_init__(self) -> None:
        if (
            not isinstance(self.identity, PromptIdentity)
            or type(self.messages) is not tuple
            or len(self.messages) != 2
            or any(
                not isinstance(m, PromptMessage)
                or type(m.content) is not str
                or not m.content
                or len(m.content) > 16000
                for m in self.messages
            )
            or tuple(m.role for m in self.messages) != ("system", "user")
        ):
            raise PromptUnavailable()
        system, user = (m.content for m in self.messages)
        # This contract supports exactly one pre-serialized data variable, no placeholders.
        remaining = user.replace("{{request_json}}", "", 1)
        if (
            user.count("{{request_json}}") != 1
            or any(marker in system + remaining for marker in ("{{", "}}"))
            or prompt_digest(self.messages) != self.identity.digest
        ):
            raise PromptUnavailable()

    def compile(self, request_json: str) -> list[dict[str, str]]:
        # Single pass: inserted user/evidence strings are never templated again.
        return [
            {"role": m.role, "content": m.content.replace("{{request_json}}", request_json)}
            for m in self.messages
        ]


def prompt_digest(messages: tuple[PromptMessage, ...]) -> str:
    payload = json.dumps(
        [{"role": m.role, "content": m.content} for m in messages],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    try:
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()
    except UnicodeError:
        raise PromptUnavailable() from None
