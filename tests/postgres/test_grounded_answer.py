"""Real PostgreSQL authority races with a deterministic provider double, never live calls."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Event

import pytest
from psycopg import sql

from fourgoats_assistant.modules.answering.api import GroundedAnswerService
from fourgoats_assistant.modules.answering.contracts import (
    AnswerRequest,
    EvidenceChanged,
    EvidenceContext,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import PostgresChunkSetCatalog
from fourgoats_assistant.modules.knowledge.api import PublicationService
from fourgoats_assistant.modules.knowledge.contracts import (
    ChunkReadBudgetExceeded,
    DocumentMetadata,
)
from fourgoats_assistant.modules.retrieval.api import LexicalRetrieval
from fourgoats_assistant.modules.retrieval.contracts import (
    RetrievalLimits,
    RetrievalRequest,
    RetrievalResult,
    RevisionScope,
)
from scripts.retrieval_evaluation import CONFIG
from tests.answer_doubles import ProviderDouble, valid_content
from tests.postgres.test_ingestion import AUTH, CONTEXT, LATER, NOW
from tests.postgres.test_retrieval import prepare


@pytest.mark.parametrize(
    "phase", ["before_send", "during_generation", "uncited_source", "audit_change"]
)
def test_full_answer_context_is_fenced_without_locks_during_generation(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata, phase: str
) -> None:
    first = prepare(pg_catalog, metadata, identity="a-first", text="needle synthetic first")
    second = prepare(pg_catalog, metadata, identity="b-second", text="needle synthetic second")
    identities = (
        first.chunk_set.source.revision_identity,
        second.chunk_set.source.revision_identity,
    )
    reader = PostgresChunkSetCatalog(PostgresPublicationCatalog(schema=pg_catalog.schema))
    lexical = LexicalRetrieval(reader, RevisionScope(identities))
    ready, resume = Event(), Event()

    class PausedRetriever:
        def retrieve(self, request: RetrievalRequest) -> RetrievalResult:
            result = lexical.retrieve(request)
            if phase == "before_send":
                ready.set()
                assert resume.wait(10)
            return result

    def generate(context: EvidenceContext) -> str:
        if phase != "before_send":
            ready.set()
            assert resume.wait(10)
        return valid_content(context)  # only first passage is cited

    provider = ProviderDouble(generate)
    service = GroundedAnswerService(PausedRetriever(), reader, provider)
    request = AnswerRequest(RetrievalRequest("needle", CONTEXT, NOW, CONFIG.configuration_id, 2))
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(service.answer, request)
        try:
            assert ready.wait(10)
            independent = PostgresPublicationCatalog(schema=pg_catalog.schema)
            if phase == "audit_change":
                # An independently committed binding change must reject the draft too.
                independent._run(
                    lambda connection: connection.execute(
                        sql.SQL("UPDATE {} SET ingested_at = %s").format(
                            sql.Identifier(pg_catalog.schema, "chunk_sets")
                        ),
                        (LATER,),
                    )
                )
            else:
                identity = identities[1 if phase == "uncited_source" else 0]
                PublicationService(independent, AUTH).withdraw(
                    identity.document_id, identity.revision, actor="withdrawer", now=LATER
                )
        finally:
            resume.set()
        with pytest.raises(EvidenceChanged) as error:
            pending.result(timeout=10)
    assert len(provider.calls) == (0 if phase == "before_send" else 1)
    assert error.value.__context__ is None and error.value.__cause__ is None


def test_answer_authority_budget_counts_both_checks(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    receipt = prepare(pg_catalog, metadata, identity="source", text="needle synthetic")
    identity = receipt.chunk_set.source.revision_identity
    reader = PostgresChunkSetCatalog(pg_catalog)
    provider = ProviderDouble()
    service = GroundedAnswerService(
        LexicalRetrieval(reader, RevisionScope((identity,))),
        reader,
        provider,
        read_limits=RetrievalLimits(
            max_source_bytes=len(receipt.chunk_set.source.artifact.content)
        ),
    )
    with pytest.raises(ChunkReadBudgetExceeded) as error:
        service.answer(
            AnswerRequest(RetrievalRequest("needle", CONTEXT, NOW, CONFIG.configuration_id, 1))
        )
    assert len(provider.calls) == 1  # the second check cannot obtain a fresh allowance
    generation = getattr(error.value, "generation", None)
    assert generation is not None and generation.total_tokens == 2
    assert error.value.__context__ is None and error.value.__cause__ is None


def test_full_synthetic_evaluation_runs_offline_with_a_labeled_provider_double(
    pg_catalog: PostgresPublicationCatalog, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise the real disposable storage/CLI path; temporary report is NOT live evidence."""
    from scripts import answer_evaluation

    # The elevated native runner may not own pytest's shared Windows Temp directory.
    cache = Path(__file__).resolve().parents[2] / ".cache"
    with NamedTemporaryFile(
        dir=cache, prefix="answer-eval-test-", suffix=".md", delete=False
    ) as temporary:
        output = Path(temporary.name)
    try:
        monkeypatch.setattr(
            sys,
            "argv",
            ["answer_evaluation", "--live", "--backend", "bm25", "--output", str(output)],
        )
        provider = ProviderDouble()
        monkeypatch.setattr(answer_evaluation, "GroqGenerator", lambda key, **kwargs: provider)
        monkeypatch.setattr(answer_evaluation, "project_groq_key", lambda **kwargs: "TEST_ONLY_KEY")
        assert answer_evaluation.main() == 0
        report = output.read_text(encoding="utf-8")
        assert report.count("## ") == 20
        assert "pending human assessment" in report and len(provider.calls) <= 20
    finally:
        output.unlink()
