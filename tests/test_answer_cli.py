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


def test_evaluation_report_serializes_exact_prompt_provenance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import argparse
    from collections.abc import Iterator
    from contextlib import contextmanager
    from dataclasses import replace
    from types import SimpleNamespace

    from fourgoats_assistant.modules.answering.api import (
        BundledPromptProvider,
        GroundedAnswerService,
    )
    from fourgoats_assistant.observability.contracts import NO_TELEMETRY
    from scripts import retrieval_evaluation
    from tests import postgres_support

    request, reader, retriever = setup_answer()
    answer = GroundedAnswerService(retriever, reader, ProviderDouble()).answer(request)
    answer = replace(
        answer,
        generation=replace(answer.generation, prompt=BundledPromptProvider().resolve().identity),
    )

    @contextmanager
    def catalog() -> Iterator[object]:
        yield SimpleNamespace(compare_exchange=lambda *args: True)

    monkeypatch.setattr(postgres_support, "isolated_catalog", catalog)
    # This test isolates report serialization; frozen artifact parity is a separate check.
    monkeypatch.setattr(answer_evaluation, "frozen_inputs", retrieval_evaluation.corpus)
    monkeypatch.setattr(answer_evaluation, "PostgresChunkSetCatalog", lambda value: object())
    monkeypatch.setattr(
        answer_evaluation,
        "ChunkIngestionService",
        lambda value: SimpleNamespace(ingest=lambda *args, **kwargs: None),
    )
    monkeypatch.setattr(answer_evaluation, "compose_retriever", lambda *args, **kwargs: retriever)
    monkeypatch.setattr(
        answer_evaluation,
        "GroundedAnswerService",
        lambda *args, **kwargs: SimpleNamespace(answer=lambda req: answer),
    )
    output = tmp_path / "synthetic-report.md"
    assert (
        answer_evaluation.evaluate_live(
            argparse.Namespace(backend="bm25", max_calls=4, output=output),
            "unused-synthetic-key",
            NO_TELEMETRY,
        )
        == 0
    )
    report = output.read_text(encoding="utf-8")
    assert '"source": "bundled"' in report
    assert answer.generation.prompt.digest in report


def test_structured_provider_failure_keeps_cli_exit_one_without_abstention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:

    import httpx

    from fourgoats_assistant.bootstrap import answering
    from fourgoats_assistant.observability.contracts import NO_TELEMETRY

    request, reader, retriever = setup_answer()
    scope = tmp_path / "scope.json"
    scope.write_text('[{"document_id":"synthetic","revision":"revision"}]', encoding="utf8")
    calls = []

    def respond(http_request):
        calls.append(1)
        return httpx.Response(
            400,
            json={"error": {"code": "json_validate_failed", "message": "SYNTHETIC_PRIVATE"}},
            headers={"x-request-id": "req-cli-failure"},
        )

    def compose(*args, **kwargs):
        service = answering.compose_answer_service(*args, **kwargs)
        service.generator._transport = httpx.MockTransport(respond)
        return service

    monkeypatch.setenv("FOURGOATS_GROQ_API_KEY", "SYNTHETIC_CLI_KEY")
    monkeypatch.setattr(answer_cli, "create_telemetry", lambda **kwargs: NO_TELEMETRY)
    monkeypatch.setattr(
        answer_cli, "compose_answer_dependencies", lambda *a, **k: (retriever, reader)
    )
    monkeypatch.setattr(answer_cli, "compose_answer_service", compose)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "fourgoats-answer",
            "--backend",
            "bm25",
            "--live",
            "--scope-file",
            str(scope),
            "--configuration-id",
            request.retrieval.configuration_id,
            "--question",
            request.retrieval.query,
            "--platform",
            request.retrieval.context.platform.value,
            "--language",
            "en",
            "--at",
            request.retrieval.now.isoformat(),
        ],
    )
    assert answer_cli.main() == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "Answer attempt failed: GenerationProviderFailure\n"
    assert calls == [1]
    assert "insufficient" not in captured.err and "SYNTHETIC_PRIVATE" not in captured.err
