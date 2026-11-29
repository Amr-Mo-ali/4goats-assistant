"""Contract identity, import independence, and canonical caller ownership."""

import ast
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from textwrap import dedent

import pytest

SYMBOLS = (
    "InvalidRetrievalInput",
    "RetrievalLimits",
    "RevisionScope",
    "RetrievalRequest",
    "RetrievalStatus",
    "RetrievedPassage",
    "RetrievalResult",
    "GuardedChunkReader",
)


def test_neutral_contracts_import_without_rankers_or_integrations() -> None:
    code = dedent("""
        import importlib.abc
        import sys

        blocked = (
            "fourgoats_assistant.lexical_retrieval",
            "fourgoats_assistant.modules.retrieval._application",
            "fourgoats_assistant.modules.retrieval._adapters",
            "fourgoats_assistant.observability",
            "fourgoats_assistant.semantic_retrieval",
            "fourgoats_assistant.search_analysis",
            "fourgoats_assistant.local_embeddings",
            "fourgoats_assistant.telemetry",
            "fourgoats_assistant.langfuse_tracing",
            "fourgoats_assistant.bootstrap",
            "fourgoats_assistant.infrastructure",
            "fourgoats_assistant.entrypoints",
            "fourgoats_assistant.application.retrieval.bm25",
            "fourgoats_assistant.application.retrieval.semantic",
            "fourgoats_assistant.application.retrieval.guarded",
            "fourgoats_assistant.application.retrieval.analysis",
            "fastapi", "psycopg", "groq", "httpx",
            "langfuse", "opentelemetry", "torch", "sentence_transformers",
        )
        class RejectIntegrations(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if any(fullname == name or fullname.startswith(name + ".") for name in blocked):
                    raise AssertionError("Neutral contracts imported " + fullname)
        sys.meta_path.insert(0, RejectIntegrations())
        from fourgoats_assistant.application.retrieval.contracts import RetrievalLimits
        assert RetrievalLimits().max_revisions == 32
        assert not any(name == prefix or name.startswith(prefix + ".")
                       for name in sys.modules for prefix in blocked)
    """)
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=10, check=False
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("name", SYMBOLS)
def test_legacy_imports_share_canonical_objects(name: str) -> None:
    from fourgoats_assistant import lexical_retrieval
    from fourgoats_assistant.modules.retrieval import contracts as contracts

    assert getattr(lexical_retrieval, name) is getattr(contracts, name)


def test_result_defaults_preserve_lexical_provenance() -> None:
    from fourgoats_assistant.modules.retrieval._domain import lexical as search_analysis
    from fourgoats_assistant.modules.retrieval.contracts import RetrievalResult, RetrievalStatus

    assert asdict(RetrievalResult(RetrievalStatus.NO_ELIGIBLE_CORPUS)) == {
        "status": "no_eligible_corpus",
        "passages": (),
        "analyzer_version": "ar-en-conservative/1",
        "ranker_version": "bm25-positive-idf/1",
        "embedding_profile_id": None,
    }
    assert search_analysis.ANALYZER_VERSION == "ar-en-conservative/1"
    assert search_analysis.RANKER_VERSION == "bm25-positive-idf/1"


def test_callers_import_shared_contracts_from_canonical_owner() -> None:
    root = Path(__file__).resolve().parents[1]
    violations = []
    for directory in ("src", "scripts", "tests", "examples"):
        for path in (root / directory).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if (
                    isinstance(node, ast.ImportFrom)
                    and node.module == "fourgoats_assistant.lexical_retrieval"
                    and any(alias.name in SYMBOLS for alias in node.names)
                ):
                    violations.append(str(path.relative_to(root)) + ":" + str(node.lineno))
    assert not violations, violations
