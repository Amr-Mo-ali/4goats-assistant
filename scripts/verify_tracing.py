"""Opt-in synthetic Langfuse delivery and current observations-API audit; no legacy reads."""

import argparse
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from fourgoats_assistant.bootstrap.credentials import project_groq_key
from fourgoats_assistant.bootstrap.retrieval import compose_retriever
from fourgoats_assistant.bootstrap.telemetry import create_telemetry, project_tracing_values
from fourgoats_assistant.modules.answering._adapters.groq import GroqGenerator
from fourgoats_assistant.modules.answering.api import GroundedAnswerService
from fourgoats_assistant.modules.answering.contracts import AnswerRequest
from fourgoats_assistant.modules.knowledge.contracts import Platform, RequestContext
from fourgoats_assistant.modules.retrieval.contracts import RetrievalRequest, RevisionScope
from fourgoats_assistant.observability.contracts import (
    OPERATIONS,
    TracingConfig,
    TracingConfigurationError,
)
from scripts.retrieval_evaluation import AT, CONFIG, ReferenceReader, corpus

ROOT = Path(__file__).resolve().parents[1]


class AuditFailure(RuntimeError):
    def __init__(self, category: str) -> None:
        self.category = category
        super().__init__(category)


def execute(arguments: list[str], environment: dict[str, str]) -> str:
    binary = shutil.which("npx")
    if binary is None:
        raise AuditFailure("cli_runner_unavailable")
    result = None
    failure = None
    try:
        result = subprocess.run(
            [binary, "--yes", "@langfuse/cli", "api", *arguments],
            env=environment,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
        )
    except subprocess.TimeoutExpired:
        failure = "cli_timeout"
    except OSError:
        failure = "cli_runner_failed"
    if result is None:
        raise AuditFailure(failure or "cli_runner_failed")
    if result.returncode:
        category = {
            2: "cli_usage_failed",
            3: "cli_configuration_failed",
            4: "cli_network_failed",
            5: "cli_http_failed",
            6: "cli_local_failed",
            7: "cli_response_schema_failed",
        }.get(result.returncode, "cli_execution_failed")
        if result.returncode == 5:
            status = None
            try:
                status = json.loads(result.stdout).get("status")
            except (ValueError, AttributeError):
                pass
            if status in (400, 401, 403, 404, 413, 422, 429, 500, 502, 503, 504):
                category = "cli_http_" + str(status)
        raise AuditFailure(category)
    return result.stdout


def cli(arguments: list[str], environment: dict[str, str]) -> dict[str, Any]:
    output = execute(arguments, environment)
    parsed = None
    try:
        parsed = json.loads(output)
    except ValueError:
        pass
    if not isinstance(parsed, dict):
        raise AuditFailure("cli_json_envelope_invalid")
    return parsed


