"""Diagnostic-only provider status capture around the unchanged accepted answer CLI.

No raw diagnostics, failed-generation text, request messages or reasoning are written.
Each call remains subject to the separate durable diagnostic request ledger.
"""

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from unittest.mock import patch

from scripts import live_corpus_evaluation as evaluation

ERROR_CODES = frozenset(
    {
        "json_validate_failed",
        "context_length_exceeded",
        "invalid_json_schema",
        "invalid_request_error",
        "rate_limit_exceeded",
        "model_not_found",
    }
)
ERROR_TYPES = frozenset(
    {"invalid_request_error", "rate_limit_error", "authentication_error", "server_error"}
)


def diagnostic_fields(response, *, secrets=()):
    # Read in memory only; the original SDK subsequently consumes the same response.
    # No exception text/message or failed_generation field is copied.
    body = None
    try:
        body = response.json()
    except (ValueError, UnicodeError):
        pass
    error = body.get("error") if isinstance(body, dict) else None
    error = error if isinstance(error, dict) else {}
    code, kind = error.get("code"), error.get("type")
    request_id = response.headers.get("x-request-id")
    if (
        type(request_id) is not str
        or re.fullmatch(r"[A-Za-z0-9_./:-]{1,256}", request_id) is None
        or any(secret and secret in request_id for secret in secrets)
    ):
        request_id = None
    return {
        "http_status": response.status_code,
        "error_code": code if type(code) is str and code in ERROR_CODES else None,
        "error_type": kind if type(kind) is str and kind in ERROR_TYPES else None,
        "structured_error_present": bool(error),
        "unrecognized_error_code_present": code is not None and code not in ERROR_CODES
        if type(code) is str
        else code is not None,
        "request_id": request_id,
    }


def request_fields(request):
    payload = json.loads(request.content)
    response_format = payload["response_format"]
    return {
        "endpoint_matches_pinned_provider": str(request.url) == evaluation.ENDPOINT,
        "http_method": request.method,
        "request_utf8_bytes": len(request.content),
        "schema_sha256": hashlib.sha256(
            json.dumps(
                response_format["json_schema"]["schema"], sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest(),
        "strict_schema": response_format["json_schema"]["strict"] is True,
        "message_roles": [message["role"] for message in payload["messages"]],
        "compiled_message_utf8_bytes": sum(
            len(message["content"].encode("utf8")) for message in payload["messages"]
        ),
        "model_matches_pinned": payload["model"] == "openai/gpt-oss-20b",
        "completion_tokens": payload["max_completion_tokens"],
        "temperature": payload["temperature"],
        "reasoning_included": payload["include_reasoning"],
        "stream": payload["stream"],
        "number_of_completions": payload["n"],
    }


class DiagnosticTransport(evaluation.BudgetTransport):
    def handle_request(self, request):
        fields = request_fields(request)
        response = super().handle_request(request)
        # Groq's SDK would read this body for both status errors and normal parsing.
        response.read()
        record = {
            "case_id": self.case_id,
            "request": fields,
            "response": diagnostic_fields(
                response,
                secrets=tuple(
                    os.environ.get(name, "")
                    for name in (
                        "FOURGOATS_GROQ_API_KEY",
                        "LANGFUSE_PUBLIC_KEY",
                        "LANGFUSE_SECRET_KEY",
                    )
                ),
            ),
        }
        evaluation.write_json(self.ledger.parent / (self.case_id + ".http.json"), record)
        return response


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--pin", type=Path, required=True)
    parser.add_argument("--report-directory", type=Path, required=True)
    parser.add_argument("--case-id", required=True)
    args = parser.parse_args()
    with patch.object(evaluation, "BudgetTransport", DiagnosticTransport):
        return evaluation.run_case(args.manifest, args.pin, args.report_directory, args.case_id)


if __name__ == "__main__":
    raise SystemExit(main())
