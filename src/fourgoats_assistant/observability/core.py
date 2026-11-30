"""Optional, fail-open observation boundary. Importing this module loads no SDK."""

import math
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from time import perf_counter
from typing import Any
from uuid import uuid4

from fourgoats_assistant.observability.configuration import TracingConfig as TracingConfig
from fourgoats_assistant.observability.configuration import (
    TracingConfigurationError as TracingConfigurationError,
)
from fourgoats_assistant.observability.policy import ERRORS as ERRORS
from fourgoats_assistant.observability.policy import METADATA as METADATA
from fourgoats_assistant.observability.policy import OPERATIONS as OPERATIONS
from fourgoats_assistant.observability.policy import Kind as Kind
from fourgoats_assistant.observability.policy import Scalar as Scalar
from fourgoats_assistant.observability.policy import clean_identifier as clean_identifier
from fourgoats_assistant.observability.policy import sanitize_text as sanitize_text
from fourgoats_assistant.observability.views import DeliveredAnswerView, GenerationMetadataView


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

    def prompt(
        self, *, name: str, version: int | None, digest: str, source: str, fallback: bool
    ) -> None:
        self.annotate(
            prompt_name=name,
            prompt_numeric_version=version,
            prompt_hash=digest,
            prompt_source=source,
            prompt_fallback=fallback,
        )
        if self.span is not None and source == "langfuse" and version is not None:
            try:
                self.owner.backend.link_prompt(self.span, name, version)
            except Exception:
                self.owner.status = "telemetry_failure"

    def generation(self, metadata: "GenerationMetadataView") -> None:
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

    def delivered(self, answer: "DeliveredAnswerView") -> None:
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
        config: TracingConfig = TracingConfig(),  # noqa: B008 - frozen captured default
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
        if self.backend is None or not self.config.enabled or name not in OPERATIONS:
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
