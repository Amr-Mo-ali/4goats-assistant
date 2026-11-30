"""Offline checks for request accounting, immutable prompt pins and byte citations."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest

from fourgoats_assistant.modules.answering.contracts import PromptIdentity, PromptUnavailable
from scripts.live_corpus_evaluation import (
    ENDPOINT,
    BudgetTransport,
    LiveCallBudgetExceeded,
    ObservedPrompts,
    result_record,
    run_case,
)


def budget(tmp_path, *, attempts=()):
    path = tmp_path / "budget.json"
    path.write_text(
        json.dumps({"limit": 10, "reserved_cases": ["case"], "http_attempts": list(attempts)}),
        encoding="utf8",
    )
    return path


def test_request_is_durably_counted_before_transport_and_duplicate_is_blocked(
    tmp_path, monkeypatch
):
    path = budget(tmp_path)
    calls = []

    def send(self, request):
        recorded = json.loads(path.read_bytes())["http_attempts"]
        assert recorded == [{"case_id": "case", "sequence": 1}]
        calls.append(request.url)
        raise httpx.ConnectTimeout("synthetic timeout")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", send)
    transport = BudgetTransport(path, "case")
    request = httpx.Request("POST", ENDPOINT)
    with pytest.raises(httpx.ConnectTimeout):
        transport.handle_request(request)
    # A failed/uncertain request consumes its slot; there is no automatic rerun.
    with pytest.raises(LiveCallBudgetExceeded):
        transport.handle_request(request)
    assert len(calls) == 1
    transport.close()


def test_global_limit_and_unreserved_no_evidence_case_never_reach_network(tmp_path, monkeypatch):
    send = MagicMock()
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", send)
    path = budget(tmp_path, attempts=[{"case_id": str(n)} for n in range(10)])
    with BudgetTransport(path, "case") as transport:
        with pytest.raises(LiveCallBudgetExceeded):
            transport.handle_request(httpx.Request("POST", ENDPOINT))
    path = budget(tmp_path)
    with BudgetTransport(path, "no-evidence") as transport:
        with pytest.raises(LiveCallBudgetExceeded):
            transport.handle_request(httpx.Request("POST", ENDPOINT))
    send.assert_not_called()


def test_wrong_destination_is_rejected_without_consuming_budget(tmp_path):
    path = budget(tmp_path)
    with BudgetTransport(path, "case") as transport:
        with pytest.raises(LiveCallBudgetExceeded):
            transport.handle_request(httpx.Request("POST", "https://example.invalid"))
    assert json.loads(path.read_bytes())["http_attempts"] == []


@pytest.mark.parametrize(
    "changes",
    [
        {"fallback": True},
        {"version": 3},
        {"source": "bundled"},
        {"digest": "1" * 64},
    ],
)
def test_candidate_pin_rejects_fallback_different_version_or_digest(changes):
    fields = dict(
        name="4goats/grounded-answer", version=2, digest="0" * 64, source="langfuse", fallback=False
    )
    if changes.get("fallback") or changes.get("source") == "bundled":
        fields.update(name="grounded-answer/1", version=None, source="bundled")
    identity = PromptIdentity(**(fields | changes))
    provider = SimpleNamespace(resolve=lambda: SimpleNamespace(identity=identity))
    observed = ObservedPrompts(provider, {k: fields[k] for k in ("name", "version", "digest")})
    with pytest.raises(PromptUnavailable):
        observed.resolve()
    assert observed.calls == 1


def test_local_quote_offsets_count_utf8_bytes():
    quote = chr(0x627)
    chunk = SimpleNamespace(
        text="x" + quote + "z",
        document_id="approved",
        revision="revision",
        chunk_id="chunk",
        start_byte=20,
        end_byte=24,
    )
    source = SimpleNamespace(source_id="source", passage=SimpleNamespace(chunk=chunk))
    reference = SimpleNamespace(source_id="source", quote=quote)
    answer = SimpleNamespace(
        response=SimpleNamespace(
            outcome=SimpleNamespace(value="answered"),
            claims=[SimpleNamespace(text="claim", references=[reference])],
            clarification="",
        ),
        evidence=SimpleNamespace(sources=[source]),
        generation=None,
    )
    result = result_record(answer, "rendered")
    assert result["claims"][0]["references"][0]["quote_start_byte"] == 21
    assert result["claims"][0]["references"][0]["quote_end_byte"] == 23


def test_already_started_case_is_not_rerun(tmp_path):
    manifest, pin = tmp_path / "manifest.json", tmp_path / "pin.json"
    manifest.write_text(json.dumps({"cases": [{"id": "case"}]}), encoding="utf8")
    pin.write_text("{}", encoding="utf8")
    (tmp_path / "case.started").write_text("already attempted", encoding="ascii")
    with pytest.raises(FileExistsError):
        run_case(manifest, pin, tmp_path, "case")


def test_failure_trace_audit_keeps_privacy_and_usage_checks():
    from scripts.live_corpus_evaluation import audit_case_trace
    from scripts.verify_tracing import AuditFailure

    names = [
        "answer-question",
        "retrieve-context",
        "prepare-context",
        "recheck-authority",
        "generate-answer",
    ]
    rows = [
        {
            "id": str(index),
            "traceId": "trace",
            "name": name,
            "parentObservationId": None if index == 0 else "0",
            "type": "RETRIEVER"
            if name == "retrieve-context"
            else "GENERATION"
            if name == "generate-answer"
            else "SPAN",
            "metadata": {"correlation_id": "correlation"} if index == 0 else {},
            "input": None,
            "output": None,
            "userId": None,
            "sessionId": None,
        }
        for index, name in enumerate(names)
    ]
    rows[-1].update(model="model", promptName="prompt", promptVersion=2, usageDetails={})
    result = {
        "trace_id": "trace",
        "http_attempts": 1,
        "application_exit_code": 1,
        "generation": {"configured_model": "model"},
        "selected_evidence": [],
    }
    case, pin = {"question": "private question"}, {"name": "prompt", "version": 2}
    assert audit_case_trace(rows, result, case, pin)["usage"] == "unavailable_on_failed_request"
    rows[-1]["userId"] = "unexpected-user"
    with pytest.raises(AuditFailure, match="unexpected_identity_attribution"):
        audit_case_trace(rows, result, case, pin)
    rows[-1]["userId"] = None
    rows[-1]["metadata"] = {"leak": "private question"}
    with pytest.raises(AuditFailure, match="sensitive_data_audit_failed"):
        audit_case_trace(rows, result, case, pin)
    rows[-1]["metadata"] = {}
    rows[-1]["usageDetails"] = {"total": 100}
    with pytest.raises(AuditFailure, match="usage_attribution_mismatch"):
        audit_case_trace(rows, result, case, pin)
