"""Explicit tracing configuration loading and owned optional-client construction."""

import hashlib
import importlib
import os
from dataclasses import replace
from threading import Lock
from typing import Any

from fourgoats_assistant.bootstrap.paths import PROJECT_ROOT
from fourgoats_assistant.observability.contracts import (
    Telemetry,
    TracingConfig,
    TracingConfigurationError,
)


def project_tracing_values(*, project_env: bool = False) -> dict[str, str]:
    """Read only this project's allowlisted configuration, never another project's keys."""
    names = {
        "FOURGOATS_TRACING_ENABLED",
        "FOURGOATS_PROMPT_SOURCE",
        "FOURGOATS_PROMPT_NAME",
        "FOURGOATS_PROMPT_LABEL",
        "FOURGOATS_PROMPT_VERSION",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "LANGFUSE_BASE_URL",
        "LANGFUSE_SERVER_VERSION",
        "LANGFUSE_SAMPLE_RATE",
        "FOURGOATS_TRACE_CONTENT",
        "FOURGOATS_ENVIRONMENT",
        "FOURGOATS_APP_RELEASE",
    }
    values: dict[str, str] = {}
    if project_env:
        path = PROJECT_ROOT / ".env"
        if path.exists():
            if path.stat().st_size > 64_000:
                raise TracingConfigurationError("invalid_project_environment")
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                name, sep, value = line.strip().partition("=")
                if sep and name in names:
                    values[name] = value.strip().strip("\"'")
    values.update({name: os.environ[name] for name in names if name in os.environ})
    return values


_CLAIMED_PROJECTS: set[bytes] = set()


_PROJECT_LOCK = Lock()


def create_telemetry(
    *,
    project_env: bool = False,
    config: TracingConfig | None = None,
    exporter: Any = None,
    environment: str | None = None,
    prompt_management: bool = False,
) -> Telemetry:
    """Validate tracing settings, with an optional owning application's environment."""
    try:
        if config is not None:
            # Explicitly injected configuration uses the same compatibility validation.
            values = {
                "FOURGOATS_TRACING_ENABLED": str(config.enabled).lower(),
                "LANGFUSE_PUBLIC_KEY": config.public_key,
                "LANGFUSE_SECRET_KEY": config.secret_key,
                "LANGFUSE_BASE_URL": config.base_url,
                "LANGFUSE_SERVER_VERSION": config.server_version,
                "LANGFUSE_SAMPLE_RATE": str(config.sample_rate),
                "FOURGOATS_TRACE_CONTENT": str(config.capture_content).lower(),
                "FOURGOATS_ENVIRONMENT": config.environment,
                "FOURGOATS_APP_RELEASE": config.release,
            }
        else:
            values = project_tracing_values(project_env=project_env)
        if environment is not None:
            values["FOURGOATS_ENVIRONMENT"] = environment
        config = TracingConfig.from_mapping(values)
        tracing_enabled = config.enabled
        if prompt_management and not tracing_enabled:
            # Validate project credentials/server through the existing single validator.
            config = replace(
                TracingConfig.from_mapping(values | {"FOURGOATS_TRACING_ENABLED": "true"}),
                enabled=False,
            )
        if not config.enabled and not prompt_management:
            return Telemetry(config)
        if (
            config.enabled
            and exporter is None
            and any(
                os.environ.get(name)
                for name in ("OTEL_EXPORTER_OTLP_HEADERS", "OTEL_EXPORTER_OTLP_TRACES_HEADERS")
            )
        ):
            # The pinned exporter merges ambient headers even with explicit project headers.
            raise TracingConfigurationError("unsupported_otel_headers")
        queue_size = os.environ.get("OTEL_BSP_MAX_QUEUE_SIZE", "2048")
        if not queue_size.isdecimal() or not 64 <= int(queue_size) <= 4096:
            raise TracingConfigurationError("unsupported_otel_queue_bound")
        # SDK 5.2 caches resources by public key, including after shutdown. Never
        # silently reuse a previous owner's provider, masking or closed transport.
        project = hashlib.sha256(config.public_key.encode()).digest()
        with _PROJECT_LOCK:
            if project in _CLAIMED_PROJECTS:
                return Telemetry(status="process_client_already_initialized")
            _CLAIMED_PROJECTS.add(project)
        backend = importlib.import_module(
            "fourgoats_assistant.observability._adapters.langfuse"
        ).LangfuseBackend(config, exporter)
        return Telemetry(config, backend, status="ready")
    except TracingConfigurationError as error:
        return Telemetry(status=error.category)
    except Exception:
        return Telemetry(status="telemetry_initialization_failed")
