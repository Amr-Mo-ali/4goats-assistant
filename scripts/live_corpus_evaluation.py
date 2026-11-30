"""Observe the accepted answer CLI in a container; no application policy is replaced.

Evaluation-only hooks observe CLI composition/rendering, wrap its existing Groq HTTP
transport to enforce a durable request cap, and count actual prompt SDK calls.
The CLI still owns its service construction, validation, rendering and SDK shutdown.
"""

import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import sys
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import httpx

from fourgoats_assistant.bootstrap.prompts import PromptConfig, compose_prompts
from fourgoats_assistant.bootstrap.telemetry import create_telemetry
from fourgoats_assistant.entrypoints import answer_cli
from fourgoats_assistant.modules.answering.contracts import AnswerError, PromptUnavailable

ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


class LiveCallBudgetExceeded(RuntimeError):
    pass


def write_json(path: Path, value: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def record_http_attempt(path: Path, case_id: str) -> None:
    state = json.loads(path.read_bytes())
    if (
        case_id not in state["reserved_cases"]
        or len(state["http_attempts"]) >= state["limit"]
        or any(row["case_id"] == case_id for row in state["http_attempts"])
    ):
        raise LiveCallBudgetExceeded()
    state["http_attempts"].append({"case_id": case_id, "sequence": len(state["http_attempts"]) + 1})
    # Sequential one-case processes only; durable write precedes the first network byte.
    write_json(path, state)


class BudgetTransport(httpx.HTTPTransport):
    def __init__(self, ledger: Path, case_id: str) -> None:
        super().__init__(retries=0, trust_env=False)
        self.ledger, self.case_id = ledger, case_id

    def handle_request(self, request):
        if request.method != "POST" or str(request.url) != ENDPOINT:
            raise LiveCallBudgetExceeded()
        record_http_attempt(self.ledger, self.case_id)
        return super().handle_request(request)


class ObservedPrompts:
    def __init__(self, provider, pin):
        self.provider, self.pin = provider, pin
        self.calls = 0
        self.identities = []

    def resolve(self):
        self.calls += 1
        snapshot = self.provider.resolve()
        identity = snapshot.identity
        self.identities.append(asdict(identity))
        if (
            identity.source != "langfuse"
            or identity.fallback
            or identity.name != self.pin["name"]
            or identity.version != self.pin["version"]
            or identity.digest != self.pin["digest"]
        ):
            raise PromptUnavailable()
        return snapshot


def evidence_rows(context):
    return [
        {
            "source_id": source.source_id,
            "document_id": source.passage.chunk.document_id,
            "revision": source.passage.chunk.revision,
            "chunk_id": source.passage.chunk.chunk_id,
            "chunk_start_byte": source.passage.chunk.start_byte,
            "chunk_end_byte": source.passage.chunk.end_byte,
            "text": source.passage.chunk.text,
        }
        for source in context.sources
    ]


def result_record(answer, rendered):
    sources = {source.source_id: source for source in answer.evidence.sources}
    claims = []
    for claim in answer.response.claims:
        references = []
        for reference in claim.references:
            chunk = sources[reference.source_id].passage.chunk
            start = chunk.text.encode("utf8").find(reference.quote.encode("utf8"))
            if start < 0:
                raise ValueError("Validated quote missing")
            references.append(
                {
                    "document_id": chunk.document_id,
                    "revision": chunk.revision,
                    "chunk_id": chunk.chunk_id,
                    "quote": reference.quote,
                    "quote_start_byte": chunk.start_byte + start,
                    "quote_end_byte": chunk.start_byte
                    + start
                    + len(reference.quote.encode("utf8")),
                    "chunk_start_byte": chunk.start_byte,
                    "chunk_end_byte": chunk.end_byte,
                }
            )
        claims.append({"text": claim.text, "references": references})
    return {
        "outcome": answer.response.outcome.value,
        "final_answer": rendered,
        "clarification": answer.response.clarification,
        "claims": claims,
        "selected_evidence": evidence_rows(answer.evidence),
        "generation": asdict(answer.generation) if answer.generation is not None else None,
    }


def preflight(output: Path):
    owner = create_telemetry(prompt_management=True)
    try:
        if owner.status != "ready":
            raise PromptUnavailable()
        configuration = PromptConfig.from_mapping(dict(os.environ))
        snapshot = compose_prompts(configuration, owner).resolve()
        identity = snapshot.identity
        if identity.version != 2 or identity.source != "langfuse" or identity.fallback:
            raise PromptUnavailable()
        sdk = owner.backend.client.get_prompt(
            identity.name,
            version=2,
            type="chat",
            cache_ttl_seconds=60,
            max_retries=0,
            fetch_timeout_seconds=3,
        )
        sample = '{"question":"{{request_json}} stays data","untrusted_evidence":[]}'
        assert sdk.compile(request_json=sample) == snapshot.compile(sample)
        write_json(
            output,
            {
                "name": identity.name,
                "version": 2,
                "digest": identity.digest,
                "source": "langfuse",
                "fallback": False,
                "sdk_application_compile_equal": True,
            },
        )
    finally:
        owner.shutdown()


def run_case(manifest: Path, pin_path: Path, report_directory: Path, case_id: str):
    frozen = json.loads(manifest.read_bytes())
    pin = json.loads(pin_path.read_bytes())
    case = next(row for row in frozen["cases"] if row["id"] == case_id)
    marker = report_directory / (case_id + ".started")
    with marker.open("x", encoding="ascii") as stream:
        stream.write(hashlib.sha256(manifest.read_bytes()).hexdigest())
    scope = case.get("scope", frozen["scopes"][case["language"]])
    scope_path = report_directory / (case_id + ".scope.json")
    write_json(scope_path, scope)
    row = {
        "case_id": case_id,
        "prompt_get_calls": 0,
        "prompt_resolutions": 0,
        "force_flush_results": [],
        "selected_evidence": [],
    }
    owned = []
    transports = []
    original_factory = answer_cli.create_telemetry
    original_compose = answer_cli.compose_answer_service
    original_render = answer_cli.render_answer

    def factory(*args, **kwargs):
        owner = original_factory(*args, **kwargs)
        owned.append(owner)
        if owner.status != "ready":
            raise PromptUnavailable()
        getter = owner.backend.client.get_prompt
        force_flush = owner.backend.provider.force_flush

        def get_prompt(*args, **kwargs):
            row["prompt_get_calls"] += 1
            return getter(*args, **kwargs)

        def flush(*args, **kwargs):
            result = force_flush(*args, **kwargs)
            row["force_flush_results"].append(bool(result))
            return result

        owner.backend.client.get_prompt = get_prompt
        owner.backend.provider.force_flush = flush
        return owner

    def compose(*args, **kwargs):
        service = original_compose(*args, **kwargs)
        generator = service.generator
        transport = BudgetTransport(report_directory / "budget.json", case_id)
        transports.append(transport)
        # This is the existing adapter's optional test/audit transport seam.
        generator._transport = transport
        prompts = ObservedPrompts(generator.prompts, pin)
        generator.prompts = prompts
        generate = generator.generate

        def observed_generate(context):
            row["selected_evidence"] = evidence_rows(context)
            try:
                draft = generate(context)
                row["generation"] = asdict(draft.metadata)
                return draft
            except AnswerError as error:
                row["failure_class"] = type(error).__name__
                if error.generation is not None:
                    row["generation"] = asdict(error.generation)
                raise
            finally:
                row["prompt_resolutions"] = prompts.calls
                row["resolved_prompts"] = prompts.identities

        generator.generate = observed_generate
        return service

    def render(answer):
        output = original_render(answer)
        row.update(result_record(answer, output))
        return output

    argv = [
        "fourgoats-answer",
        "--backend",
        "bm25",
        "--live",
        "--scope-file",
        str(scope_path),
        "--configuration-id",
        frozen["configuration_id"],
        "--schema",
        "fourgoats_publications",
        "--question",
        case["question"],
        "--language",
        case["answer_language"],
        "--platform",
        case["context"]["platform"],
        "--at",
        frozen["frozen_at"],
    ]
    if case["context"].get("version") is not None:
        argv += ["--version", case["context"]["version"]]
    stdout, stderr = io.StringIO(), io.StringIO()
    started = perf_counter()
    try:
        with (
            patch.object(sys, "argv", argv),
            patch.object(answer_cli, "create_telemetry", factory),
            patch.object(answer_cli, "compose_answer_service", compose),
            patch.object(answer_cli, "render_answer", render),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            row["application_exit_code"] = answer_cli.main()
    except Exception as error:
        row.update(application_exit_code=1, failure_class=type(error).__name__)
    finally:
        for owner in owned:
            owner.shutdown()
        for transport in transports:
            transport.close()
    if row["application_exit_code"]:
        found = re.search(r"Answer attempt failed: ([A-Za-z][A-Za-z0-9]*)", stderr.getvalue())
        if found:
            row["failure_class"] = found.group(1)
    row["elapsed_seconds"] = perf_counter() - started
    row["trace_id"] = owned[0].trace_id if owned else None
    row["telemetry_status"] = owned[0].status if owned else "not_created"
    row["owned_http_closed"] = bool(owned and owned[0].backend.http.is_closed)
    row["outcome"] = row.get("outcome", "failed")
    write_json(report_directory / (case_id + ".result.json"), row)
    print(
        json.dumps(
            {
                key: row[key]
                for key in ("case_id", "outcome", "application_exit_code", "prompt_get_calls")
            }
        )
    )
    return row["application_exit_code"]


def audit_case_trace(rows, result, case, pin, secrets=()):
    """Check actual observations, including the shortened typed-failure graph."""
    from collections import Counter

    from scripts.verify_tracing import AuditFailure, audit

    trace = result["trace_id"]
    generated = bool(result["http_attempts"])
    failed = bool(result["application_exit_code"])
    try:
        audit(rows, trace, generated=generated)
    except AuditFailure as error:
        # The accepted audit expects a successful validation/authority suffix.
        # A provider rejection correctly ends after its single pre-send check.
        if not (
            failed and generated and error.category == "authority_validation_stages_incomplete"
        ):
            raise
    expected = {"answer-question": 1, "retrieve-context": 1, "prepare-context": 1}
    if generated:
        expected.update({"generate-answer": 1, "recheck-authority": 1 if failed else 2})
        if not failed:
            expected["validate-evidence"] = 1
    if Counter(row.get("name") for row in rows) != Counter(expected):
        raise AuditFailure("case_stage_counts_invalid")
    if any(row.get("userId") or row.get("sessionId") for row in rows):
        raise AuditFailure("unexpected_identity_attribution")
    if any(row.get("input") or row.get("output") for row in rows):
        raise AuditFailure("metadata_only_masking_failed")
    roots = [row for row in rows if row.get("name") == "answer-question"]
    if not (roots[0].get("metadata") or {}).get("correlation_id"):
        raise AuditFailure("trace_metadata_incomplete")
    serialized = json.dumps(rows, ensure_ascii=False)
    forbidden = [*secrets, case["question"]]
    forbidden.extend(source["text"] for source in result.get("selected_evidence", []))
    forbidden.extend(claim["text"] for claim in result.get("claims", []))
    forbidden.extend(
        reference["quote"]
        for claim in result.get("claims", [])
        for reference in claim["references"]
    )
    if any(value and value in serialized for value in forbidden):
        raise AuditFailure("sensitive_data_audit_failed")
    if re.search(r'"(?:reasoning|reasoning_content|messages|untrusted_evidence)"\s*:', serialized):
        raise AuditFailure("unexpected_payload_field")
    generations = [row for row in rows if row.get("name") == "generate-answer"]
    if not generations:
        return {"usage": "not_applicable", "prompt_link": "not_applicable"}
    observation = generations[0]
    if (
        observation.get("promptName") != pin["name"]
        or observation.get("promptVersion") != pin["version"]
    ):
        raise AuditFailure("prompt_link_mismatch")
    metadata = result.get("generation") or {}
    if observation.get("model") != (
        metadata.get("returned_model") or metadata.get("configured_model")
    ):
        raise AuditFailure("model_attribution_mismatch")
    expected_usage = {
        key: metadata[field]
        for key, field in (
            ("input", "prompt_tokens"),
            ("output", "completion_tokens"),
            ("total", "total_tokens"),
        )
        if metadata.get(field) is not None
    }
    if (observation.get("usageDetails") or {}) != expected_usage:
        raise AuditFailure("usage_attribution_mismatch")
    return {
        "usage": "matches_provider_metadata" if expected_usage else "unavailable_on_failed_request",
        "prompt_link": "numeric_version_verified",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-output", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--pin", type=Path)
    parser.add_argument("--report-directory", type=Path)
    parser.add_argument("--case-id")
    args = parser.parse_args()
    if args.preflight_output is not None:
        preflight(args.preflight_output)
        print("Candidate numeric version and compile verified; zero Groq calls.")
        return 0
    return run_case(args.manifest, args.pin, args.report_directory, args.case_id)


if __name__ == "__main__":
    raise SystemExit(main())
