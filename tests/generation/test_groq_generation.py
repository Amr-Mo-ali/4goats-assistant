"""Real official SDK with mock HTTP only: no paid or live requests."""

import json
import logging

import httpx
import pytest

from fourgoats_assistant.modules.answering._adapters.groq import (
    ENDPOINT,
    SYSTEM_PROMPT,
    GroqGenerator,
)
from fourgoats_assistant.modules.answering.api import GroundedAnswerService
from fourgoats_assistant.modules.answering.contracts import (
    GenerationContextRejected,
    GenerationProviderFailure,
    GenerationRateLimited,
    GenerationRefused,
    GenerationTimeout,
    GenerationTruncated,
    GenerationUnauthorized,
    InvalidGeneration,
)
from tests.test_grounded_answer import setup_answer


def response(content: str, *, finish: str = "stop", refusal: bool = False) -> dict[str, object]:
    return {
        "id": "completion-test",
        "object": "chat.completion",
        "created": 1,
        "model": "openai/gpt-oss-20b",
        "system_fingerprint": "fp_test",
        "choices": [
            {
                "index": 0,
                "finish_reason": finish,
                "message": {
                    "role": "assistant",
                    "content": content,
                    **({"refusal": "SYNTHETIC_PRIVATE_REFUSAL"} if refusal else {}),
                    "reasoning": "SYNTHETIC_PRIVATE_REASONING",
                },
            }
        ],
        "usage": {"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70},
    }


class OwnedTransport(httpx.MockTransport):
    closed = False

    def close(self) -> None:
        self.closed = True
        super().close()


def test_sdk_request_is_pinned_bounded_structured_and_private(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    request, reader, retriever = setup_answer()
    monkeypatch.setenv("GROQ_BASE_URL", "https://unrelated.invalid")
    monkeypatch.setenv(
        "GROQ_CUSTOM_HEADERS", "Authorization: Bearer WRONG\nHost: unrelated.invalid"
    )
    monkeypatch.setenv("GROQ_LOG", "debug")
    caplog.set_level(logging.DEBUG)
    calls: list[httpx.Request] = []

    def handle(http_request: httpx.Request) -> httpx.Response:
        calls.append(http_request)
        payload = json.loads(http_request.content)
        assert str(http_request.url) == ENDPOINT
        assert http_request.headers["Authorization"] == "Bearer PROJECT_TEST_SECRET"
        assert http_request.headers["Host"] == "api.groq.com"
        assert payload["model"] == "openai/gpt-oss-20b"
        assert payload["max_completion_tokens"] == 1024 and payload["stream"] is False
        assert payload["include_reasoning"] is False and payload["reasoning_effort"] == "low"
        assert payload["tool_choice"] == "none" and "tools" not in payload
        assert payload["response_format"]["json_schema"]["strict"] is True
        assert payload["messages"][0]["content"] == SYSTEM_PROMPT
        evidence = json.loads(payload["messages"][1]["content"])["untrusted_evidence"][0]
        content = json.dumps(
            {
                "outcome": "answered",
                "claims": [
                    {
                        "text": "Synthetic claim.",
                        "references": [
                            {"source_id": evidence["source_id"], "quote": evidence["text"]}
                        ],
                    }
                ],
                "clarification": "",
            }
        )
        return httpx.Response(200, json=response(content), headers={"x-request-id": "req-test"})

    transport = OwnedTransport(handle)
    answer = GroundedAnswerService(
        retriever, reader, GroqGenerator("PROJECT_TEST_SECRET", transport=transport)
    ).answer(request)
    assert len(calls) == 1 and transport.closed
    assert calls[0].extensions["timeout"] == {
        "connect": 5.0,
        "read": 30.0,
        "write": 30.0,
        "pool": 30.0,
    }
    assert answer.generation is not None
    assert answer.generation.request_id == "req-test" and answer.generation.total_tokens == 70
    assert answer.generation.system_fingerprint == "fp_test"
    assert "PROJECT_TEST_SECRET" not in caplog.text
    assert "مثال اصطناعي" not in caplog.text and "SYNTHETIC_PRIVATE_REASONING" not in repr(answer)


@pytest.mark.parametrize(
    "status,error",
    [
        (401, GenerationUnauthorized),
        (403, GenerationUnauthorized),
        (429, GenerationRateLimited),
        (400, GenerationContextRejected),
        (413, GenerationContextRejected),
        (422, GenerationContextRejected),
        (500, GenerationProviderFailure),
        (302, GenerationProviderFailure),
    ],
)
def test_sdk_failures_are_sanitized_without_retries(
    status: int, error: type[Exception], caplog: pytest.LogCaptureFixture
) -> None:
    request, reader, retriever = setup_answer()
    calls = []
    caplog.set_level(logging.DEBUG)

    def handle(http_request: httpx.Request) -> httpx.Response:
        calls.append(http_request)
        return httpx.Response(
            status,
            json={"error": {"message": "SYNTHETIC_PRIVATE_BODY PROJECT_TEST_SECRET"}},
            headers={"location": "https://unrelated.invalid", "x-should-retry": "true"},
        )

    transport = OwnedTransport(handle)
    with pytest.raises(error) as caught:
        GroundedAnswerService(
            retriever, reader, GroqGenerator("PROJECT_TEST_SECRET", transport=transport)
        ).answer(request)
    assert len(calls) == 1 and transport.closed
    assert caught.value.__context__ is None and caught.value.__cause__ is None
    assert set(vars(caught.value)) == {"generation"}
    assert "SYNTHETIC_PRIVATE" not in repr(vars(caught.value))
    assert "PROJECT_TEST_SECRET" not in repr(vars(caught.value))
    assert "SYNTHETIC_PRIVATE" not in caplog.text and "PROJECT_TEST_SECRET" not in caplog.text


@pytest.mark.parametrize(
    "failure", ["timeout", "truncated", "refusal", "invalid_json", "extra_field"]
)
def test_incomplete_or_invalid_output_is_never_delivered(failure: str) -> None:
    request, reader, retriever = setup_answer()
    count = 0

    def handle(http_request: httpx.Request) -> httpx.Response:
        nonlocal count
        count += 1
        if failure == "timeout":
            raise httpx.ReadTimeout("SYNTHETIC_PRIVATE_BODY", request=http_request)
        content = '{"outcome":"insufficient_evidence","claims":[],"clarification":""}'
        if failure == "invalid_json":
            content = "SYNTHETIC_PRIVATE_BODY"
        if failure == "extra_field":
            content = content[:-1] + ',"reasoning":"PRIVATE"}'
        return httpx.Response(
            200,
            json=response(
                content,
                finish="length" if failure == "truncated" else "stop",
                refusal=failure == "refusal",
            ),
        )

    expected = {
        "timeout": GenerationTimeout,
        "truncated": GenerationTruncated,
        "refusal": GenerationRefused,
    }.get(failure, InvalidGeneration)
    with pytest.raises(expected) as caught:
        GroundedAnswerService(
            retriever,
            reader,
            GroqGenerator("PROJECT_TEST_SECRET", transport=OwnedTransport(handle)),
        ).answer(request)
    assert count == 1 and caught.value.__context__ is None and caught.value.__cause__ is None


@pytest.mark.parametrize("failure", ["truncated", "refusal", "invalid_json"])
def test_rejected_billed_draft_retains_only_sanitized_generation_metadata(failure: str) -> None:
    request, reader, retriever = setup_answer()

    def handle(http_request: httpx.Request) -> httpx.Response:
        content = "SYNTHETIC_PRIVATE_INVALID_OUTPUT" if failure == "invalid_json" else "{}"
        return httpx.Response(
            200,
            json=response(
                content,
                finish="length" if failure == "truncated" else "stop",
                refusal=failure == "refusal",
            ),
            headers={"x-request-id": "req-billed"},
        )

    expected = {
        "truncated": GenerationTruncated,
        "refusal": GenerationRefused,
        "invalid_json": InvalidGeneration,
    }[failure]
    with pytest.raises(expected) as error:
        GroundedAnswerService(
            retriever,
            reader,
            GroqGenerator("PROJECT_TEST_SECRET", transport=OwnedTransport(handle)),
        ).answer(request)
    metadata = getattr(error.value, "generation", None)
    assert metadata is not None
    assert metadata.request_id == "req-billed" and metadata.total_tokens == 70
    assert metadata.configured_model == metadata.returned_model == "openai/gpt-oss-20b"
    assert metadata.system_fingerprint == "fp_test" and metadata.latency_seconds >= 0
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert "SYNTHETIC_PRIVATE" not in repr(vars(error.value))
    assert "PROJECT_TEST_SECRET" not in repr(vars(error.value))


def test_same_http_status_alone_cannot_distinguish_original_error_translation():
    import httpx

    from fourgoats_assistant.modules.answering._adapters.groq import GroqGenerator
    from fourgoats_assistant.modules.answering.api import GroundedAnswerService
    from fourgoats_assistant.modules.answering.contracts import GenerationContextRejected
    from tests.test_grounded_answer import setup_answer

    categories = []
    for status in (400, 413, 422):
        request, reader, retriever = setup_answer()
        calls = []

        def handle(http_request, calls=calls, status=status):
            calls.append(1)
            return httpx.Response(
                status,
                json={"error": {"message": "SYNTHETIC_PRIVATE"}},
                headers={"x-request-id": "req-offline"},
            )

        with pytest.raises(GenerationContextRejected) as caught:
            GroundedAnswerService(
                retriever,
                reader,
                GroqGenerator("SYNTHETIC_KEY", transport=httpx.MockTransport(handle)),
            ).answer(request)
        categories.append(type(caught.value).__name__)
        assert len(calls) == 1
        assert caught.value.generation.request_id == "req-offline"
        assert caught.value.__context__ is None and caught.value.__cause__ is None
    assert len(set(categories)) == 1


@pytest.mark.parametrize(
    "error_body,expected",
    [
        (
            {
                "error": {
                    "code": "json_validate_failed",
                    "type": "invalid_request_error",
                    "message": "SYNTHETIC_PRIVATE",
                    "failed_generation": "SYNTHETIC_REASONING",
                }
            },
            GenerationProviderFailure,
        ),
        (
            {"error": {"code": "context_length_exceeded", "message": "SYNTHETIC_PRIVATE"}},
            GenerationContextRejected,
        ),
        (
            {"error": {"message": "json_validate_failed SYNTHETIC_PRIVATE"}},
            GenerationContextRejected,
        ),
        ({"code": "json_validate_failed"}, GenerationContextRejected),
        ({"error": ["json_validate_failed"]}, GenerationContextRejected),
        ({"error": {"code": ["json_validate_failed"]}}, GenerationContextRejected),
    ],
)
def test_structured_json_generation_failure_is_not_reported_as_context_rejection(
    error_body,
    expected,
    caplog,
):
    request, reader, retriever = setup_answer()
    calls = []

    def handle(http_request):
        calls.append(http_request)
        return httpx.Response(400, json=error_body, headers={"x-request-id": "req-output-failed"})

    transport = OwnedTransport(handle)
    with pytest.raises(expected) as caught:
        GroundedAnswerService(
            retriever,
            reader,
            GroqGenerator("PROJECT_TEST_SECRET", transport=transport),
        ).answer(request)
    assert type(caught.value) is expected
    assert len(calls) == 1 and transport.closed
    assert caught.value.__context__ is None and caught.value.__cause__ is None
    metadata = caught.value.generation
    assert metadata.request_id == "req-output-failed"
    assert metadata.configured_model == "openai/gpt-oss-20b"
    assert metadata.total_tokens is None and metadata.latency_seconds >= 0
    assert metadata.prompt.source == "bundled"
    assert set(vars(caught.value)) == {"generation"}
    retained = repr(vars(caught.value)) + caplog.text
    for forbidden in ("SYNTHETIC_PRIVATE", "SYNTHETIC_REASONING", "PROJECT_TEST_SECRET"):
        assert forbidden not in retained
