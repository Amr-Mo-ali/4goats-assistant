"""Synchronous answer orchestration with complete pre-send and post-draft authority checks."""

from secrets import token_hex
from typing import Protocol

from fourgoats_assistant.answer_contracts import (
    AnswerError,
    AnswerOutcome,
    AnswerRequest,
    ContextBudgetExceeded,
    ContextLimits,
    EvidenceChanged,
    EvidenceContext,
    EvidenceSource,
    GenerationDraft,
    GroundedAnswer,
    StructuredAnswer,
    validate_response,
)
from fourgoats_assistant.chunk_ingestion import (
    ChunkSetIneligible,
    ChunkSetNotFound,
    IngestionReceipt,
    SourceNotFound,
    SourceUnavailable,
)
from fourgoats_assistant.chunk_read_budget import ChunkReadBudget
from fourgoats_assistant.lexical_retrieval import (
    GuardedChunkReader,
    RetrievalLimits,
    RetrievalRequest,
    RetrievalResult,
)
from fourgoats_assistant.telemetry import NO_TELEMETRY, Telemetry


class AnswerRetriever(Protocol):
    def retrieve(self, request: RetrievalRequest) -> RetrievalResult: ...


class AnswerGenerator(Protocol):
    def generate(self, context: EvidenceContext) -> GenerationDraft: ...


DEFAULT_CONTEXT_LIMITS = ContextLimits()
DEFAULT_READ_LIMITS = RetrievalLimits()


def build_context(
    request: AnswerRequest, result: RetrievalResult, limits: ContextLimits
) -> EvidenceContext:
    if len(result.passages) > limits.max_passages:
        raise ContextBudgetExceeded()
    sources = tuple(EvidenceSource("s_" + token_hex(12), passage) for passage in result.passages)
    if (
        sum(len(source.passage.chunk.text.encode("utf-8")) for source in sources)
        > limits.max_payload_bytes
    ):
        raise ContextBudgetExceeded()
    context = EvidenceContext(request, sources)
    if len(context.payload.encode("utf-8")) > limits.max_payload_bytes:
        raise ContextBudgetExceeded()
    return context


def recheck_context(
    context: EvidenceContext, reader: GuardedChunkReader, budget: ChunkReadBudget
) -> None:
    checked: dict[tuple[str, str, str], IngestionReceipt] = {}
    request = context.request.retrieval
    for source in context.sources:
        expected = source.passage
        identity = expected.publication.revision_identity
        key = (identity.document_id, identity.revision, expected.chunk.config.configuration_id)
        if key not in checked:
            receipt = None
            try:
                receipt = reader.read_eligible_chunk_set(
                    identity,
                    request.configuration_id,
                    request.context,
                    now=request.now,
                    budget=budget,
                )
            except (SourceNotFound, SourceUnavailable, ChunkSetIneligible, ChunkSetNotFound):
                pass
            if receipt is None:
                raise EvidenceChanged()
            checked[key] = receipt
        current = checked[key]
        if (
            current.chunk_set.source != expected.publication
            or current.chunk_set.ingestion_id != expected.ingestion_id
            or current.ingested_at != expected.ingested_at
            or current.chunk_set.config != expected.chunk.config
            or expected.chunk not in current.chunk_set.chunks
        ):
            raise EvidenceChanged()


class GroundedAnswerService:
    def __init__(
        self,
        retriever: AnswerRetriever,
        reader: GuardedChunkReader,
        generator: AnswerGenerator,
        *,
        limits: ContextLimits = DEFAULT_CONTEXT_LIMITS,
        read_limits: RetrievalLimits = DEFAULT_READ_LIMITS,
        telemetry: Telemetry = NO_TELEMETRY,
    ) -> None:
        self.retriever, self.reader, self.generator = retriever, reader, generator
        self.limits, self.read_limits = limits, read_limits
        self.telemetry = telemetry

    def answer(self, request: AnswerRequest) -> GroundedAnswer:
        with self.telemetry.observe(
            "answer-question",
            root=True,
            backend=getattr(self.retriever, "backend_name", None),
            configuration_id=request.retrieval.configuration_id,
        ) as root:
            root.query(request.retrieval.query)
            answer = self._answer(request)
            root.delivered(answer)
            return answer

    def _answer(self, request: AnswerRequest) -> GroundedAnswer:
        with self.telemetry.observe("retrieve-context", "retriever") as retrieval:
            result = self.retriever.retrieve(request.retrieval)
            retrieval.annotate(selected_count=len(result.passages))
        with self.telemetry.observe("prepare-context") as preparation:
            context = build_context(request, result, self.limits)
            preparation.annotate(selected_count=len(context.sources))
        if not context.sources:
            empty_response = StructuredAnswer(
                outcome=AnswerOutcome.INSUFFICIENT, claims=(), clarification=""
            )
            return GroundedAnswer(empty_response, context)
        limits = self.read_limits
        budget = ChunkReadBudget(
            limits.max_source_bytes,
            limits.max_chunks,
            limits.max_text_bytes,
            limits.max_record_bytes,
            limits.max_window_characters,
        )
        with self.telemetry.observe("recheck-authority", phase="before_generation"):
            recheck_context(context, self.reader, budget)
        draft = self.generator.generate(context)  # exactly one call, no database lock spans it
        rejected: type[AnswerError] | None = None
        response: StructuredAnswer | None = None
        try:
            with self.telemetry.observe("validate-evidence"):
                response = validate_response(draft.content, context, self.limits)
            with self.telemetry.observe("recheck-authority", phase="after_generation"):
                recheck_context(context, self.reader, budget)
        except AnswerError as error:
            rejected = type(error)
        except Exception as error:
            # Preserve the original read failure while retaining only provider audit data.
            vars(error)["generation"] = draft.metadata
            raise
        if rejected is not None:
            raise rejected(draft.metadata)
        assert response is not None
        return GroundedAnswer(response, context, draft.metadata)
