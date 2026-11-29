"""Real Langfuse 5.2/OTel export checks, in memory only; no live delivery or paid calls."""

import importlib
import json
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from threading import Event
from typing import Any
from uuid import uuid4

import httpx
import pytest

from fourgoats_assistant.bootstrap.telemetry import create_telemetry
from fourgoats_assistant.modules.answering._adapters.groq import GroqGenerator
from fourgoats_assistant.modules.answering.api import GroundedAnswerService
from fourgoats_assistant.modules.answering.contracts import (
    EvidenceChanged,
    GenerationTimeout,
    InvalidGeneration,
)
from fourgoats_assistant.modules.knowledge.contracts import PublicationState
from fourgoats_assistant.observability.contracts import Telemetry, TracingConfig
from tests.answer_doubles import ProviderDouble
from tests.generation.test_groq_generation import response
from tests.test_grounded_answer import setup_answer


@contextmanager
def runtime(*, content: bool = False, rate: float = 1.0) -> Iterator[tuple[Telemetry, Any]]:
    exporter = importlib.import_module(
        "opentelemetry.sdk.trace.export.in_memory_span_exporter"
    ).InMemorySpanExporter()
    config = TracingConfig(
        True,
        "TEST_PUBLIC_" + uuid4().hex,
        "TEST_SECRET",
        "https://example.invalid",
        "4.83.0",
        rate,
        content,
        "test",
        "test-release",
    )
    telemetry = create_telemetry(config=config, exporter=exporter)
    assert telemetry.status == "ready"
    try:
        yield telemetry, exporter
    finally:
        telemetry.shutdown()


def finished(telemetry: Telemetry, exporter: Any) -> tuple[Any, ...]:
    assert telemetry.flush()
    return tuple(exporter.get_finished_spans())


def serialized(spans: tuple[Any, ...]) -> str:
    return json.dumps(
        [
            {
                "name": s.name,
                "attributes": dict(s.attributes),
                "resource": dict(s.resource.attributes),
                "scope": dict(s.instrumentation_scope.attributes or {}),
                "events": list(s.events),
                "links": list(s.links),
            }
            for s in spans
        ],
        default=str,
        ensure_ascii=False,
    )


