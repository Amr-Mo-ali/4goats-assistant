"""Real PostgreSQL authority tests with explicitly deterministic, non-model vector doubles."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

import pytest

from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import PostgresChunkSetCatalog
from fourgoats_assistant.modules.knowledge.api import PublicationService
from fourgoats_assistant.modules.knowledge.contracts import (
    ChunkReadBudgetExceeded,
    DocumentMetadata,
)
from fourgoats_assistant.modules.retrieval._application import semantic as semantic_retrieval
from fourgoats_assistant.modules.retrieval.api import DenseRetrieval, E5Embedder
from fourgoats_assistant.modules.retrieval.contracts import (
    EmbeddingBatch,
    EmbeddingBudgetExceeded,
    EmbeddingInferenceError,
    EmbeddingLimits,
    EmbeddingTokenLimitExceeded,
    RetrievalLimits,
    RetrievalRequest,
    RevisionScope,
    cosine_scores,
)
from scripts.retrieval_evaluation import CONFIG
from tests.postgres.test_ingestion import AUTH, CONTEXT, LATER, NOW
from tests.postgres.test_retrieval import prepare
from tests.semantic_doubles import TEST_PROFILE, TestRuntime


def test_only_eligible_persisted_sources_enter_embedding_path(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    good = prepare(pg_catalog, metadata, identity="eligible", text="needle original نَصّ\r\n")
    bad_data = DocumentMetadata.model_validate(
        metadata.model_dump()
        | {
            "applicability": {"kind": "version_independent", "platforms": ["ios"]},
        }
    )
    bad = prepare(pg_catalog, bad_data, identity="ineligible", text="needle FORBIDDEN_SOURCE")
    scope = RevisionScope(
        (bad.chunk_set.source.revision_identity, good.chunk_set.source.revision_identity)
    )
    runtime = TestRuntime()
    result = DenseRetrieval(
        PostgresChunkSetCatalog(pg_catalog), scope, E5Embedder(runtime, profile=TEST_PROFILE)
    ).retrieve(RetrievalRequest("needle", CONTEXT, NOW, CONFIG.configuration_id, 1))
    assert result.passages[0].publication == good.chunk_set.source
    assert result.passages[0].chunk == good.chunk_set.chunks[0]
    assert result.passages[0].embedding_profile_id == TEST_PROFILE.profile_id
    assert not any("FORBIDDEN_SOURCE" in text for batch in runtime.seen for text in batch)
    assert ("passage: needle original نَصّ\r\n",) in runtime.seen


@pytest.mark.parametrize("phase", ["embedding", "ranking"])
def test_withdrawal_during_cpu_work_keeps_eligible_fallback(
    pg_catalog: PostgresPublicationCatalog,
    metadata: DocumentMetadata,
    monkeypatch: pytest.MonkeyPatch,
    phase: str,
) -> None:
    first = prepare(pg_catalog, metadata, identity="a-first", text="needle")
    fallback = prepare(pg_catalog, metadata, identity="b-fallback", text="other source")
    identity = first.chunk_set.source.revision_identity
    ready, resume = Event(), Event()
    paused = False

    def pause() -> None:
        nonlocal paused
        if not paused:
            paused = True
            ready.set()
            assert resume.wait(timeout=10)

    class PausedRuntime(TestRuntime):
        def encode(self, formatted: tuple[str, ...], *, batch_size: int) -> object:
            if phase == "embedding" and formatted[0].startswith("passage: "):
                pause()
            return super().encode(formatted, batch_size=batch_size)

    def paused_cosine(query: EmbeddingBatch, passages: EmbeddingBatch) -> tuple[float, ...]:
        if phase == "ranking":
            pause()
        return cosine_scores(query, passages)

    monkeypatch.setattr(semantic_retrieval, "cosine_scores", paused_cosine)
    runtime = PausedRuntime()
    retriever = DenseRetrieval(
        PostgresChunkSetCatalog(PostgresPublicationCatalog(schema=pg_catalog.schema)),
        RevisionScope((identity, fallback.chunk_set.source.revision_identity)),
        E5Embedder(runtime, profile=TEST_PROFILE),
    )
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(
            retriever.retrieve, RetrievalRequest("needle", CONTEXT, NOW, CONFIG.configuration_id, 1)
        )
        try:
            assert ready.wait(timeout=10)
            # Commit during paused CPU work to prove it holds no publication lock.
            withdrawn = PublicationService(
                PostgresPublicationCatalog(schema=pg_catalog.schema), AUTH
            ).withdraw(
                identity.document_id,
                identity.revision,
                actor="withdrawer",
                now=LATER,
            )
        finally:
            resume.set()
        result = future.result(timeout=10)
    assert len(result.passages) == 1
    assert result.passages[0].publication == fallback.chunk_set.source
    assert result.passages[0].score == 0.0  # no invented abstention threshold
    assert runtime.encoded[-1] == ("passage: other source",)
    assert retriever.ranking_rounds == 2 and pg_catalog.get(identity) == withdrawn


@pytest.mark.parametrize(
    "failure", ["source_budget", "embedding_budget", "token_limit", "inference"]
)
def test_explicit_dense_failures_never_fall_back_to_bm25(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata, failure: str
) -> None:
    receipt = prepare(pg_catalog, metadata, identity="source", text="needle")
    runtime = TestRuntime()
    read_limits = RetrievalLimits()
    embedding_limits = EmbeddingLimits()
    expected: type[Exception]
    if failure == "source_budget":
        read_limits = replace(read_limits, max_source_bytes=1)
        expected = ChunkReadBudgetExceeded
    elif failure == "embedding_budget":
        embedding_limits = replace(embedding_limits, max_texts=1)
        expected = EmbeddingBudgetExceeded
    elif failure == "token_limit":
        runtime.counts = (513,)
        expected = EmbeddingTokenLimitExceeded
    else:
        runtime.fail = "encode"
        expected = EmbeddingInferenceError
    retriever = DenseRetrieval(
        PostgresChunkSetCatalog(pg_catalog),
        RevisionScope((receipt.chunk_set.source.revision_identity,), read_limits),
        E5Embedder(runtime, profile=TEST_PROFILE, limits=embedding_limits),
    )
    with pytest.raises(expected) as error:
        retriever.retrieve(RetrievalRequest("needle", CONTEXT, NOW, CONFIG.configuration_id, 1))
    assert error.value.__context__ is None and error.value.__cause__ is None
    if failure == "source_budget":
        assert not runtime.seen