def observations(envelope: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
    # The current CLI documents its stable envelope as {status, headers, body}.
    body = envelope.get("body")
    if isinstance(body, dict):
        rows = body.get("data", [])
        meta = body.get("meta", {})
    elif isinstance(body, list):
        rows, meta = body, envelope.get("meta", {})
    else:
        raise AuditFailure("observations_response_invalid")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise AuditFailure("observations_response_invalid")
    return rows, meta.get("cursor") if isinstance(meta, dict) else None


def audit(rows: list[dict[str, Any]], trace_id: str, *, generated: bool) -> None:
    if not rows or any(row.get("traceId") != trace_id for row in rows):
        raise AuditFailure("observations_not_available")
    roots = [row for row in rows if row.get("name") == "answer-question"]
    if len(roots) != 1 or roots[0].get("parentObservationId"):
        raise AuditFailure("trace_root_invalid")
    ids = {row.get("id") for row in rows}
    if len(ids) != len(rows) or any(
        type(identifier) is not str or not identifier for identifier in ids
    ):
        raise AuditFailure("trace_hierarchy_invalid")
    retrievers = [row for row in rows if row.get("name") == "retrieve-context"]
    retriever_id = retrievers[0].get("id") if len(retrievers) == 1 else None
    if any(
        row.get("name") not in OPERATIONS
        or (
            row is not roots[0]
            and row.get("parentObservationId")
            != (
                retriever_id
                if row.get("name") in ("embed-query", "embed-passages")
                else roots[0]["id"]
            )
        )
        for row in rows
    ):
        raise AuditFailure("trace_hierarchy_invalid")
    expected = {
        "retrieve-context": "RETRIEVER",
        "embed-query": "EMBEDDING",
        "embed-passages": "EMBEDDING",
        "generate-answer": "GENERATION",
    }
    for row in rows:
        if row.get("type") != expected.get(str(row.get("name")), "SPAN"):
            raise AuditFailure("observation_type_invalid")
    generations = [row for row in rows if row.get("name") == "generate-answer"]
    names = [row.get("name") for row in rows]
    if any(
        names.count(name) != 1
        for name in ("answer-question", "retrieve-context", "prepare-context")
    ):
        raise AuditFailure("trace_stages_incomplete")
    if generated and (
        names.count("validate-evidence") != 1 or names.count("recheck-authority") != 2
    ):
        raise AuditFailure("authority_validation_stages_incomplete")
    if len(generations) != int(generated):
        raise AuditFailure("generation_count_invalid")
    if any(row.get("input") or row.get("output") for row in rows):
        raise AuditFailure("metadata_only_masking_failed")
    if any(row.get("userId") or row.get("sessionId") for row in rows):
        raise AuditFailure("unexpected_identity_attribution")
    root_metadata = roots[0].get("metadata") or {}
    if not isinstance(root_metadata, dict) or not root_metadata.get("correlation_id"):
        raise AuditFailure("trace_metadata_incomplete")
    if generated and (not generations[0].get("model") or not generations[0].get("usageDetails")):
        raise AuditFailure("generation_attribution_incomplete")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--backend", choices=("bm25", "e5"), required=True)
    parser.add_argument("--project-env", action="store_true")
    parser.add_argument(
        "--with-provider",
        action="store_true",
        help="Allow one real Groq call on synthetic evidence.",
    )
    parser.add_argument("--output", type=Path, default=ROOT / "docs/langfuse-live-audit.md")
    args = parser.parse_args()
    telemetry = None
    failure = "missing_project_configuration"
    try:
        values = project_tracing_values(project_env=args.project_env)
        values["FOURGOATS_TRACING_ENABLED"] = "true"
        config = replace(TracingConfig.from_mapping(values), sample_rate=1.0, capture_content=False)
        key = project_groq_key(project_env=args.project_env) if args.with_provider else None
        if args.with_provider and not key:
            raise TracingConfigurationError("missing_project_generation_credential")
        environment = dict(os.environ) | {
            "LANGFUSE_PUBLIC_KEY": config.public_key,
            "LANGFUSE_SECRET_KEY": config.secret_key,
            "LANGFUSE_BASE_URL": config.base_url,
            "LANGFUSE_HOST": config.base_url,
        }
        # Discover the installed CLI schema/help in this environment before any reads.
        for arguments in (["schema", "--json"], ["observations", "list", "--help"]):
            execute(arguments, environment)
        if config.server_version:
            health = cli(["health", "get", "--json"], environment).get("body", {})
            actual_version = health.get("version") if isinstance(health, dict) else None
            match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", str(actual_version))
            if match is None or tuple(map(int, match.groups())) < (4, 59, 0):
                raise TracingConfigurationError("server_health_version_unverified_or_incompatible")
        telemetry = create_telemetry(config=config)
        if telemetry.status != "ready":
            raise TracingConfigurationError(telemetry.status)
        records = corpus()
        selected = (
            (records[0],)
            if args.with_provider
            else tuple(record for record in records if record.state.value == "withdrawn")
        )
        reader = ReferenceReader(selected)
        retriever = compose_retriever(
            args.backend,
            reader,
            RevisionScope(tuple(record.revision_identity for record in selected)),
            telemetry=telemetry,
        )
        request = AnswerRequest(
            RetrievalRequest(
                "picture profile" if args.with_provider else "quantum telescope",
                RequestContext(platform=Platform.ANDROID),
                AT,
                CONFIG.configuration_id,
                3,
            ),
            "en",
        )
        # The supported fixture is Arabic; use its original query without shell encoding.
        if args.with_provider:
            request = replace(
                request, retrieval=replace(request.retrieval, query="تغيير صورة الحساب")
            )
        GroundedAnswerService(
            retriever, reader, GroqGenerator(key, telemetry=telemetry), telemetry=telemetry
        ).answer(request)
        trace_id = telemetry.trace_id
        if (
            trace_id is None
            or re.fullmatch(r"[0-9a-f]{32}", trace_id) is None
            or not telemetry.flush()
        ):
            raise AuditFailure("trace_export_failed")
        # Ingestion is asynchronous; poll with a deadline and bounded pagination.
        deadline = time.monotonic() + 60
        rows: list[dict[str, Any]] = []
        while time.monotonic() < deadline:
            cursor = None
            rows = []
            for _ in range(4):
                arguments = [
                    "observations",
                    "list",
                    "--trace-id",
                    trace_id,
                    "--limit",
                    "100",
                    "--fields",
                    "core,basic,metadata,model,usage,io,trace_context",
                    "--json",
                ]
                if cursor:
                    arguments += ["--cursor", cursor]
                page, cursor = observations(cli(arguments, environment))
                rows.extend(page)
                if not cursor:
                    break
            if cursor:
                raise AuditFailure("audit_pagination_budget_exceeded")
            try:
                audit(rows, trace_id, generated=args.with_provider)
                break
            except RuntimeError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(2)
        audit(rows, trace_id, generated=args.with_provider)
        payload = json.dumps(rows, ensure_ascii=False)
        forbidden = [config.public_key, config.secret_key]
        if key:
            forbidden.append(key)
        forbidden += [record.artifact.content.decode("utf-8") for record in selected]
        if any(value and value in payload for value in forbidden):
            raise AuditFailure("sensitive_data_audit_failed")
        url = telemetry.backend.client.get_trace_url(trace_id=trace_id)
        if (
            not isinstance(url, str)
            or any(secret in url for secret in (config.public_key, config.secret_key))
            or not url.startswith(config.base_url + "/")
            or trace_id not in url
        ):
            raise AuditFailure("trace_url_invalid")
        args.output.write_text(
            "# Verified live Langfuse trace audit\n\n"
            f"Verified trace: {url}\n\nAudited current observation API rows: {len(rows)}. "
            f"Generation calls: {int(args.with_provider)}. Metadata-only capture. "
            "Synthetic repository reader; this does not establish "
            "live PostgreSQL or production quality.\n",
            encoding="utf-8",
        )
        print("Verified live trace: " + url)
        return 0
    except TracingConfigurationError as error:
        failure = error.category
    except AuditFailure as error:
        failure = error.category
    except Exception:
        failure = "unexpected_audit_failure"
    finally:
        if telemetry is not None:
            telemetry.shutdown()
    args.output.write_text(
        "# Langfuse live trace audit\n\nBlocked: " + failure + ". No trace URL has been verified. "
        "In-memory SDK evidence is separate from live delivery.\n",
        encoding="utf-8",
    )
    print("Live trace audit blocked: " + failure)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
