"""Positive and negative module rules, compatibility, imports and composition ordering."""

import importlib
import json
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest

from scripts.check_architecture import check, cycles, imports, violations

ROOT = Path(__file__).resolve().parents[1]
COMPATIBILITY: dict[str, dict[str, str]] = json.loads(
    (ROOT / "tests/architecture_compatibility.json").read_text(encoding="utf-8")
)


def test_repository_obeys_module_rules() -> None:
    assert check(ROOT) == []


@pytest.mark.parametrize("legacy", sorted(COMPATIBILITY))
def test_all_retained_c_objects_have_one_canonical_definition(legacy: str) -> None:
    old = importlib.import_module(legacy)
    for name, target in COMPATIBILITY[legacy].items():
        assert getattr(old, name) is getattr(importlib.import_module(target), name), (legacy, name)


@pytest.mark.parametrize(
    "module",
    [
        "modules.knowledge.contracts",
        "modules.knowledge.ports",
        "modules.knowledge.api",
        "modules.retrieval.contracts",
        "modules.retrieval.ports",
        "modules.retrieval.api",
        "modules.answering.contracts",
        "modules.answering.ports",
        "modules.answering.api",
        "observability.contracts",
        "shared.identity",
    ],
)
def test_public_imports_are_inert_and_sdk_free(module: str) -> None:
    code = dedent("""
        import importlib
        import importlib.abc
        import sys
        api = sys.argv[1].endswith(".api")
        sdk = ("fastapi", "psycopg", "groq", "httpx", "langfuse", "opentelemetry",
               "torch", "sentence_transformers", "requests")
        class RejectImplementations(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if any(fullname == p or fullname.startswith(p + ".") for p in sdk):
                    raise AssertionError("Unexpected SDK: " + fullname)
                if fullname.startswith("fourgoats_assistant.") and (
                    "._adapters" in fullname or ".bootstrap" in fullname
                    or ".entrypoints" in fullname
                    or (not api and "._application" in fullname)
                ):
                    raise AssertionError("Unexpected implementation: " + fullname)
        sys.meta_path.insert(0, RejectImplementations())
        imported = importlib.import_module("fourgoats_assistant." + sys.argv[1])
        assert imported is not None
        assert not any(n == p or n.startswith(p + ".") for n in sys.modules for p in sdk)
    """)
    result = subprocess.run(
        [sys.executable, "-B", "-c", code, module],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "source,target",
    [
        ("modules.knowledge._application.publication", "modules.retrieval.contracts"),
        ("modules.retrieval._application.guarded", "modules.answering.contracts"),
        ("modules.answering._application.answer", "modules.knowledge._adapters.postgres_catalog"),
        (
            "modules.retrieval._application.semantic",
            "modules.retrieval._adapters.sentence_transformers",
        ),
        ("modules.knowledge._domain.publication", "observability.contracts"),
        ("observability.core", "modules.answering.contracts"),
        ("shared.identity", "modules.knowledge.contracts"),
        ("entrypoints.http", "modules.knowledge._adapters.postgres_catalog"),
    ],
)
def test_forbidden_imports_fail_even_under_type_checking(source: str, target: str) -> None:
    prefix = "fourgoats_assistant."
    sources = {
        prefix + source: "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import "
        + prefix
        + target,
        prefix + target: "",
    }
    assert violations(sources)


def test_storage_port_reexport_cannot_bypass_knowledge() -> None:
    p = "fourgoats_assistant.modules."
    sources = {
        p + "knowledge.ports": "class PublicationCatalog: pass",
        p + "retrieval.contracts": (
            "from fourgoats_assistant.modules.knowledge.ports import PublicationCatalog as Catalog"
        ),
        p + "answering._application.answer": (
            "from fourgoats_assistant.modules.retrieval.contracts import Catalog"
        ),
    }
    assert any("raw knowledge storage port" in finding for finding in violations(sources))


def test_public_contract_cannot_load_an_implementation_transitively() -> None:
    p = "fourgoats_assistant.modules.retrieval."
    sources = {
        p + "contracts": "from .helper import Value",
        p + "helper": "from ._application.rank import Value",
        p + "_application.rank": "class Value: pass",
    }
    assert any("public contract loads implementation" in f for f in violations(sources))