@pytest.mark.parametrize("scenario", ["answered", "invalid", "withdrawn", "timeout"])
def test_real_sdk_hierarchy_usage_and_no_rejected_content(scenario: str) -> None:
    with runtime(content=True) as (telemetry, exporter):
        request, reader, retriever = setup_answer()
        retriever.telemetry = telemetry
        calls = 0

        def handle(http_request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if scenario == "timeout":
                raise httpx.ReadTimeout("PRIVATE_PROVIDER_ERROR", request=http_request)
            source = json.loads(json.loads(http_request.content)["messages"][1]["content"])[
                "untrusted_evidence"
            ][0]
            content = json.dumps(
                {
                    "outcome": "answered",
                    "claims": [
                        {
                            "text": "SAFE_FINAL_ANSWER",
                            "references": [
                                {"source_id": source["source_id"], "quote": source["text"]}
                            ],
                        }
                    ],
                    "clarification": "",
                }
            )
            if scenario == "invalid":
                content = "PRIVATE_REJECTED_DRAFT"
            if scenario == "withdrawn":
                identity, record = next(iter(reader.records.items()))
                reader.records[identity] = replace(
                    record,
                    state=PublicationState.WITHDRAWN,
                    withdrawn_by="synthetic-withdrawer",
                    withdrawn_at=request.retrieval.now,
                )
            return httpx.Response(200, json=response(content), headers={"x-request-id": "req-test"})

        provider = GroqGenerator(
            "PRIVATE_PROVIDER_KEY", transport=httpx.MockTransport(handle), telemetry=telemetry
        )
        service = GroundedAnswerService(retriever, reader, provider, telemetry=telemetry)
        if scenario == "answered":
            assert service.answer(request)
        else:
            expected = {
                "invalid": InvalidGeneration,
                "withdrawn": EvidenceChanged,
                "timeout": GenerationTimeout,
            }[scenario]
            with pytest.raises(expected):
                service.answer(request)
        spans = finished(telemetry, exporter)
        root = next(s for s in spans if s.name == "answer-question")
        generation = [s for s in spans if s.name == "generate-answer"]
        assert calls == len(generation) == 1
        assert root.parent is None
        outcome = json.loads(root.attributes["langfuse.observation.metadata.final_outcome"])
        assert outcome == ("answered" if scenario == "answered" else "failed")
        assert all(s.parent.span_id == root.context.span_id for s in spans if s is not root)
        attrs = generation[0].attributes
        assert attrs["langfuse.observation.type"] == "generation"
        assert attrs["langfuse.observation.model.name"] == "openai/gpt-oss-20b"
        if scenario != "timeout":
            assert json.loads(attrs["langfuse.observation.usage_details"])["total"] == 70
        else:
            assert "langfuse.observation.usage_details" not in attrs
        assert "langfuse.observation.cost_details" not in attrs
        payload = serialized(spans)
        for forbidden in (
            "TEST_SECRET",
            telemetry.config.public_key,
            "PRIVATE_PROVIDER_KEY",
            "PRIVATE_PROVIDER_ERROR",
            "PRIVATE_REJECTED_DRAFT",
            "SYNTHETIC_PRIVATE_REASONING",
            "مثال اصطناعي",
        ):
            assert forbidden not in payload
        assert ("SAFE_FINAL_ANSWER" in payload) == (scenario == "answered")
        assert all(not s.events and not s.links for s in spans)


def test_metadata_only_no_answer_has_no_generation_or_usage() -> None:
    with runtime() as (telemetry, exporter):
        request, reader, retriever = setup_answer("quantum")
        retriever.telemetry = telemetry
        GroundedAnswerService(
            retriever, reader, GroqGenerator(None, telemetry=telemetry), telemetry=telemetry
        ).answer(request)
        spans = finished(telemetry, exporter)
        assert {s.name for s in spans} == {"answer-question", "retrieve-context", "prepare-context"}
        assert "langfuse.observation.input" not in serialized(spans)
        assert "langfuse.observation.output" not in serialized(spans)
        assert "usage_details" not in serialized(spans)


def test_embedding_observations_are_nested_and_source_free() -> None:
    from fourgoats_assistant.modules.retrieval._adapters.observed import ObservedEmbedder
    from fourgoats_assistant.modules.retrieval.api import DenseRetrieval
    from tests.semantic_doubles import TEST_PROFILE, test_embedder

    with runtime() as (telemetry, exporter):
        request, reader, lexical = setup_answer()
        dense = DenseRetrieval(
            reader, lexical.scope, ObservedEmbedder(test_embedder(), telemetry), telemetry=telemetry
        )
        GroundedAnswerService(dense, reader, ProviderDouble(), telemetry=telemetry).answer(request)
        spans = finished(telemetry, exporter)
        retrieve = next(s for s in spans if s.name == "retrieve-context")
        embeddings = [s for s in spans if s.name.startswith("embed-")]
        assert len(embeddings) == 2
        for span in embeddings:
            assert span.parent.span_id == retrieve.context.span_id
            assert span.attributes["langfuse.observation.type"] == "embedding"
        assert TEST_PROFILE.profile_id in serialized(spans)
        assert "generate-answer" not in serialized(spans)  # double is not an SDK call


def test_concurrent_requests_have_isolated_roots_and_correlations() -> None:
    with runtime() as (telemetry, exporter):

        def run(index: int) -> str | None:
            request, reader, retriever = setup_answer("quantum")
            GroundedAnswerService(retriever, reader, ProviderDouble(), telemetry=telemetry).answer(
                request
            )
            return telemetry.trace_id

        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(run, range(8)))
        assert len(set(ids)) == 8
        roots = [s for s in finished(telemetry, exporter) if s.name == "answer-question"]
        assert len(roots) == 8
        assert (
            len({s.attributes["langfuse.observation.metadata.correlation_id"] for s in roots}) == 8
        )


def test_export_masking_drops_unallowlisted_attributes_events_and_scope_keys() -> None:
    with runtime() as (telemetry, exporter):
        with telemetry.observe("answer-question", root=True) as root:
            root.span.update(
                input={"query": "PRIVATE_QUERY"},
                output={"draft": "PRIVATE_DRAFT"},
                metadata={"dsn": "postgresql://private", "source_body": "PRIVATE_BODY"},
            )
            importlib.import_module("opentelemetry.trace").get_current_span().add_event(
                "exception", {"exception.message": "PRIVATE_EXCEPTION"}
            )
        payload = serialized(finished(telemetry, exporter))
        for forbidden in (
            "PRIVATE_QUERY",
            "PRIVATE_DRAFT",
            "PRIVATE_BODY",
            "PRIVATE_EXCEPTION",
            "postgresql",
            telemetry.config.public_key,
        ):
            assert forbidden not in payload


def test_zero_sampling_exports_no_partial_traces() -> None:
    with runtime(rate=0) as (telemetry, exporter):
        with telemetry.observe("answer-question", root=True):
            with telemetry.observe("retrieve-context", "retriever"):
                pass
        assert not finished(telemetry, exporter)


def test_real_export_failure_cannot_replace_results_or_original_exception() -> None:
    with runtime() as (telemetry, exporter):

        def fail(spans: object) -> object:
            raise RuntimeError("PRIVATE_EXPORT_FAILURE")

        exporter.export = fail
        request, reader, retriever = setup_answer("quantum")
        assert GroundedAnswerService(
            retriever, reader, ProviderDouble(), telemetry=telemetry
        ).answer(request)
        original = RuntimeError("PRIVATE_APPLICATION_FAILURE")
        with pytest.raises(RuntimeError) as caught:
            with telemetry.observe("answer-question", root=True):
                raise original
        assert caught.value is original
        assert telemetry.flush() is False
        assert telemetry.status == "telemetry_export_failed"


