"""HTTP configuration reaches the real telemetry factory without loading an SDK."""

import asyncio
import importlib
import os
from threading import Event
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fourgoats_assistant.bootstrap import telemetry as telemetry
from fourgoats_assistant.bootstrap.settings import Environment, Settings
from fourgoats_assistant.entrypoints import http as api
from fourgoats_assistant.observability.contracts import Telemetry, TracingConfig
from tests.test_telemetry import BackendDouble


@pytest.mark.http
@pytest.mark.parametrize(
    ("process_environment", "explicit_environment", "enabled", "expected_environment"),
    [
        ("local", Environment.PRODUCTION, True, "production"),
        ("invalid-process-value", Environment.PRODUCTION, True, "production"),
        ("test", None, True, "test"),
        (None, None, True, "local"),
        ("local", Environment.PRODUCTION, False, "production"),
    ],
)
def test_http_telemetry_uses_effective_application_environment(
    monkeypatch: pytest.MonkeyPatch,
    process_environment: str | None,
    explicit_environment: Environment | None,
    enabled: bool,
    expected_environment: str,
) -> None:
    values = {
        "FOURGOATS_TRACING_ENABLED": str(enabled).lower(),
        "LANGFUSE_PUBLIC_KEY": "HTTP_TEST_PUBLIC" if enabled else "",
        "LANGFUSE_SECRET_KEY": "HTTP_TEST_SECRET" if enabled else "",
        "LANGFUSE_BASE_URL": "https://example.invalid/" if enabled else "",
        "LANGFUSE_SERVER_VERSION": "4.83.0",
        "LANGFUSE_SAMPLE_RATE": "0.25",
        "FOURGOATS_TRACE_CONTENT": "true",
        "FOURGOATS_APP_RELEASE": "http-regression",
        "OTEL_BSP_MAX_QUEUE_SIZE": "64",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    if process_environment is None:
        monkeypatch.delenv("FOURGOATS_ENVIRONMENT", raising=False)
    else:
        monkeypatch.setenv("FOURGOATS_ENVIRONMENT", process_environment)
    monkeypatch.setattr(telemetry, "_CLAIMED_PROJECTS", set())

    configurations: list[TracingConfig] = []

    class Backend(BackendDouble):
        def __init__(self, config: TracingConfig, exporter: Any) -> None:
            super().__init__()
            configurations.append(config)
            with pytest.raises(RuntimeError, match="no running event loop"):
                asyncio.get_running_loop()

        def shutdown(self) -> None:
            with pytest.raises(RuntimeError, match="no running event loop"):
                asyncio.get_running_loop()
            super().shutdown()

    real_import = importlib.import_module

    def import_boundary(name: str, package: str | None = None) -> Any:
        if name == "fourgoats_assistant.observability._adapters.langfuse":
            assert enabled, "Disabled tracing must not load its adapter"
            return SimpleNamespace(LangfuseBackend=Backend)
        assert not name.startswith(("langfuse", "opentelemetry"))
        return real_import(name, package)

    monkeypatch.setattr(telemetry, "importlib", SimpleNamespace(import_module=import_boundary))
    environment_before = dict(os.environ)
    settings = Settings(explicit_environment) if explicit_environment is not None else None
    application = api.create_app(settings)
    with TestClient(application) as client:
        assert client.get("/health/live").json() == {"status": "ok"}
        assert application.docs_url == ("/docs" if expected_environment == "local" else None)
        observer = application.state.telemetry
        if enabled:
            assert observer.status == "ready"
            assert len(configurations) == 1
            config = configurations[0]
            assert config.environment == expected_environment
            assert config.public_key == values["LANGFUSE_PUBLIC_KEY"]
            assert config.secret_key == values["LANGFUSE_SECRET_KEY"]
            assert config.base_url == "https://example.invalid"
            assert config.server_version == "4.83.0"
            assert config.sample_rate == 0.25
            assert config.capture_content is True
            assert config.release == "http-regression"
            assert observer.backend.shutdowns == 0
        else:
            assert observer.status == "disabled"
            assert observer.backend is None
            assert configurations == []
    if enabled:
        assert observer.backend.shutdowns == 1
    assert dict(os.environ) == environment_before


@pytest.mark.http
@pytest.mark.parametrize(
    ("name", "value", "status"),
    [
        ("LANGFUSE_SAMPLE_RATE", "nan", "invalid_sample_rate"),
        ("LANGFUSE_BASE_URL", "https://example.invalid/private", "invalid_base_url"),
        ("FOURGOATS_APP_RELEASE", "PRIVATE RELEASE", "invalid_deployment_metadata"),
        ("LANGFUSE_SECRET_KEY", "", "missing_project_configuration"),
    ],
)
def test_http_environment_override_preserves_sanitized_configuration_failures(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str, status: str
) -> None:
    values = {
        "FOURGOATS_TRACING_ENABLED": "true",
        "FOURGOATS_ENVIRONMENT": "local",
        "LANGFUSE_PUBLIC_KEY": "HTTP_TEST_PUBLIC",
        "LANGFUSE_SECRET_KEY": "HTTP_TEST_SECRET",
        "LANGFUSE_BASE_URL": "https://example.invalid",
        "LANGFUSE_SERVER_VERSION": "4.83.0",
        "LANGFUSE_SAMPLE_RATE": "1",
        "FOURGOATS_TRACE_CONTENT": "false",
        "FOURGOATS_APP_RELEASE": "http-regression",
    }
    for key, setting in (values | {name: value}).items():
        monkeypatch.setenv(key, setting)

    def forbidden_import(*args: object, **kwargs: object) -> Any:
        pytest.fail("Invalid configuration must not initialize the tracing adapter")

    monkeypatch.setattr(telemetry, "importlib", SimpleNamespace(import_module=forbidden_import))
    application = api.create_app(Settings(Environment.PRODUCTION))
    with TestClient(application) as client:
        assert client.get("/health/live").status_code == 200
        assert application.state.telemetry.backend is None
        assert application.state.telemetry.status == status


@pytest.mark.http
@pytest.mark.parametrize("cleanup_failure", [False, True])
def test_cancelled_startup_closes_observer_created_after_cancellation(
    monkeypatch: pytest.MonkeyPatch, cleanup_failure: bool
) -> None:
    started, release, closed = Event(), Event(), Event()
    observers: list[Telemetry] = []

    class Backend(BackendDouble):
        def shutdown(self) -> None:
            closed.set()
            super().shutdown()

    backend = Backend("shutdown" if cleanup_failure else "")

    def create(**kwargs: object) -> Telemetry:
        started.set()
        assert release.wait(2)
        observer = Telemetry(backend=backend)
        observers.append(observer)
        return observer

    monkeypatch.setattr(api, "create_telemetry", create)
    application = api.create_app(Settings(Environment.TEST))

    async def cancel_startup() -> None:
        lifespan = application.router.lifespan_context(application)
        startup = asyncio.create_task(lifespan.__aenter__())
        try:
            assert await asyncio.to_thread(started.wait, 2)
            startup.cancel()
            with pytest.raises(asyncio.CancelledError):
                await startup
            release.set()
            assert await asyncio.to_thread(closed.wait, 2)
        finally:
            release.set()

    asyncio.run(cancel_startup())
    assert len(observers) == backend.shutdowns == 1
