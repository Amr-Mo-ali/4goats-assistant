"""Lazy Langfuse v5/OTel adapter with SDK masking and a credential-free export envelope."""

import base64
import importlib
import importlib.metadata
import json
import logging
import math
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import Event, Lock, Thread
from typing import Any

from fourgoats_assistant.observability.configuration import TracingConfig
from fourgoats_assistant.observability.policy import (
    ERRORS,
    METADATA,
    OPERATIONS,
    Kind,
    Scalar,
    clean_identifier,
    sanitize_text,
)


class SafeTelemetryLog(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = "Telemetry SDK diagnostic; inspect the sanitized tracing status."
        record.args, record.exc_info, record.exc_text, record.stack_info = (), None, None, None
        return True


@dataclass
class LifecycleTask:
    completed: Event = field(default_factory=Event)
    success: bool = False


class ExportGuard:
    """Strip scope credentials, resources, events and links which SDK masking cannot edit."""

    def __init__(self, owner: "LangfuseBackend", delegate: Any) -> None:
        self.owner, self.delegate, self.failed = owner, delegate, False

    def export(self, spans: Sequence[Any]) -> Any:
        sdk = self.owner.trace_sdk
        safe = []
        if self.owner.stop_exports.is_set():
            self.failed = True
            return self.owner.export_api.SpanExportResult.FAILURE
        try:
            for span in spans:
                safe.append(
                    sdk.ReadableSpan(
                        name=span.name,
                        context=span.context,
                        parent=span.parent,
                        resource=self.owner.resource,
                        attributes=self.owner.attributes(span.attributes, span.name),
                        events=(),
                        links=(),
                        kind=span.kind,
                        status=self.owner.trace_api.Status(span.status.status_code),
                        start_time=span.start_time,
                        end_time=span.end_time,
                        instrumentation_scope=self.owner.scope_api.InstrumentationScope(
                            name=span.instrumentation_scope.name,
                            version=span.instrumentation_scope.version,
                            attributes={},
                        ),
                    )
                )
            result = self.delegate.export(tuple(safe))
            if result != self.owner.export_api.SpanExportResult.SUCCESS:
                self.failed = True
            return result
        except Exception:
            self.failed = True
            return self.owner.export_api.SpanExportResult.FAILURE

    def shutdown(self) -> None:
        try:
            self.delegate.shutdown()
        except Exception:
            self.failed = True

    def force_flush(self, timeout_millis: int = 5000) -> bool:
        try:
            return bool(self.delegate.force_flush(timeout_millis)) and not self.failed
        except Exception:
            self.failed = True
            return False


class LangfuseBackend:
    def __init__(self, config: TracingConfig, exporter: Any = None) -> None:
        if importlib.metadata.version("langfuse") != "5.2.0":
            raise ValueError("unsupported observability SDK version")
        self.config = config
        self.secrets: tuple[str, ...] = (config.public_key, config.secret_key)
        langfuse = importlib.import_module("langfuse")
        self.types = importlib.import_module("langfuse.types")
        self.context_api = importlib.import_module("opentelemetry.context")
        self.trace_api = importlib.import_module("opentelemetry.trace")
        self.trace_sdk = importlib.import_module("opentelemetry.sdk.trace")
        self.scope_api = importlib.import_module("opentelemetry.sdk.util.instrumentation")
        self.export_api = importlib.import_module("opentelemetry.sdk.trace.export")
        resources = importlib.import_module("opentelemetry.sdk.resources")
        sampling = importlib.import_module("opentelemetry.sdk.trace.sampling")
        for name in (
            "langfuse",
            "opentelemetry.exporter.otlp.proto.http.trace_exporter",
            "opentelemetry.sdk._shared_internal",
        ):
            logger = logging.getLogger(name)
            if not any(isinstance(item, SafeTelemetryLog) for item in logger.filters):
                logger.addFilter(SafeTelemetryLog())
        self.resource = resources.Resource(
            {
                "service.name": "fourgoats-assistant",
                "service.version": config.release,
                "deployment.environment.name": config.environment,
            }
        )
        self.provider: Any = None
        self.http: Any = None
        self.client: Any = None
        self.exporter: Any = None
        self.export_session: Any = None
        self._closed = False
        self._cleanup_failed = False
        self.stop_exports = Event()
        self.lifecycle_timeout_seconds = 5.0
        self._lifecycle_lock = Lock()
        self._flush_task: LifecycleTask | None = None
        try:
            self._initialize(config, exporter, langfuse, sampling)
        except Exception:
            self.shutdown()
            raise

    def _initialize(
        self, config: TracingConfig, exporter: Any, langfuse: Any, sampling: Any
    ) -> None:
        self.provider = self.trace_sdk.TracerProvider(
            resource=self.resource,
            sampler=sampling.ParentBased(sampling.TraceIdRatioBased(config.sample_rate)),
            shutdown_on_exit=False,
        )
        httpx = importlib.import_module("httpx")
        self.http = httpx.Client(timeout=5.0, trust_env=False, follow_redirects=False)
        if config.enabled and exporter is None:
            otlp = importlib.import_module("opentelemetry.exporter.otlp.proto.http.trace_exporter")
            transport = importlib.import_module("opentelemetry.exporter.otlp.proto.http")
            requests = importlib.import_module("requests")
            session = requests.Session()
            self.export_session = session
            session.trust_env = False
            session.max_redirects = 0
            authorization = base64.b64encode(
                (config.public_key + ":" + config.secret_key).encode()
            ).decode()
            exporter = otlp.OTLPSpanExporter(
                endpoint=config.base_url + "/api/public/otel/v1/traces",
                headers={
                    "Authorization": "Basic " + authorization,
                    "x-langfuse-ingestion-version": "4",
                    "x-langfuse-sdk-name": "python",
                    "x-langfuse-sdk-version": "5.2.0",
                },
                timeout=5.0,
                compression=transport.Compression.NoCompression,
                session=session,
                max_request_size=512_000,
            )
        self.exporter = ExportGuard(self, exporter) if config.enabled else None
        try:
            self.client = langfuse.Langfuse(
                public_key=config.public_key,
                secret_key=config.secret_key,
                base_url=config.base_url,
                environment=config.environment,
                release=config.release,
                tracing_enabled=config.enabled,
                debug=False,
                timeout=5,
                httpx_client=self.http,
                sample_rate=config.sample_rate,
                tracer_provider=self.provider,
                span_exporter=self.exporter,
                mask_otel_spans=self.mask,
                should_export_span=self.should_export,
                flush_at=64,
                flush_interval=2.0,
                media_upload_thread_count=1,
            )
        except Exception:
            self.shutdown()
            raise

    def link_prompt(self, span: Any, name: str, version: int) -> None:
        # The SDK only reads identity from this object. No label lookup or user data.
        model = importlib.import_module("langfuse.model")
        api = importlib.import_module("langfuse.api")
        reference = model.ChatPromptClient(
            api.Prompt_Chat(
                name=name, version=version, prompt=[], config={}, labels=[], tags=[], type="chat"
            )
        )
        span.update(prompt=reference)

    def exclude_secret(self, secret: str) -> None:
        self.secrets += (secret,)

    def scalar(self, value: object) -> Scalar | None:
        if type(value) is str:
            return clean_identifier(value, self.secrets)
        if type(value) in (int, bool) or (type(value) is float and math.isfinite(value)):
            return value  # type: ignore[return-value]
        return None

    def attributes(self, attributes: Any, name: str) -> dict[str, Any]:
        clean: dict[str, Any] = {}
        for key, value in (attributes or {}).items():
            prefix = "langfuse.observation.metadata."
            if key.startswith(prefix) and key[len(prefix) :] in METADATA:
                parsed = self.scalar(json.loads(value))
                if parsed is not None:
                    clean[key] = json.dumps(parsed)
            elif key == "langfuse.observation.type" and value in (
                "span",
                "retriever",
                "embedding",
                "generation",
            ):
                clean[key] = value
            elif key == "langfuse.observation.model.name" and type(value) is str:
                clean[key] = clean_identifier(value, self.secrets)
            elif key == "langfuse.observation.prompt.name" and name == "generate-answer":
                if type(value) is str:
                    clean[key] = clean_identifier(value, self.secrets)
            elif key == "langfuse.observation.prompt.version" and name == "generate-answer":
                if type(value) is int and value > 0:
                    clean[key] = value
            elif key == "langfuse.observation.usage_details":
                usage = json.loads(value)
                if isinstance(usage, dict):
                    known = {
                        k: v
                        for k, v in usage.items()
                        if k in ("input", "output", "total") and type(v) is int and v >= 0
                    }
                    if known:
                        clean[key] = json.dumps(known)
            elif key == "langfuse.environment":
                clean[key] = self.config.environment
            elif key == "langfuse.release":
                clean[key] = self.config.release
            elif key == "langfuse.internal.is_app_root":
                clean[key] = bool(value)
            elif key == "langfuse.observation.level" and value in ("DEFAULT", "ERROR"):
                clean[key] = value
            elif key == "langfuse.observation.status_message":
                clean[key] = value if value in ERRORS else "application_error"
            elif (
                key in ("langfuse.observation.input", "langfuse.observation.output")
                and self.config.capture_content
                and name == "answer-question"
            ):
                data = json.loads(value)
                field = "query" if key.endswith("input") else "answer"
                if isinstance(data, dict) and set(data) == {field} and type(data[field]) is str:
                    # Output is accepted only after the application's final source checks.
                    outcome = json.loads(attributes.get(prefix + "final_outcome", '""'))
                    if field == "query" or outcome in (
                        "answered",
                        "insufficient_evidence",
                        "clarification_required",
                    ):
                        clean[key] = json.dumps({field: sanitize_text(data[field], self.secrets)})
        return clean

    def mask(self, *, params: Any) -> Any:
        patches = {}
        for identifier, span in params.spans.items():
            allowed = self.attributes(span.attributes, span.name)
            patches[identifier] = self.types.OtelSpanPatch(
                delete_attributes=tuple(span.attributes), set_attributes=allowed
            )
        return self.types.MaskOtelSpansResult(span_patches=patches)

    def should_export(self, span: Any) -> bool:
        return bool(
            span.name in OPERATIONS
            and (span.attributes or {}).get("langfuse.observation.metadata.component")
            == '"fourgoats-assistant"'
        )

    @contextmanager
    def start(
        self, name: str, kind: Kind, metadata: dict[str, Any], *, root: bool
    ) -> Iterator[Any]:
        token = self.context_api.attach(self.context_api.Context()) if root else None
        try:
            with self.client.start_as_current_observation(
                name=name, as_type=kind, metadata=metadata
            ) as span:
                yield span
        finally:
            if token is not None:
                self.context_api.detach(token)

    def flush(self) -> bool:
        if self.provider is None:
            return True
        with self._lifecycle_lock:
            if self._flush_task is None or self._flush_task.completed.is_set():
                self._flush_task = self._start_task(
                    lambda: self.provider.force_flush(timeout_millis=5000)
                )
            task = self._flush_task
        return self._await_task(task)

    def _start_task(self, action: Callable[[], object]) -> LifecycleTask:
        task = LifecycleTask()

        def work() -> None:
            try:
                task.success = action() is not False
            except BaseException:
                # This worker runs telemetry code only, never application work.
                task.success = False
            finally:
                task.completed.set()

        Thread(target=work, name="fourgoats-telemetry-lifecycle", daemon=True).start()
        return task

    def _await_task(self, task: LifecycleTask) -> bool:
        # OTel 1.45 ignores its own force_flush timeout. Bound the caller ourselves.
        if not task.completed.wait(self.lifecycle_timeout_seconds):
            self.stop_exports.set()
            self._cleanup_failed = True
            if self.exporter is not None:
                self.exporter.failed = True
            return False
        return task.success and not (self.exporter is not None and self.exporter.failed)

    def shutdown(self) -> bool:
        # Independent cleanup attempts; no telemetry exception escapes this adapter.
        if self._closed:
            return not self._cleanup_failed
        self._closed = True
        return self._await_task(self._start_task(self._close_owned))

    def _close_owned(self) -> bool:
        # Public SDK shutdown unregisters its atexit hook before flushing. This runs
        # in an owned daemon worker so a broken exporter cannot hold process exit.
        actions: list[Callable[[], object]] = []
        if self.client is not None:
            actions.append(self.client.shutdown)
        if self.provider is not None:
            actions.append(self.provider.shutdown)
        if self.client is None and self.exporter is not None:
            actions.append(self.exporter.shutdown)
        if self.http is not None:
            actions.append(self.http.close)
        if self.export_session is not None:
            actions.append(self.export_session.close)
        for action in actions:
            try:
                result = action()
                if result is False:
                    self._cleanup_failed = True
            except Exception:
                self._cleanup_failed = True
        if self.exporter is not None and self.exporter.failed:
            self._cleanup_failed = True
        return not self._cleanup_failed