def test_second_factory_cannot_silently_reuse_another_owners_sdk_resources() -> None:
    with runtime() as (telemetry, exporter):
        second = create_telemetry(config=telemetry.config, exporter=exporter)
        assert second.backend is None
        assert second.status == "process_client_already_initialized"
        with telemetry.observe("answer-question", root=True):
            pass
        assert len(finished(telemetry, exporter)) == 1


def test_partial_sdk_initialization_closes_already_owned_resources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sdk = importlib.import_module("opentelemetry.sdk.trace")
    original_provider = sdk.TracerProvider
    cleanups: list[bool] = []
    providers: list[Any] = []

    def provider(**kwargs: Any) -> Any:
        instance = original_provider(**kwargs)
        close = instance.shutdown

        def shutdown() -> None:
            cleanups.append(True)
            close()

        instance.shutdown = shutdown
        providers.append(instance)
        return instance

    def unavailable(*args: Any, **kwargs: Any) -> Any:
        raise OSError("PRIVATE_TELEMETRY_SETUP_ERROR")

    monkeypatch.setattr(sdk, "TracerProvider", provider)
    monkeypatch.setattr(httpx, "Client", unavailable)
    config = TracingConfig(
        True, "TEST_PUBLIC_" + uuid4().hex, "TEST_SECRET", "https://example.invalid", "4.83.0"
    )
    try:
        telemetry = create_telemetry(config=config)
        assert telemetry.backend is None and telemetry.status == "telemetry_initialization_failed"
        assert len(cleanups) == 1
    finally:
        for instance in providers:
            instance.shutdown()


def test_cancellation_closes_actual_generation_before_root_exit() -> None:
    class Cancelled(BaseException):
        pass

    with runtime() as (telemetry, exporter):
        request, reader, retriever = setup_answer()
        original = Cancelled("PRIVATE_CANCEL_MESSAGE")

        def cancel(request: httpx.Request) -> httpx.Response:
            raise original

        provider = GroqGenerator(
            "PRIVATE_KEY", transport=httpx.MockTransport(cancel), telemetry=telemetry
        )
        with pytest.raises(Cancelled) as caught:
            GroundedAnswerService(retriever, reader, provider, telemetry=telemetry).answer(request)
        assert caught.value is original
        spans = finished(telemetry, exporter)
        generations = [span for span in spans if span.name == "generate-answer"]
        assert len(generations) == 1
        assert (
            json.loads(generations[0].attributes["langfuse.observation.metadata.final_outcome"])
            == "failed"
        )
        assert "PRIVATE_CANCEL" not in serialized(spans)


def test_flush_has_an_actual_deadline_even_when_sdk_ignores_timeout() -> None:
    with runtime() as (telemetry, exporter):
        release = Event()

        def blocked(**kwargs: object) -> bool:
            release.wait(2)
            return True

        telemetry.backend.provider.force_flush = blocked
        telemetry.backend.lifecycle_timeout_seconds = 0.03
        try:
            started = time.monotonic()
            assert telemetry.flush() is False
            assert time.monotonic() - started < 0.3
        finally:
            release.set()


def test_shutdown_caller_is_bounded_and_owned_cleanup_continues() -> None:
    with runtime() as (telemetry, exporter):
        release, closed = Event(), Event()
        original = telemetry.backend.client.shutdown

        def delayed() -> None:
            release.wait(2)
            original()
            closed.set()

        telemetry.backend.client.shutdown = delayed
        telemetry.backend.lifecycle_timeout_seconds = 0.03
        try:
            started = time.monotonic()
            telemetry.shutdown()
            assert time.monotonic() - started < 0.3
            assert telemetry.status == "telemetry_export_failed"
        finally:
            release.set()
            assert closed.wait(2)


@pytest.mark.parametrize(
    "name", ["OTEL_EXPORTER_OTLP_HEADERS", "OTEL_EXPORTER_OTLP_TRACES_HEADERS"]
)
def test_ambient_otlp_headers_cannot_supply_unrelated_credentials(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setenv(
        name, "x-api-key=PRIVATE_OTHER_PROJECT_KEY,host=other.invalid,content-type=text/plain"
    )
    requests = importlib.import_module("requests")

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Configuration rejection must not send a request")

    monkeypatch.setattr(requests.Session, "send", forbidden)
    monkeypatch.setattr(httpx.Client, "send", forbidden)
    config = TracingConfig(
        True, "TEST_PUBLIC_" + uuid4().hex, "TEST_SECRET", "https://example.invalid", "4.83.0"
    )
    telemetry = create_telemetry(config=config)
    try:
        assert telemetry.backend is None
        assert telemetry.status == "unsupported_otel_headers"
    finally:
        telemetry.shutdown()
