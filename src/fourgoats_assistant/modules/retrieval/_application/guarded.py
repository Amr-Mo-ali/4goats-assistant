"""Shared bounded authority-aware retrieval, independent of ranker implementations."""

from collections.abc import Callable

from fourgoats_assistant.modules.knowledge.contracts import (
    ChunkReadBudget,
    ChunkSetIneligible,
    ChunkSetNotFound,
    IngestionReceipt,
    RevisionIdentity,
    SourceNotFound,
    SourceUnavailable,
)
from fourgoats_assistant.modules.knowledge.ports import GuardedChunkReader
from fourgoats_assistant.modules.retrieval.contracts import (
    InvalidRetrievalInput,
    RetrievalRequest,
    RetrievalResult,
    RetrievalStatus,
    RetrievedPassage,
    RevisionScope,
)
from fourgoats_assistant.modules.retrieval.provenance import ANALYZER_VERSION, RANKER_VERSION
from fourgoats_assistant.observability.contracts import NO_TELEMETRY, Telemetry

_UNAVAILABLE = (SourceNotFound, SourceUnavailable, ChunkSetIneligible, ChunkSetNotFound)


def retrieve_guarded(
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
