"""Fail-open tracing contracts with a deterministic backend; no live delivery."""

import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from fourgoats_assistant.bootstrap.telemetry import create_telemetry
from fourgoats_assistant.modules.answering.api import GroundedAnswerService
from fourgoats_assistant.observability.contracts import (
    Telemetry,
    TracingConfig,
    TracingConfigurationError,
    sanitize_text,
)
from tests.answer_doubles import ProviderDouble
from tests.test_grounded_answer import setup_answer


class BackendDouble:
    def __init__(self, failure: str = "") -> None:
        self.failure = failure
        self.flushes = self.shutdowns = 0

    @contextmanager
    def start(self, *args: object, **kwargs: object) -> Iterator[Any]:
        if self.failure == "start":
            raise RuntimeError("PRIVATE_TELEMETRY_DATA")

        class Span:
            trace_id = "a" * 32

            def update(inner, **values: object) -> None:
                if self.failure == "update":
                    raise RuntimeError("PRIVATE_TELEMETRY_DATA")

        yield Span()
        if self.failure == "close":
            raise RuntimeError("PRIVATE_TELEMETRY_DATA")

    def flush(self) -> bool:
        self.flushes += 1
        if self.failure == "flush":
            raise RuntimeError("PRIVATE_TELEMETRY_DATA")
        return True

    def shutdown(self) -> None:
        self.shutdowns += 1
        if self.failure == "shutdown":
            raise RuntimeError("PRIVATE_TELEMETRY_DATA")


def test_disabled_tracing_never_imports_sdk_or_requires_credentials() -> None:
    code = (
        "import sys; from fourgoats_assistant.telemetry import create_telemetry; "
        "from fourgoats_assistant.grounded_answer import GroundedAnswerService; "
        "t=create_telemetry(); assert t.backend is None; t.shutdown(); "
        "assert not any(n=='langfuse' or n.startswith('opentelemetry') for n in sys.modules)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        env=dict(os.environ) | {"FOURGOATS_TRACING_ENABLED": "false"},
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0


@pytest.mark.parametrize("version", ["", "3.99.0", "4.58.9", "not-a-version"])
def test_incompatible_or_unknown_self_hosted_version_is_refused(version: str) -> None:
    config = TracingConfig(True, "TEST_PUBLIC", "TEST_SECRET", "https://example.invalid", version)
    telemetry = create_telemetry(config=config)
    assert telemetry.backend is None and telemetry.status == "unconfirmed_or_incompatible_server"


@pytest.mark.parametrize("failure", ["start", "update", "close", "flush", "shutdown"])
def test_telemetry_failures_preserve_results_and_original_exceptions(failure: str) -> None:
    backend = BackendDouble(failure)
    telemetry = Telemetry(backend=backend)
    request, reader, retriever = setup_answer()
    assert GroundedAnswerService(retriever, reader, ProviderDouble(), telemetry=telemetry).answer(
        request
    )
    original = RuntimeError("PRIVATE_APPLICATION_DATA")
    with pytest.raises(RuntimeError) as caught:
        with telemetry.observe("answer-question", root=True):
            raise original
    assert caught.value is original
    telemetry.flush()
    telemetry.shutdown()
    telemetry.shutdown()
    assert backend.shutdowns == 1


def test_content_redaction_is_conservative_and_bounded() -> None:
    text = (
        "TEST_SECRET password=private jane@example.com postgresql://user:pass@host/db 12345678901"
    )
    masked = sanitize_text(text, ("TEST_SECRET",))
    assert all(
        value not in masked
        for value in ("TEST_SECRET", "private", "jane@", "user:pass", "12345678901")
    )
    assert len(sanitize_text("x" * 10_000)) <= 2000


def test_invalid_sampling_is_sanitized() -> None:
    values = {
        "FOURGOATS_TRACING_ENABLED": "true",
        "LANGFUSE_PUBLIC_KEY": "TEST_PUBLIC",
        "LANGFUSE_SECRET_KEY": "TEST_SECRET",
        "LANGFUSE_BASE_URL": "https://example.invalid",
        "LANGFUSE_SERVER_VERSION": "4.83.0",
        "LANGFUSE_SAMPLE_RATE": "nan",
    }
    with pytest.raises(TracingConfigurationError) as error:
        TracingConfig.from_mapping(values)
    assert "TEST_SECRET" not in str(error.value)


@pytest.mark.http
def test_fastapi_owns_one_client_until_shutdown(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from fourgoats_assistant.entrypoints import http as api

    backend = BackendDouble()
    telemetry = Telemetry(backend=backend)
    monkeypatch.setattr(api, "create_telemetry", lambda **kwargs: telemetry)
    application = api.create_app()
    with TestClient(application) as client:
        assert client.get("/health/live").status_code == 200
        assert application.state.telemetry is telemetry
        assert backend.flushes == backend.shutdowns == 0
    assert backend.shutdowns == 1
