# Generation classification checkpoint acceptance - 2026-11-30

## Verdict

Accepted: HTTP400 with the exact structured body.error.code json_validate_failed maps
to existing GenerationProviderFailure. All other mappings, public contracts, metadata,
authority checks, response validation, exception hygiene and zero retries remain intact.
The failure stays exit 1 with no delivered answer or abstention.

Standards review found no documented boundary violation or blocking design issue.
Spec review found no blocker in the classification change. A related diagnostic-tool
redaction gap was demonstrated with an offline transport-level failing test and fixed:
its existing request-ID filter now receives the configured project secrets. No actual
retained artifact leak was observed. No request/prompt/schema redesign was introduced.

## Actual outgoing request contract

The offline probe executes the real pinned official SDK and captures only structure
at MockTransport. The prior sanitized safety/control HTTP captures agree.

- Model openai/gpt-oss-20b supports the selected structured-output mode.
- response_format.type is json_schema; strict is explicitly present and true.
- Schema SHA-256 is 2172b0e2334b0dcb088b5dc9db22092f0b303f3500947ddb6ed90f4826e6418f.
- Root and both nested object definitions require every declared property and set
  additionalProperties=false. All local references resolve; arrays, enums, strings
  and $defs/$ref match the documented strict subset.
- stream=false, tool_choice=none, no tools field, n=1 and max_completion_tokens=1024.
  Application semantic/size checks remain local and unchanged.
- This matches the established intended strict contract in the existing adapter and
  official-SDK transport test. No strict flag was enabled or inferred from a default.
  Missing/false/true flags are distinguished by the audit helper, not conflated.
- No additional request-contract defect is demonstrated. A valid structural audit
  cannot prove provider reliability or recover the original missing diagnostics.

See [sanitized structural capture](generation-request-contract.json) and
[Groq's current official structured-output documentation](https://console.groq.com/docs/structured-outputs)
for model/mode support, closed-object/required-field rules and supported references.
No messages, evidence, credentials or failed-generation bodies are logged by the probe.

## Evidence and regression provenance

Original evaluation evidence remains unchanged: supported answers 5/6, unsupported
abstentions 4/4, one account-safety failure; it is not replaced with a post-fix success.
The later two diagnostic calls used the prior image: exact Arabic case failed with
HTTP400/json_validate_failed and the control succeeded. Those budgets remain exhausted.
No new provider/export request is authorized or made for this checkpoint.

Fresh affected verification covers the actual SDK/mock mapping, generic/malformed and
message-only controls, retained sanitized metadata, empty exception chains, one request,
closed transport, CLI exit-one/no-answer behavior, evaluation budgets, trace audits and
configuration isolation. The new diagnostic redaction regression failed before and
passed after the filter was wired at the transport call site.

The original 693 pure/128 Docker PostgreSQL checks and earlier live traces are carried
evidence for unchanged code, not rerun results. Current focused test counts/commands
are in generation-classification-checks.json.

## Versioned image verification

After this local commit, build a distinct tag from its exact archived Git tree:

    docker --context desktop-linux build --network=none --target integrations --label org.opencontainers.image.revision=COMMIT_SHA -t fourgoats-assistant:integration-COMMIT12 -

The implementation streams git archive for that commit as build context. Existing
Dockerfile image digests, uv.lock and hash-pinned build dependencies are used. The
accepted setup-integrations/setup-core tags remain unchanged. Registry metadata/base
resolution is separate from provider/export traffic; RUN installation has networking
disabled and uses the existing locked cache. No model artifacts are included.

Run the packaged probe with no network, no secrets and only its read-only script bind:

    docker --context desktop-linux run --rm --read-only --network none --mount type=bind,source=ABSOLUTE_PROBE_PATH,target=/verify.py,readonly IMAGE_ID python /verify.py

The probe must demonstrate one mock HTTP400/json_validate_failed request becoming
GenerationProviderFailure, sanitized metadata, empty chains, closed transport and
no retries. Verify all installed application file hashes against the committed Git
tree, all installed versions against uv.lock, UID/Python and the revision label.
A new image tag alone is not provenance.

The observed post-commit image identity and these offline results are retained in
ignored .cache/generation-checkpoint/image-verification.json and reported in the
handoff; no self-referential commit/image identity is embedded into this source commit.

## Runtime selection, retained resources and limits

The runbook's answerImage variable explicitly selects an image. Set it to the new
versioned tag before constructing the answer argument array. Only --help is executed
for this checkpoint; --live would require separate authorization.

The normal default still selects fourgoats-assistant:setup-integrations. Compose and
the running development database are unchanged. Building/verifying a new image does
not deploy it, update normal selection or recreate PostgreSQL.

All 38 persistent bindings and the current protected configuration are preserved.
The original .env change from the earlier evaluation still has unknown attribution;
current bytes are not restored or modified. Both accepted checkouts stay unchanged.
Temporary per-case scope and started-marker files remain locally preserved outside
the index; sanitized frozen manifests/ledgers/results/reports are checkpointed.

The patch improves local error classification, not upstream generation reliability.
The original provider response did not retain status/code, and the targeted repeat's
code does not reveal its internal root cause. No post-fix live success, new answer-quality
claim, Egyptian-register fix or upload-guidance improvement is asserted.
