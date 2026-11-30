"""Installed Langfuse/Groq SDKs with only mock transports and in-memory exports."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Any
from uuid import uuid4

import httpx
import pytest
from langfuse.api import Prompt_Chat
from langfuse.model import ChatPromptClient

from fourgoats_assistant.bootstrap.prompts import PromptConfig, compose_prompts
from fourgoats_assistant.bootstrap.telemetry import create_telemetry
from fourgoats_assistant.modules.answering._adapters.groq import GroqGenerator
from fourgoats_assistant.modules.answering._adapters.langfuse_prompts import LangfusePromptProvider
from fourgoats_assistant.modules.answering.api import BundledPromptProvider, GroundedAnswerService
from fourgoats_assistant.modules.answering.contracts import PromptUnavailable
from fourgoats_assistant.modules.knowledge.contracts import PublicationState
from fourgoats_assistant.observability.contracts import TracingConfig
from tests.generation.test_groq_generation import response
from tests.observability.test_langfuse_tracing import finished, runtime, serialized
from tests.test_grounded_answer import setup_answer


def remote(version: int = 7, *, user: str = "{{request_json}}") -> ChatPromptClient:
    baseline = BundledPromptProvider().resolve()
    return ChatPromptClient(
        Prompt_Chat(
            name="4goats/grounded-answer",
            version=version,
            type="chat",
            labels=["staging"],
            tags=[],
            config={"model": "FORBIDDEN", "endpoint": "https://unrelated.invalid"},
            prompt=[
                {"role": "system", "content": baseline.messages[0].content},
                {"role": "user", "content": user},
            ],
        )
    )


class Client:
    def __init__(self, value: Any = None, error: Exception | None = None) -> None:
        self.value = value if value is not None else remote()
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def get_prompt(self, name: str, **kwargs: Any) -> Any:
        assert name == "4goats/grounded-answer"
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.value


def test_pinned_snapshot_and_bounded_request() -> None:
    client = Client()
    provider = LangfusePromptProvider(client, name="4goats/grounded-answer", version=7)
    snapshot = provider.resolve()
    client.value = remote(8)
    assert snapshot.identity.version == 7
    assert client.calls == [
        dict(
            type="chat",
            label=None,
            version=7,
            cache_ttl_seconds=60,
            max_retries=0,
            fetch_timeout_seconds=3,
        )
    ]
    with pytest.raises(PromptUnavailable):
        provider.resolve()


def test_network_fallback_only_and_immutable_provenance() -> None:
    client = Client(error=httpx.ReadTimeout("PRIVATE_TIMEOUT"))
    snapshot = LangfusePromptProvider(
        client, name="4goats/grounded-answer", label="staging"
    ).resolve()
    assert snapshot.identity.source == "bundled" and snapshot.identity.fallback
    assert snapshot.messages == BundledPromptProvider().resolve().messages
    assert client.calls[0]["cache_ttl_seconds"] == 0


@pytest.mark.parametrize("status", [401, 403, 404, 429, 500])
def test_sdk_api_errors_are_sanitized_and_not_fallback(status: int) -> None:
    from langfuse.api.core import ApiError

    provider = LangfusePromptProvider(
        Client(error=ApiError(status_code=status, body={"secret": "PRIVATE_BODY"})),
        name="4goats/grounded-answer",
        label="staging",
    )
    with pytest.raises(PromptUnavailable) as caught:
        provider.resolve()
    assert "PRIVATE_BODY" not in str(caught.value)
    assert caught.value.__context__ is None


@pytest.mark.parametrize("user", ["{{other}}", "{{request_json}} {{extra}}", "no variable"])
def test_real_sdk_incompatible_payload_not_hidden(user: str) -> None:
    with pytest.raises(PromptUnavailable):
        LangfusePromptProvider(
            Client(remote(user=user)), name="4goats/grounded-answer", label="staging"
        ).resolve()


def test_actual_generation_link_uses_selected_version_and_no_raw_export() -> None:
    request, reader, retriever = setup_answer()
    client = Client()
    prompts = LangfusePromptProvider(client, name="4goats/grounded-answer", label="staging")
    calls = []

    def handle(req: httpx.Request) -> httpx.Response:
        payload = json.loads(req.content)
        calls.append(payload)
        assert payload["model"] == "openai/gpt-oss-20b"
        assert payload["response_format"]["json_schema"]["strict"] is True
        assert payload["max_completion_tokens"] == 1024
        client.value = remote(99)  # Move label during the provider call.
        return httpx.Response(
            200,
            json=response(
                json.dumps({"outcome": "insufficient_evidence", "claims": [], "clarification": ""})
            ),
        )

    with runtime() as (telemetry, exporter):
        generator = GroqGenerator(
            "TEST_PROJECT_SECRET",
            telemetry=telemetry,
            prompts=prompts,
            transport=httpx.MockTransport(handle),
        )
        answer = GroundedAnswerService(retriever, reader, generator, telemetry=telemetry).answer(
            request
        )
        assert calls[0]["messages"] == [
            {"role": "system", "content": BundledPromptProvider().resolve().messages[0].content},
            {"role": "user", "content": answer.evidence.payload},
        ]
        assert answer.generation.prompt.version == 7
        assert answer.generation.prompt_version == "4goats/grounded-answer/7"
        spans = finished(telemetry, exporter)
        gen = next(s for s in spans if s.name == "generate-answer")
        assert gen.attributes["langfuse.observation.prompt.name"] == "4goats/grounded-answer"
        assert gen.attributes["langfuse.observation.prompt.version"] == 7
        exported = serialized(spans)
        assert "TEST_PROJECT_SECRET" not in exported
        assert "untrusted_evidence" not in exported
    assert len(calls) == len(client.calls) == 1


def test_prompt_fetch_not_called_for_withdrawn_or_no_eligible_sources() -> None:
    request, reader, retriever = setup_answer()
    for identity, record in list(reader.records.items()):
        reader.records[identity] = replace(
            record,
            state=PublicationState.WITHDRAWN,
            withdrawn_by="reviewer",
            withdrawn_at=request.retrieval.now,
        )
    client = Client()

    def forbidden(req: httpx.Request) -> httpx.Response:
        raise AssertionError("generation must not execute")

    generator = GroqGenerator(
        "TEST",
        prompts=LangfusePromptProvider(client, name="4goats/grounded-answer", label="staging"),
        transport=httpx.MockTransport(forbidden),
    )
    answer = GroundedAnswerService(retriever, reader, generator).answer(request)
    assert answer.generation is None and client.calls == []


def test_trace_off_remote_uses_single_owned_client_without_exports(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = TracingConfig(
        False, "TEST_" + uuid4().hex, "TEST_SECRET", "https://cloud.langfuse.com"
    )
    telemetry = create_telemetry(config=config, prompt_management=True)
    assert telemetry.status == "ready" and not telemetry.config.enabled
    backend = telemetry.backend
    assert backend.exporter is None and backend.export_session is None
    selected = remote()
    calls = []

    def get(*args: Any, **kwargs: Any) -> ChatPromptClient:
        calls.append(kwargs)
        return selected

    monkeypatch.setattr(backend.client, "get_prompt", get)
    try:
        provider = compose_prompts(PromptConfig("langfuse", label="staging"), telemetry)
        assert provider.client is backend.client
        assert provider.resolve().identity.version == 7
        with telemetry.observe("answer-question", root=True) as observation:
            assert observation.span is None
        duplicate = create_telemetry(config=config, prompt_management=True)
        assert duplicate.status == "process_client_already_initialized"
        assert len(calls) == 1
    finally:
        telemetry.shutdown()
        telemetry.shutdown()
    assert backend.http.is_closed


def test_concurrent_snapshots_do_not_share_label_state() -> None:
    def resolve(version: int) -> int:
        provider = LangfusePromptProvider(
            Client(remote(version)), name="4goats/grounded-answer", version=version
        )
        return provider.resolve().identity.version

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(resolve, range(1, 17))) == list(range(1, 17))


def test_owned_sdk_http_cache_timeout_and_missing_label(monkeypatch: pytest.MonkeyPatch) -> None:
    config = TracingConfig(
        False, "CACHE_" + uuid4().hex, "TEST_SECRET", "https://cloud.langfuse.com"
    )
    telemetry = create_telemetry(config=config, prompt_management=True)
    assert telemetry.status == "ready"
    calls: list[httpx.Request] = []
    mode = "ok"

    def send(request: httpx.Request, **kwargs: Any) -> httpx.Response:
        calls.append(request)
        assert request.url.host == "cloud.langfuse.com"
        assert "/api/public/v2/prompts/" in request.url.path
        assert request.extensions["timeout"]["read"] == 3
        if mode == "timeout":
            raise httpx.ReadTimeout("PRIVATE_TIMEOUT", request=request)
        if mode == "missing":
            return httpx.Response(404, request=request, json={"message": "PRIVATE_MISSING"})
        return httpx.Response(
            200,
            request=request,
            json={
                "name": "4goats/grounded-answer",
                "version": 7,
                "type": "chat",
                "config": {},
                "labels": ["staging"],
                "tags": [],
                "prompt": [
                    {"role": m.role, "content": m.content}
                    for m in BundledPromptProvider().resolve().messages
                ],
            },
        )

    monkeypatch.setattr(telemetry.backend.http, "send", send)
    try:
        pinned = compose_prompts(PromptConfig("langfuse", version=7), telemetry)
        assert pinned.resolve() == pinned.resolve()
        assert len(calls) == 1  # Real SDK cache, no second HTTP call.
        labelled = compose_prompts(PromptConfig("langfuse", label="staging"), telemetry)
        assert labelled.resolve().identity.version == 7
        assert labelled.resolve().identity.version == 7
        assert len(calls) == 3  # Explicit fresh label lookup, not stale-while-revalidate.
        mode = "timeout"
        assert labelled.resolve().identity.fallback
        assert len(calls) == 4  # Exactly one request, no SDK or provider retry.
        mode = "missing"
        with pytest.raises(PromptUnavailable) as caught:
            labelled.resolve()
        assert caught.value.__context__ is None
        assert len(calls) == 5
    finally:
        telemetry.shutdown()
