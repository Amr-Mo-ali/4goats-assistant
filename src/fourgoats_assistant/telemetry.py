"""Optional, fail-open observation boundary. Importing this module loads no SDK."""

import hashlib
import importlib
import math
import os
import re
from collections.abc import Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import urlsplit
from uuid import uuid4

if TYPE_CHECKING:
    from fourgoats_assistant.answer_contracts import GenerationMetadata, GroundedAnswer

Kind = Literal["span", "retriever", "embedding", "generation"]
Scalar = str | int | float | bool
OPERATIONS = frozenset(
    {
        "answer-question",
        "retrieve-context",
        "prepare-context",
        "embed-query",
        "embed-passages",
        "generate-answer",
        "validate-evidence",
        "recheck-authority",
    }
)
METADATA = frozenset(
    {
        "component",
        "correlation_id",
        "environment",
        "release",
        "backend",
        "configuration_id",
        "embedding_profile_id",
        "embedding_revision",
        "scoped_revisions",
        "candidate_count",
        "selected_count",
        "ranking_round",
        "text_count",
        "formatted_tokens",
        "duration_ms",
        "final_outcome",
        "error_category",
        "phase",
        "configured_model",
        "returned_model",
        "provider",
        "provider_request_id",
        "system_fingerprint",
        "provider_latency_ms",
        "prompt_version",
        "schema_version",
        "cost_status",
    }
)
ERRORS = frozenset(
    {
        "InvalidAnswerInput",
        "ContextBudgetExceeded",
        "InvalidGeneration",
        "EvidenceChanged",
        "GenerationUnavailable",
        "MissingGenerationCredentials",
        "GenerationUnauthorized",
        "GenerationRateLimited",
        "GenerationTimeout",
        "GenerationContextRejected",
        "GenerationTruncated",
        "GenerationRefused",
        "GenerationProviderFailure",
        "InvalidRetrievalInput",
        "ChunkReadBudgetExceeded",
        "CatalogStorageError",
        "CatalogSchemaError",
        "InvalidStoredPublication",
        "InvalidStoredChunkSet",
        "UnsupportedStoredChunker",
        "EmbeddingRuntimeUnavailable",
        "EmbeddingModelUnavailable",
        "EmbeddingInferenceError",
        "EmbeddingTokenLimitExceeded",
        "EmbeddingBudgetExceeded",
        "InvalidEmbedding",
        "EmbeddingProfileMismatch",
        "LiveCallBudgetExceeded",
    }
)


class TracingConfigurationError(Exception):
    def __init__(self, category: str) -> None:
        self.category = category
        super().__init__("tracing configuration unavailable: " + category)


@dataclass(frozen=True, slots=True)
class TracingConfig:
    enabled: bool = False
    public_key: str = field(default="", repr=False)
    secret_key: str = field(default="", repr=False)
    base_url: str = field(default="", repr=False)
    server_version: str = ""
    sample_rate: float = 1.0
    capture_content: bool = False
    environment: str = "local"
    release: str = "0.1.0"

    @classmethod
    def from_mapping(cls, values: Mapping[str, str]) -> "TracingConfig":
        enabled = values.get("FOURGOATS_TRACING_ENABLED", "false").lower()
        if enabled in ("false", "0", ""):
            return cls()
        if enabled not in ("true", "1"):
            raise TracingConfigurationError("invalid_enabled_flag")
        public, secret, base = (
            values.get(name, "")
            for name in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL")
        )
        if not all((public, secret, base)):
            raise TracingConfigurationError("missing_project_configuration")
        url = urlsplit(base)
        if (
            url.username
            or url.password
            or url.query
            or url.fragment
            or url.path not in ("", "/")
            or not url.hostname
            or (
                url.scheme != "https"
                and not (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1"))
            )
        ):
            raise TracingConfigurationError("invalid_base_url")
        version = values.get("LANGFUSE_SERVER_VERSION", "")
        cloud = url.hostname in (
            "cloud.langfuse.com",
            "us.cloud.langfuse.com",
            "jp.cloud.langfuse.com",
            "hipaa.cloud.langfuse.com",
        )
        match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version)
        if not cloud and (match is None or tuple(map(int, match.groups())) < (4, 59, 0)):
            raise TracingConfigurationError("unconfirmed_or_incompatible_server")
        rate: float | None = None
        try:
            rate = float(values.get("LANGFUSE_SAMPLE_RATE", "1"))
        except ValueError:
            pass
        if rate is None or not math.isfinite(rate) or not 0 <= rate <= 1:
            raise TracingConfigurationError("invalid_sample_rate")
        content = values.get("FOURGOATS_TRACE_CONTENT", "false").lower()
        if content not in ("true", "false", "1", "0"):
            raise TracingConfigurationError("invalid_content_flag")
        environment = values.get("FOURGOATS_ENVIRONMENT", "local")
        release = values.get("FOURGOATS_APP_RELEASE", "0.1.0")
        if (
            environment not in ("local", "test", "production")
            or re.fullmatch(r"[A-Za-z0-9._-]{1,80}", release) is None
        ):
            raise TracingConfigurationError("invalid_deployment_metadata")
        if any(
            len(value) > 512 or any(char.isspace() for char in value) for value in (public, secret)
        ):
            raise TracingConfigurationError("invalid_project_credentials")
        return cls(
            True,
            public,
            secret,
            base.rstrip("/"),
            version,
            rate,
            content in ("true", "1"),
            environment,
            release,
        )


