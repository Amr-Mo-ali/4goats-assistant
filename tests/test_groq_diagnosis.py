"""Configuration isolation and diagnostic-only Groq metadata; never live requests."""

from pathlib import Path

import pytest

from fourgoats_assistant.bootstrap import credentials, telemetry


def test_project_credential_opt_in_is_anchored_to_setup_not_working_directory(
    tmp_path, monkeypatch
):
    setup, original = tmp_path / "setup", tmp_path / "original"
    setup.mkdir()
    original.mkdir()
    setup_file = setup / ".env"
    setup_file.write_text(
        "FOURGOATS_GROQ_API_KEY=synthetic-setup\nLANGFUSE_PUBLIC_KEY=setup-public\n"
        "LANGFUSE_SECRET_KEY=setup-secret\nLANGFUSE_BASE_URL=https://us.cloud.langfuse.com\n",
        encoding="utf8",
    )
    original_file = original / ".env"
    original_file.write_text("FOURGOATS_GROQ_API_KEY=must-not-read\n", encoding="utf8")
    monkeypatch.setattr(credentials, "ROOT", setup)
    monkeypatch.setattr(telemetry, "PROJECT_ROOT", setup)
    for name in (
        "FOURGOATS_GROQ_API_KEY",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "LANGFUSE_BASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(original)
    reader = Path.read_text
    read_paths = []

    def read(path, *args, **kwargs):
        read_paths.append(path)
        assert path != original_file
        return reader(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    assert credentials.project_groq_key(project_env=True) == "synthetic-setup"
    assert (
        telemetry.project_tracing_values(project_env=True)["LANGFUSE_PUBLIC_KEY"] == "setup-public"
    )
    assert read_paths == [setup_file, setup_file]
    monkeypatch.setenv("FOURGOATS_GROQ_API_KEY", "synthetic-process")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "process-public")
    assert credentials.project_groq_key(project_env=True) == "synthetic-process"
    assert (
        telemetry.project_tracing_values(project_env=True)["LANGFUSE_PUBLIC_KEY"]
        == "process-public"
    )


def test_without_opt_in_only_process_configuration_is_used(tmp_path, monkeypatch):
    def forbid(*args, **kwargs):
        raise AssertionError("No project file access expected")

    monkeypatch.setattr(Path, "read_text", forbid)
    for name in ("FOURGOATS_GROQ_API_KEY", "LANGFUSE_PUBLIC_KEY"):
        monkeypatch.delenv(name, raising=False)
    assert credentials.project_groq_key(project_env=False) is None
    assert "LANGFUSE_PUBLIC_KEY" not in telemetry.project_tracing_values(project_env=False)


def test_diagnostic_fields_allowlist_codes_without_message_or_failed_generation():
    import json

    import httpx

    from scripts.diagnose_groq_case import diagnostic_fields

    response = httpx.Response(
        400,
        headers={"x-request-id": "req-safe"},
        json={
            "error": {
                "code": "json_validate_failed",
                "type": "invalid_request_error",
                "message": "PRIVATE_DIAGNOSTIC",
                "failed_generation": "PRIVATE_REASONING",
            }
        },
    )
    fields = diagnostic_fields(response)
    assert fields["http_status"] == 400
    assert fields["error_code"] == "json_validate_failed"
    assert fields["request_id"] == "req-safe"
    assert "PRIVATE" not in json.dumps(fields)
    response = httpx.Response(
        400,
        headers={"x-request-id": "secret-value"},
        json={"error": {"code": "PRIVATE_CODE", "type": "PRIVATE_TYPE"}},
    )
    fields = diagnostic_fields(response, secrets=("secret-value",))
    assert fields["error_code"] is None and fields["error_type"] is None
    assert fields["request_id"] is None and fields["unrecognized_error_code_present"]
    assert "PRIVATE" not in json.dumps(fields)


@pytest.mark.parametrize(
    "body", [None, [], "private", {"error": ["private"]}, {"error": {"code": ["private"]}}]
)
def test_diagnostic_fields_ignore_malformed_provider_error_objects(body):
    import json

    import httpx

    from scripts.diagnose_groq_case import diagnostic_fields

    fields = diagnostic_fields(httpx.Response(400, json=body))
    assert fields["error_code"] is None
    assert "private" not in json.dumps(fields)


def test_request_contract_probe_captures_real_sdk_structure_without_payloads():
    import json

    from scripts.verify_groq_contract import run_probe

    summary = run_probe()
    assert summary["result"] == "passed" and summary["mock_requests"] == 1
    assert summary["strict_field_present"] and summary["strict_value"] is True
    assert (
        summary["schema_sha256"]
        == "2172b0e2334b0dcb088b5dc9db22092f0b303f3500947ddb6ed90f4826e6418f"
    )
    assert len(summary["object_checks"]) == 3
    assert "messages" not in summary and "SYNTHETIC" not in json.dumps(summary)


def test_structural_summary_distinguishes_absent_false_and_true_strict():
    from scripts.verify_groq_contract import structural_summary

    for strict, present in ((None, False), (False, True), (True, True)):
        selected = {"schema": {}}
        if present:
            selected["strict"] = strict
        summary = structural_summary(
            {"response_format": {"type": "json_schema", "json_schema": selected}}
        )
        assert summary["strict_field_present"] is present
        assert summary["strict_value"] is strict


def test_diagnostic_transport_applies_configured_secret_redaction(tmp_path, monkeypatch):
    import json

    import httpx

    from scripts.diagnose_groq_case import DiagnosticTransport
    from scripts.live_corpus_evaluation import BudgetTransport

    monkeypatch.setenv("FOURGOATS_GROQ_API_KEY", "synthetic-secret-id")
    monkeypatch.setattr(
        BudgetTransport,
        "handle_request",
        lambda self, request: httpx.Response(
            400,
            headers={"x-request-id": "synthetic-secret-id"},
            json={"error": {"code": "json_validate_failed"}},
        ),
    )
    payload = {
        "model": "openai/gpt-oss-20b",
        "response_format": {"type": "json_schema", "json_schema": {"strict": True, "schema": {}}},
        "messages": [],
        "max_completion_tokens": 1024,
        "temperature": 0,
        "include_reasoning": False,
        "stream": False,
        "n": 1,
    }
    with DiagnosticTransport(tmp_path / "budget.json", "synthetic") as transport:
        transport.handle_request(
            httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions", json=payload)
        )
    report = json.loads((tmp_path / "synthetic.http.json").read_bytes())
    assert report["response"]["request_id"] is None
    assert "synthetic-secret-id" not in json.dumps(report)
