import sys
from pathlib import Path

import pytest

from fourgoats_assistant.bootstrap import credentials
from fourgoats_assistant.entrypoints import answer_cli as answer_cli
from fourgoats_assistant.modules.answering._application.answer import build_context
from fourgoats_assistant.modules.answering.contracts import ContextLimits
from scripts import answer_evaluation
from tests.answer_doubles import ProviderDouble
from tests.test_grounded_answer import setup_answer


def test_credentials_are_explicit_project_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(credentials, "ROOT", tmp_path)
    monkeypatch.delenv("FOURGOATS_GROQ_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "UNRELATED_GLOBAL_TEST_KEY")
    (tmp_path / ".env").write_text("GROQ_API_KEY=PROJECT_FILE_TEST_KEY\n", encoding="utf-8")
    assert credentials.project_groq_key() is None
    assert credentials.project_groq_key(project_env=True) == "PROJECT_FILE_TEST_KEY"
    monkeypatch.setenv("FOURGOATS_GROQ_API_KEY", "PROJECT_EXPLICIT_TEST_KEY")
    assert credentials.project_groq_key() == "PROJECT_EXPLICIT_TEST_KEY"


def test_cli_requires_backend_and_explicit_live_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["answer_cli"])
    with pytest.raises(SystemExit) as error:
        answer_cli.main()
    assert error.value.code == 2


def test_live_evaluation_missing_credentials_fails_before_database_or_calls(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    output = tmp_path / "blocked.md"
    monkeypatch.setattr(
        sys, "argv", ["answer_evaluation", "--live", "--backend", "bm25", "--output", str(output)]
    )
    monkeypatch.setattr(answer_evaluation, "project_groq_key", lambda **kwargs: None)
    assert answer_evaluation.main() == 1
    assert "actual calls: **0**" in output.read_text(encoding="utf-8")


def test_live_cap_counts_every_attempt_without_repair_calls() -> None:
    request, _, retriever = setup_answer()
    context = build_context(request, retriever.retrieve(request.retrieval), ContextLimits())
    provider = ProviderDouble()
    capped = answer_evaluation.CappedGenerator(provider, 2)
    assert capped.generate(context) and capped.generate(context)
    with pytest.raises(answer_evaluation.LiveCallBudgetExceeded):
        capped.generate(context)
    assert capped.calls == len(provider.calls) == 2
