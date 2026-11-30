"""Offline official-SDK request audit and failure-classification probe; no sockets."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from fourgoats_assistant.bootstrap.answering import compose_answer_service
from fourgoats_assistant.modules.answering.contracts import GenerationProviderFailure


def structural_summary(payload):
    response_format = payload.get("response_format", {})
    selected = response_format.get("json_schema", {})
    schema = selected.get("schema", {})
    objects = []
    references = []

    def visit(node, path="$"):
        if isinstance(node, dict):
            if node.get("type") == "object":
                properties = node.get("properties", {})
                objects.append(
                    {
                        "path": path,
                        "property_count": len(properties),
                        "all_properties_required": set(properties) == set(node.get("required", [])),
                        "additional_properties_false": node.get("additionalProperties") is False,
                    }
                )
            if "$ref" in node:
                references.append(node["$ref"])
            for key, value in node.items():
                visit(value, path + "/" + key)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                visit(value, path + "/" + str(index))

    visit(schema)
    definitions = schema.get("$defs", {})
    return {
        "model": "openai/gpt-oss-20b" if payload.get("model") == "openai/gpt-oss-20b" else None,
        "response_format_type": response_format.get("type")
        if response_format.get("type") in ("json_schema", "json_object")
        else None,
        "strict_field_present": "strict" in selected,
        "strict_value": selected.get("strict") if type(selected.get("strict")) is bool else None,
        "schema_sha256": hashlib.sha256(
            json.dumps(schema, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "root_is_object": schema.get("type") == "object",
        "object_checks": objects,
        "all_references_resolve_locally": all(
            value.startswith("#/$defs/") and value.removeprefix("#/$defs/") in definitions
            for value in references
        ),
        "stream": payload.get("stream"),
        "tools_present": "tools" in payload,
        "tool_choice_none": payload.get("tool_choice") == "none",
        "number_of_completions": payload.get("n"),
        "max_completion_tokens": payload.get("max_completion_tokens"),
        "reasoning_included": payload.get("include_reasoning"),
        "message_count": len(payload.get("messages", [])),
    }


def run_probe():
    requests = []
    closed = []

    def handle(request):
        assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
        assert request.method == "POST"
        requests.append(structural_summary(json.loads(request.content)))
        return httpx.Response(
            400,
            headers={"x-request-id": "req-offline-contract"},
            json={
                "error": {
                    "code": "json_validate_failed",
                    "type": "invalid_request_error",
                    "message": "SYNTHETIC_PRIVATE",
                    "failed_generation": "SYNTHETIC_REASONING",
                }
            },
        )

    class Transport(httpx.MockTransport):
        def close(self):
            closed.append(True)
            super().close()

    with patch.dict(os.environ, {"FOURGOATS_GROQ_API_KEY": "SYNTHETIC_OFFLINE_KEY"}, clear=True):
        service = compose_answer_service(None, None)
        service.generator._transport = Transport(handle)
        try:
            service.generator.generate(SimpleNamespace(payload="{}"))
        except GenerationProviderFailure as failure:
            assert failure.__context__ is None and failure.__cause__ is None
            metadata = failure.generation
            assert metadata.request_id == "req-offline-contract"
            assert metadata.total_tokens is None and metadata.latency_seconds >= 0
            assert metadata.prompt.source == "bundled"
            retained = repr(vars(failure))
            assert all(
                value not in retained
                for value in ("SYNTHETIC_PRIVATE", "SYNTHETIC_REASONING", "SYNTHETIC_OFFLINE_KEY")
            )
        else:
            raise AssertionError("Provider failure must remain a failure")
    assert len(requests) == 1 and closed
    summary = requests[0]
    assert summary["model"] == "openai/gpt-oss-20b"
    assert summary["response_format_type"] == "json_schema"
    assert summary["strict_field_present"] and summary["strict_value"] is True
    assert summary["root_is_object"] and summary["all_references_resolve_locally"]
    assert all(
        row["all_properties_required"] and row["additional_properties_false"]
        for row in summary["object_checks"]
    )
    assert (
        summary["stream"] is False and not summary["tools_present"] and summary["tool_choice_none"]
    )
    summary.update(
        result="passed",
        transport="official SDK with MockTransport",
        live_provider_or_export_requests=0,
        mock_requests=1,
        automatic_retries=0,
        error_class="GenerationProviderFailure",
        sanitized_metadata_retained=True,
        empty_exception_chains=True,
        transport_closed=True,
    )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run_probe()
    serialized = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(serialized, encoding="utf8")
    print(serialized, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