def project_tracing_values(*, project_env: bool = False) -> dict[str, str]:
    """Read only this project's allowlisted configuration, never another project's keys."""
    names = {
        "FOURGOATS_TRACING_ENABLED",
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
        path = Path(__file__).resolve().parents[2] / ".env"
        if path.exists():
            if path.stat().st_size > 64_000:
                raise TracingConfigurationError("invalid_project_environment")
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                name, sep, value = line.strip().partition("=")
                if sep and name in names:
                    values[name] = value.strip().strip("\"'")
    values.update({name: os.environ[name] for name in names if name in os.environ})
    return values


def sanitize_text(text: str, secrets: tuple[str, ...] = ()) -> str:
    text = text[:8000]
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[redacted]")
    patterns = (
        r"(?:https?|postgres(?:ql)?|redis)://\S+",
        r"\b(?:sk-lf-|pk-lf-|gsk_)[A-Za-z0-9_-]+",
        r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",
        r"\b\+?\d[\d ()-]{7,}\d\b",
        r"(?i)(?:api[_ -]?key|secret|password|authorization)\s*[:=]\s*\S+",
    )
    for pattern in patterns:
        text = re.sub(pattern, "[redacted]", text)
    return text[:2000]


class Observation:
    def __init__(
        self,
        owner: "Telemetry",
        span: Any = None,
        manager: AbstractContextManager[Any] | None = None,
    ) -> None:
        self.owner, self.span, self.manager = owner, span, manager
        self.started = perf_counter()
        self.closed = False

    def annotate(self, **attributes: Scalar | None) -> None:
        values = {
            key: self.owner.clean(value)
            for key, value in attributes.items()
            if key in METADATA and value is not None
        }
        values = {key: value for key, value in values.items() if value is not None}
        if self.span is not None and values:
            try:
                self.span.update(metadata=values)
            except Exception:
                self.owner.status = "telemetry_failure"

    def model(self, model: str, usage: dict[str, int] | None = None) -> None:
        if self.span is not None:
            try:
                self.span.update(
                    model=self.owner.clean(model), **({"usage_details": usage} if usage else {})
                )
            except Exception:
                self.owner.status = "telemetry_failure"

    def generation(self, metadata: "GenerationMetadata") -> None:
        self.annotate(
            provider="groq",
            configured_model=metadata.configured_model,
            returned_model=metadata.returned_model,
            provider_request_id=metadata.request_id,
            system_fingerprint=metadata.system_fingerprint,
            provider_latency_ms=metadata.latency_seconds * 1000,
            prompt_version=metadata.prompt_version,
            schema_version=metadata.schema_version,
            cost_status="unknown",
        )
        usage = {
            key: value
            for key, value in (
                ("input", metadata.prompt_tokens),
                ("output", metadata.completion_tokens),
                ("total", metadata.total_tokens),
            )
            if value is not None
        }
        self.model(metadata.returned_model or metadata.configured_model, usage)

    def error(self, error: BaseException) -> None:
        category = type(error).__name__ if type(error).__name__ in ERRORS else "application_error"
        self.annotate(error_category=category, final_outcome="failed")
        if self.span is not None:
            try:
                self.span.update(level="ERROR", status_message=category)
            except Exception:
                self.owner.status = "telemetry_failure"

    def query(self, text: str) -> None:
        if self.span is not None and self.owner.config.capture_content:
            try:
                self.span.update(input={"query": sanitize_text(text, self.owner.secrets)})
            except Exception:
                self.owner.status = "telemetry_failure"

    def delivered(self, answer: "GroundedAnswer") -> None:
        self.annotate(
            final_outcome=answer.response.outcome.value, selected_count=len(answer.evidence.sources)
        )
        if self.span is not None and self.owner.config.capture_content:
            text = (
                "\n".join(claim.text for claim in answer.response.claims)
                or answer.response.clarification
            )
            excerpts = [source.passage.chunk.text for source in answer.evidence.sources]
            excerpts += [
                reference.quote
                for claim in answer.response.claims
                for reference in claim.references
            ]
            for excerpt in sorted(excerpts, key=len, reverse=True):
                text = text.replace(excerpt, "[source excerpt omitted]")
            try:
                self.span.update(output={"answer": sanitize_text(text, self.owner.secrets)})
            except Exception:
                self.owner.status = "telemetry_failure"

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.annotate(duration_ms=(perf_counter() - self.started) * 1000)
        if self.manager is not None:
            try:
                # Never send application exceptions through the SDK context manager:
                # its automatic OTel exception events can contain raw provider data.
                self.manager.__exit__(None, None, None)
            except Exception:
                self.owner.status = "telemetry_failure"


class Telemetry:
    def __init__(
        self,
        config: TracingConfig = TracingConfig(),
        backend: Any = None,
        *,
        status: str = "disabled",
    ) -> None:
        self.config, self.backend, self.status = config, backend, status
        self.secrets = tuple(value for value in (config.public_key, config.secret_key) if value)
        self._current: ContextVar[Observation | None] = ContextVar(
            "fourgoats_observation", default=None
        )
        self._trace_id: ContextVar[str | None] = ContextVar("fourgoats_trace_id", default=None)
        self._closed = False

    @property
    def trace_id(self) -> str | None:
        return self._trace_id.get()

    def clean(self, value: Scalar) -> Scalar | None:
        if type(value) is str:
            return clean_identifier(value, self.secrets)
        if type(value) in (int, bool) or (type(value) is float and math.isfinite(value)):
            return value
        return None

    def exclude_secret(self, secret: str | None) -> None:
        if self.backend is None:
            return
        if secret and secret not in self.secrets:
            self.secrets += (secret,)
            if self.backend is not None:
                try:
                    self.backend.exclude_secret(secret)
                except Exception:
                    self.status = "telemetry_failure"

    def begin(
        self, name: str, kind: Kind = "span", *, root: bool = False, **metadata: Scalar | None
    ) -> Observation:
        operation = Observation(self)
        if self.backend is None or name not in OPERATIONS:
            return operation
        try:
            initial = {
                key: self.clean(value)
                for key, value in metadata.items()
                if key in METADATA and value is not None
            }
            initial.update(component="fourgoats-assistant")
            if root:
                initial.update(correlation_id=uuid4().hex)
            manager = self.backend.start(name, kind, initial, root=root)
            span = manager.__enter__()
            operation = Observation(self, span, manager)
            if root:
                self._trace_id.set(span.trace_id)
        except Exception:
            self.status = "telemetry_failure"
        return operation

    @contextmanager
    def observe(
        self, name: str, kind: Kind = "span", *, root: bool = False, **metadata: Scalar | None
    ) -> Iterator[Observation]:
        if root:
            self._trace_id.set(None)
        operation = self.begin(name, kind, root=root, **metadata)
        token = self._current.set(operation)
        try:
            yield operation
        except BaseException as error:
            operation.error(error)
            raise
        finally:
            operation.close()
            self._current.reset(token)

    def annotate_current(self, **metadata: Scalar | None) -> None:
        operation = self._current.get()
        if operation is not None:
            operation.annotate(**metadata)

    def flush(self) -> bool:
        if self.backend is None:
            return True
        try:
            result = bool(self.backend.flush())
            if not result:
                self.status = "telemetry_export_failed"
            return result
        except Exception:
            self.status = "telemetry_failure"
            return False

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.backend is not None:
            try:
                result = self.backend.shutdown()
                if result is False:
                    self.status = "telemetry_export_failed"
            except Exception:
                self.status = "telemetry_failure"


NO_TELEMETRY = Telemetry()
_CLAIMED_PROJECTS: set[bytes] = set()
_PROJECT_LOCK = Lock()


def create_telemetry(
    *,
    project_env: bool = False,
    config: TracingConfig | None = None,
    exporter: Any = None,
    environment: str | None = None,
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
        if not config.enabled:
            return Telemetry(config)
        if exporter is None and any(
            os.environ.get(name)
            for name in ("OTEL_EXPORTER_OTLP_HEADERS", "OTEL_EXPORTER_OTLP_TRACES_HEADERS")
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
        backend = importlib.import_module("fourgoats_assistant.langfuse_tracing").LangfuseBackend(
            config, exporter
        )
        return Telemetry(config, backend, status="ready")
    except TracingConfigurationError as error:
        return Telemetry(status=error.category)
    except Exception:
        return Telemetry(status="telemetry_initialization_failed")


def clean_identifier(value: str, secrets: tuple[str, ...]) -> str:
    if (
        len(value) > 256
        or "://" in value
        or any(secret in value for secret in secrets if secret)
        or re.fullmatch(r"[A-Za-z0-9_.:/-]{1,256}", value) is None
    ):
        return "redacted"
    return value
