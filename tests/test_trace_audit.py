"""Audit parser/blocked-command contracts, not live Langfuse evidence."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import verify_tracing


def test_current_cli_body_envelope_and_cursor() -> None:
    rows, cursor = verify_tracing.observations(
        {
            "status": 200,
            "headers": {},
            "body": {"data": [{"id": "one"}], "meta": {"cursor": "next"}},
        }
    )
    assert rows == [{"id": "one"}] and cursor == "next"
    with pytest.raises(RuntimeError):
        verify_tracing.observations({"legacy": []})


def valid_rows() -> list[dict[str, object]]:
    return [
        {
            "id": "root",
            "traceId": "trace",
            "parentObservationId": None,
            "name": "answer-question",
            "type": "SPAN",
            "metadata": {"correlation_id": "correlation"},
        },
        {
            "id": "retrieve",
            "traceId": "trace",
            "parentObservationId": "root",
            "name": "retrieve-context",
            "type": "RETRIEVER",
        },
        {
            "id": "context",
            "traceId": "trace",
            "parentObservationId": "root",
            "name": "prepare-context",
            "type": "SPAN",
        },
    ]


@pytest.mark.parametrize("fault", ["parent", "type", "content", "missing", "fabricated_generation"])
def test_audit_refuses_incomplete_or_unsafe_traces(fault: str) -> None:
    rows = valid_rows()
    if fault == "parent":
        rows[1]["parentObservationId"] = "missing"
    elif fault == "type":
        rows[1]["type"] = "GENERATION"
    elif fault == "content":
        rows[0]["output"] = "PRIVATE_DRAFT"
    elif fault == "missing":
        rows.pop()
    else:
        rows.append(
            {
                "id": "fake",
                "traceId": "trace",
                "parentObservationId": "root",
                "name": "generate-answer",
                "type": "GENERATION",
            }
        )
    with pytest.raises(RuntimeError):
        verify_tracing.audit(rows, "trace", generated=False)


@pytest.mark.parametrize("fault", ["orphan", "cycle", "duplicate_id", "missing_id"])
def test_audit_rejects_disconnected_or_ambiguous_hierarchy(fault: str) -> None:
    rows = valid_rows()
    if fault == "orphan":
        rows[1]["parentObservationId"] = None
    elif fault == "cycle":
        rows[1]["parentObservationId"] = "context"
        rows[2]["parentObservationId"] = "retrieve"
    elif fault == "duplicate_id":
        rows[2]["id"] = rows[1]["id"]
    else:
        rows[1].pop("id")
    with pytest.raises(verify_tracing.AuditFailure, match="trace_hierarchy_invalid"):
        verify_tracing.audit(rows, "trace", generated=False)


@pytest.mark.parametrize("parent", ["retrieve", "root"])
def test_audit_requires_embedding_to_belong_to_retriever(parent: str) -> None:
    rows = valid_rows()
    rows.append(
        {
            "id": "embedding",
            "traceId": "trace",
            "parentObservationId": parent,
            "name": "embed-query",
            "type": "EMBEDDING",
        }
    )
    if parent == "retrieve":
        verify_tracing.audit(rows, "trace", generated=False)
    else:
        with pytest.raises(verify_tracing.AuditFailure, match="trace_hierarchy_invalid"):
            verify_tracing.audit(rows, "trace", generated=False)


def test_no_configuration_blocks_before_sdk_or_cli(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(verify_tracing, "project_tracing_values", lambda **kwargs: {})
    monkeypatch.setattr(
        sys,
        "argv",
        ["verify_tracing", "--live", "--backend", "bm25", "--output", str(tmp_path / "audit.md")],
    )

    def forbidden(*args: object, **kwargs: object) -> object:
        raise AssertionError("unexpected network/SDK")

    monkeypatch.setattr(verify_tracing, "create_telemetry", forbidden)
    monkeypatch.setattr(verify_tracing, "cli", forbidden)
    assert verify_tracing.main() == 1
    text = (tmp_path / "audit.md").read_text(encoding="utf-8")
    assert "missing_project_configuration" in text and "No trace URL has been verified" in text


@pytest.mark.parametrize(
    "code,status,category",
    [
        (3, None, "cli_configuration_failed"),
        (4, None, "cli_network_failed"),
        (5, 401, "cli_http_401"),
        (5, 403, "cli_http_403"),
        (5, 429, "cli_http_429"),
        (7, None, "cli_response_schema_failed"),
    ],
)
def test_cli_failures_keep_actionable_categories_without_response_bodies(
    monkeypatch: pytest.MonkeyPatch, code: int, status: int | None, category: str
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "npx")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=code,
            stdout=json.dumps({"status": status, "body": "PRIVATE_SERVER_ERROR"}),
            stderr="PRIVATE_SECRET",
        ),
    )
    with pytest.raises(verify_tracing.AuditFailure) as error:
        verify_tracing.cli(["observations", "list", "--json"], {})
    assert error.value.category == category
    assert "PRIVATE" not in repr(vars(error.value)) and error.value.__context__ is None
