"""Shared retrieval ownership and non-publication binding invalidation through both rankers."""

import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timedelta
from textwrap import dedent
from unittest.mock import MagicMock

import pytest

from fourgoats_assistant.modules.knowledge.contracts import (
    ChunkReadBudget,
    DocumentMetadata,
    IngestionReceipt,
    Platform,
    PublicationRecord,
    RequestContext,
    RevisionIdentity,
    SourceUnavailable,
    build_document_artifact,
)
from fourgoats_assistant.modules.knowledge.ports import GuardedChunkReader
from fourgoats_assistant.modules.retrieval._application import guarded as guarded
from fourgoats_assistant.modules.retrieval.api import DenseRetrieval, E5Embedder, LexicalRetrieval
from fourgoats_assistant.modules.retrieval.contracts import (
    EmbeddingLimits,
    RetrievalRequest,
    RevisionScope,
)
from scripts.retrieval_evaluation import AT, CONFIG, ReferenceReader, corpus
from tests.semantic_doubles import TEST_PROFILE, TestRuntime


@pytest.mark.parametrize(
    "module",
    [
        "fourgoats_assistant.modules.retrieval._application.guarded",
        "fourgoats_assistant.modules.retrieval._application.semantic",
    ],
)
def test_imports_need_no_lexical_implementation_or_optional_sdk(module: str) -> None:
    code = dedent("""
        import importlib
        import importlib.abc
        import sys

        blocked = (
            "fourgoats_assistant.lexical_retrieval",
            "fourgoats_assistant.search_analysis",
            "fourgoats_assistant.modules.retrieval._application.lexical",
            "fourgoats_assistant.modules.retrieval._domain.lexical",
            "fourgoats_assistant.modules.knowledge._adapters",
            "fourgoats_assistant.observability._adapters",
            "fourgoats_assistant.application.retrieval.bm25",
            "fourgoats_assistant.application.retrieval.semantic",
            "fourgoats_assistant.langfuse_tracing",
            "fourgoats_assistant.api", "fourgoats_assistant.answer_cli",
            "fourgoats_assistant.postgres_catalog", "fourgoats_assistant.postgres_chunks",
            "fastapi", "psycopg", "groq", "httpx", "langfuse", "opentelemetry",
            "torch", "sentence_transformers",
        )
        if sys.argv[1].endswith(".guarded"):
            blocked += ("fourgoats_assistant.modules.retrieval._application.semantic",)
        class RejectImplementations(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if any(fullname == n or fullname.startswith(n + ".") for n in blocked):
                    raise AssertionError("Unexpected implementation import: " + fullname)
        sys.meta_path.insert(0, RejectImplementations())
        importlib.import_module(sys.argv[1])
        assert not any(name == prefix or name.startswith(prefix + ".")
                       for name in sys.modules for prefix in blocked)
    """)
    result = subprocess.run(
        [sys.executable, "-B", "-c", code, module],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def records() -> tuple[PublicationRecord, ...]:
    base = corpus()[0]
    result = []
    for name, text in (("a-first", "needle"), ("b-fallback", "needle fallback")):
        metadata = DocumentMetadata.model_validate(
            base.artifact.metadata.model_dump() | {"document_id": name}
        )
        result.append(
            replace(
                base,
                publication_id="guarded-test:" + name,
                artifact=build_document_artifact(metadata, text.encode("utf-8")),
            )
        )
    return tuple(result)


def retriever(
    backend: str, reader: GuardedChunkReader, scope: RevisionScope
) -> LexicalRetrieval | DenseRetrieval:
    if backend == "bm25":
        return LexicalRetrieval(reader, scope)
    return DenseRetrieval(
        reader,
        scope,
        E5Embedder(TestRuntime(), profile=TEST_PROFILE, limits=EmbeddingLimits(max_texts=5)),
    )


def request() -> RetrievalRequest:
    return RetrievalRequest(
        "needle", RequestContext(platform=Platform.ANDROID), AT, CONFIG.configuration_id, 1
    )


@pytest.mark.parametrize("backend", ["bm25", "e5"])
def test_rankers_use_the_canonical_shared_function(
    monkeypatch: pytest.MonkeyPatch, backend: str
) -> None:
    sources = records()
    reader = ReferenceReader(sources)
    scope = RevisionScope(tuple(source.revision_identity for source in sources))
    operation = MagicMock(wraps=guarded.retrieve_guarded)
    monkeypatch.setattr(guarded, "retrieve_guarded", operation)
    query = request()
    result = retriever(backend, reader, scope).retrieve(query)
    assert result.passages[0].publication == sources[0]
    assert operation.call_count == 1
    assert operation.call_args.args[:3] == (reader, scope, query)


@pytest.mark.parametrize("backend", ["bm25", "e5"])
@pytest.mark.parametrize("change", ["unavailable", "receipt_binding"])
def test_selected_source_invalidation_refills_from_the_same_bounded_scope(
    backend: str, change: str
) -> None:
    sources = records()
    first, second = (source.revision_identity for source in sources)
    calls: list[RevisionIdentity] = []
    budgets: list[ChunkReadBudget | None] = []

    class ChangingReader(ReferenceReader):
        def read_eligible_chunk_set(
            self,
            identity: RevisionIdentity,
            configuration_id: str,
            context: RequestContext,
            *,
            now: datetime,
            budget: ChunkReadBudget | None = None,
        ) -> IngestionReceipt:
            calls.append(identity)
            budgets.append(budget)
            receipt = super().read_eligible_chunk_set(
                identity, configuration_id, context, now=now, budget=budget
            )
            if identity == first and calls.count(first) > 1:
                if change == "unavailable":
                    raise SourceUnavailable()
                return replace(receipt, ingested_at=receipt.ingested_at + timedelta(seconds=1))
            return receipt

    reader = ChangingReader(sources)
    scope = RevisionScope((second, first))
    search = retriever(backend, reader, scope)
    result = search.retrieve(request())
    assert len(result.passages) == 1
    assert result.passages[0].publication == sources[1]
    assert calls == [first, second, first, second]
    assert budgets[0] is not None and all(budget is budgets[0] for budget in budgets)
    if isinstance(search, DenseRetrieval):
        assert search.ranking_rounds == 2
        assert isinstance(search.embedder, E5Embedder)
        assert search.embedder.query_count == 2 and search.embedder.passage_count == 3
        assert isinstance(search.embedder.runtime, TestRuntime)
        assert len(search.embedder.runtime.encoded) == 4
        assert search.embedder.runtime.encoded[-1] == ("passage: needle fallback",)