def test_relative_alias_and_literal_dynamic_imports_are_resolved() -> None:
    module = "fourgoats_assistant.modules.retrieval._application.rank"
    targets = {
        e.target
        for e in imports(
            module,
            dedent("""
        from ..contracts import RetrievalRequest
        from importlib import import_module as load
        load("fourgoats_assistant.modules.knowledge._adapters.postgres_catalog")
    """),
            set(),
        )
    }
    assert "fourgoats_assistant.modules.retrieval.contracts" in targets
    assert "fourgoats_assistant.modules.knowledge._adapters.postgres_catalog" in targets
    assert violations({module: 'from importlib import import_module as load\nload("psycopg")'})


def test_cycles_include_aliases_and_type_only_imports() -> None:
    p = "fourgoats_assistant.modules.retrieval."
    sources = {
        p + "contracts": (
            "from typing import TYPE_CHECKING\n"
            "if TYPE_CHECKING:\n    from .ports import Reader as R"
        ),
        p + "ports": "from .contracts import Request",
    }
    assert any("import cycle" in finding for finding in violations(sources))
    assert cycles({"a": {"b"}, "b": set()}) == []


def test_compatibility_facades_cannot_acquire_another_implementation() -> None:
    sources = {"fourgoats_assistant.publication": "class PublicationRecord: pass"}
    assert any("compatibility facade contains implementation" in f for f in violations(sources))


def test_legacy_schema_module_still_executes_its_parser() -> None:
    result = subprocess.run(
        [sys.executable, "-B", "-m", "fourgoats_assistant.postgres_schema", "--help"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0 and "--schema" in result.stdout and "--upgrade" in result.stdout


@pytest.mark.parametrize("question, expected_calls", [("needle", 1), (" ", 0)])
def test_cli_composition_preserves_provider_construction_order(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, question: str, expected_calls: int
) -> None:
    from fourgoats_assistant.bootstrap import answering
    from fourgoats_assistant.entrypoints import answer_cli
    from fourgoats_assistant.observability.contracts import Telemetry
    from tests.answer_doubles import ProviderDouble
    from tests.test_grounded_answer import setup_answer

    request, reader, retriever = setup_answer()
    question = request.retrieval.query if expected_calls else question
    scope = tmp_path / "scope.json"
    scope.write_text(
        json.dumps(
            [
                {"document_id": r.document_id, "revision": r.revision}
                for r in retriever.scope.revisions
            ]
        ),
        encoding="utf-8",
    )
    calls: list[str] = []
    provider = ProviderDouble()

    def publication(**kwargs: object) -> object:
        calls.append("publication")
        return object()

    def chunks(value: object) -> object:
        calls.append("reader")
        return reader

    def search(*args: object, **kwargs: object) -> object:
        calls.append("retriever")
        return retriever

    def generator(*args: object, **kwargs: object) -> ProviderDouble:
        calls.append("provider")
        return provider

    monkeypatch.setattr(answering, "PostgresPublicationCatalog", publication)
    monkeypatch.setattr(answering, "PostgresChunkSetCatalog", chunks)
    monkeypatch.setattr(answering, "compose_retriever", search)
    monkeypatch.setattr(answering, "GroqGenerator", generator)
    monkeypatch.setattr(answering, "project_groq_key", lambda **kwargs: "TEST_ONLY")
    monkeypatch.setattr(answer_cli, "create_telemetry", lambda **kwargs: Telemetry())
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "answer_cli",
            "--backend",
            "bm25",
            "--live",
            "--scope-file",
            str(scope),
            "--configuration-id",
            request.retrieval.configuration_id,
            "--question",
            question,
            "--language",
            "en",
            "--platform",
            "android",
            "--at",
            request.retrieval.now.isoformat(),
        ],
    )
    assert answer_cli.main() == (0 if expected_calls else 1)
    assert len(provider.calls) == expected_calls
    assert calls == ["publication", "reader", "retriever"] + (
        ["provider"] if expected_calls else []
    )


def test_new_business_module_requires_an_explicit_dependency_policy() -> None:
    assert any(
        "unknown business module" in finding
        for finding in violations(
            {
                "fourgoats_assistant.modules.unregistered.contracts": "",
            }
        )
    )


def test_server_entry_point_smoke_intercepts_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace
    from unittest.mock import Mock

    import fourgoats_assistant

    # The server command has no --help parser. Replace its runner before dispatch.
    runner = Mock()
    monkeypatch.setitem(sys.modules, "uvicorn", SimpleNamespace(run=runner))
    fourgoats_assistant.main()
    runner.assert_called_once_with(
        "fourgoats_assistant.api:create_app",
        factory=True,
        host="127.0.0.1",
        port=8010,
    )
