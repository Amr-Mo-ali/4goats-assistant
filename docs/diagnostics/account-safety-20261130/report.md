# Arabic account-safety diagnosis and configuration isolation - 2026-11-30

## Conclusion

The separate exact-case diagnostic reproduced the failure and captured **HTTP 400,
structured error.code=json_validate_failed, error.type=invalid_request_error**.
The previous successful English platform control returned HTTP 200 with the same
schema identity and generation settings. Both new attempts are charged; retries
and case reruns are zero, and the diagnostic budget is exhausted.

This proves a provider-reported JSON-output validation failure on the targeted repeat.
It was not the application's local answer validator: no draft reached validate_response.
It does not establish the provider's underlying internal reason, the rejected output,
or why this input triggered it. Neither Arabic language nor message text is used as
a causal explanation.

The original ten-attempt evaluation did not retain HTTP status or structured error
code. Its exact upstream detail cannot be recovered from GenerationContextRejected
alone. The new repeat is confirmation of the same visible failure pattern with stronger
evidence, not retroactive proof of every detail of the original response. Original
results remain five supported answers out of six and four unsupported abstentions
out of four; no failed result was converted to abstention or relabeled.

A demonstrated local defect was corrected: the adapter previously mapped every 400
response to GenerationContextRejected. It now maps only **400 plus the exact structured
error.code json_validate_failed** to the existing GenerationProviderFailure.
Unknown/malformed codes, message-only mentions, generic 400, 413 and 422 retain their
prior behavior. No response contract, schema, prompt, authority check, generation
setting, retry policy or usage metadata was changed.

## Trace from request to report

1. entrypoints.answer_cli.main loads the explicit exact-revision scope and captures
   the requested time/context/language. Bootstrap constructs BM25 and the persistent
   guarded PostgreSQL reader, plus the owned prompt/telemetry/provider dependencies.
2. GroundedAnswerService retrieves and builds bounded evidence. It validates the
   context size and performs a pre-send authority recheck. All six original supported
   cases included their expected source; no evidence-preparation failure is observed.
3. GroqGenerator resolves immutable numeric prompt v2 and compiles one snapshot.
   The actual SDK call uses openai/gpt-oss-20b, strict grounded_claims_v1 json_schema,
   temperature 0, max_completion_tokens 1024, low reasoning effort,
   include_reasoning=false, stream=false, n=1, no tools, and zero SDK/transport retries.
4. The SDK receives the provider HTTP status and decoded structured error body.
   Inspection of installed groq==1.7.0 confirms APIStatusError.body retains that
   decoded body. The existing adapter used only status_code for classification.
5. A status error retains only existing sanitized GenerationMetadata: configured
   model, safe request ID, elapsed time and prompt identity. Returned model/token
   usage are unavailable for the rejected request. Raw SDK exceptions, messages,
   failed_generation and reasoning do not escape as chained application exceptions.
6. The application throws a typed failure; its CLI prints a static exception category
   and returns exit 1. The local review records failed, not insufficient_evidence.
   Validation/post-draft authority stages never run for a provider rejection.

The new mapping reads the structured body solely to choose a static existing category;
it stores no body or new free-form diagnostic fields in application metadata.
The original error and the targeted pre-correction result remain untouched.

## Offline comparisons and falsified explanations

[Offline request comparison](offline-request-comparison.json) reconstructs structure
and byte accounting from the original frozen evidence and candidate asset without
printing or retaining a new request payload.

- All ten original generation cases share schema SHA-256
  2172b0e2334b0dcb088b5dc9db22092f0b303f3500947ddb6ed90f4826e6418f,
  prompt digest b9224d374fede5d77389009381b4e5ed592a51bab085666a2786fe6f8161d4de,
  two system/user messages and the same model/settings.
- The failed case has 1,850 application-context UTF-8 bytes against the 24,000-byte
  application limit. Original generation contexts ranged from 1,184 to 1,971 bytes,
  including successful contexts larger than this case. Local size rejection is
  therefore not supported.
- Actual diagnostic HTTP capture confirms 6,972 request bytes / 5,603 compiled-message
  bytes for safety-ar and 6,306 / 4,937 for platform. Both use strict=true and identical
  schema hashes. Bytes are not token counts; no provider context-limit diagnosis is
  inferred from byte length.
- A successful control with the identical schema/model parameters argues against
  universal request/schema incompatibility. It does not rule out provider behavior
  specific to particular data or generated output.
- The targeted structured code, HTTP response and request ID establish an upstream
  response rather than a transport timeout or missing credential. The metadata does
  not establish the provider's deeper root cause or a language-specific defect.
- Offline official-SDK/mock tests demonstrate that generic 400, 413 and 422 all mapped
  to the same old class. Such a mock proves translation ambiguity; it does not
  reproduce or explain an otherwise uncaptured provider response.

## Separate targeted live confirmation

The original Arabic question bytes, expected outcome/sources, approved corpus, exact
14-revision Arabic scope, candidate v2, timestamp, schema and model settings were copied
unchanged. The control is the existing English platform case using its exact 24-revision
scope. No full evaluation or LLM judge was run. [Frozen diagnostic cases](cases.json).

| Case | Actual status/code | Accepted-image outcome | Attempts | Retrieved trace |
| --- | --- | --- | --- | --- |
| safety-ar | 400 / json_validate_failed | failed (GenerationContextRejected) | 1 | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/e8df9ea7eb51b2e7acaf0ea3fd77239d) |
| platform | 200 / None | answered | 1 | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/1641a4dc9fe6cb594b54c7fec3ba438f) |

These two calls used the unchanged accepted integration image **before** the mapper
patch. No third request was made after correction. The patched worktree adapter was
verified offline through the actual SDK/mock boundary, including inside the existing
integration image with only that corrected file mounted read-only and networking off.
No production/runtime image tag was replaced or deployed.

Both traces have numeric prompt v2 linkage, one generation observation, correct
parent/stage structure, metadata-only privacy and owned lifecycle completion.
The failed trace has five observations and no reported token usage; the successful
control has seven observations and actual usage matching its returned metadata.
No missing usage is replaced with a zero-token/cost claim. See trace-audits.json.

Only diagnostic allowlists are retained: numeric HTTP status, recognized code/type,
validated request identifier, request/schema identity and size summaries. No raw
provider message, failed-generation body, full evidence dump, credential or reasoning
was printed or retained by the diagnostic capture. Targeted result artifacts were
minimized after trace inspection to selected IDs/offsets/hashes/sizes, omitting full
evidence text; the original evaluation artifacts were not changed. Failed and uncertain attempts count
against the separate limit-two ledger. The original limit-ten ledger is unchanged.

## Configuration isolation

Observed historical fact: E:/4goats-assistant/.env changed hash during the prior run.
No writer can be identified from that observation or timestamps alone. Its current
contents were captured by hash at the start of this diagnosis and preserved unchanged.
No restoration, process termination or global environment change was attempted.

Demonstrated dependency evidence:
- The original task's cached host driver computes ROOT from its location under
  E:/4goats-assistant-setup/.cache, asserts credentials.ROOT and telemetry.PROJECT_ROOT
  match that checkout, uses cwd=ROOT, and enables the setup project-file loader explicitly.
- The retained provenance reports all 121 accepted package sources and 39 locked
  distribution versions matched inside the accepted integration image. No module
  import from the original checkout is indicated.
- A fresh audited loader probe ran from E:/4goats-assistant as its working directory.
  Both actual .env reads still resolved to E:/4goats-assistant-setup/.env. No original
  .env credential read occurred. Effective required sources remain setup_project_file,
  with no process override; no credential values are reported.
- Child credentials are passed by name through a copied per-child environment.
  Container binds are setup pgpass, setup scripts, setup reviewed scope assets and the
  task's report/manifest paths. Neither original nor setup .env is mounted into the
  container. The CLI is invoked without --project-env.
- An offline container probe confirms installed-wheel PROJECT_ROOT is
  /opt/venv/lib/python3.12, with no .env there; without project-file opt-in, loaders
  read process variables only. No fallback path reaches a host checkout.
- The cached driver's write paths and prior command inspection identify report,
  cache and task-owned temporary outputs; original .env appeared only in protection
  hash reads. This shows no demonstrated evaluation dependency on or write to that
  original file; it does not identify an external writer.

[Configuration evidence](configuration-isolation.json) and the synthetic isolation
regressions cover cwd independence, explicit file opt-in, process precedence and
file-free loading without opt-in. Both actual .env files and protected settings stayed
unchanged during this diagnosis. Attribution of the earlier original-file change
remains unknown.

## Correction, regression and verification

Changed application symbol: modules.answering._adapters.groq.GroqGenerator.generate,
APIStatusError translation only. It now distinguishes the observed structured JSON
validation code from context rejection while preserving the existing generic mapping.
No new exception, public DTO field or validation path was introduced.

Before correction, the actual-SDK/mock regression for HTTP400/json_validate_failed
failed by raising GenerationContextRejected; the five generic/message-only/malformed
control fixtures passed. After correction all six passed. Request count remains one,
transport closes, exception chains remain empty, and safe request/prompt/latency
metadata survives without synthetic private/failed-generation values.

Fresh affected verification:
- 116 passed: generation SDK/mock tests, observability, CLI, grounding, previous
  evaluation budgets and new diagnostic/isolation tests (4.16 seconds).
- Ruff lint passed; format check reported 225 files already formatted.
- mypy passed for 121 source files; architecture imports/public contracts/cycles passed.
- Offline Linux container check exercised the corrected adapter with one mock HTTP400
  response and process-only synthetic configuration; networking was disabled.
- Persistent guarded before/after bindings match, final catalog counts remain exactly
  38 published records, and the same PostgreSQL container is healthy with no host port.
- All 47 original evaluation artifact files were verified byte-for-byte unchanged.

The earlier 693 pure/128 Docker PostgreSQL acceptance results remain carried evidence
for unchanged database/domain paths, not fresh full-suite results. Neither live replay
is claimed as verification of the patched adapter; no diagnostic budget remains.

## Limits and retained state

This correction improves error classification; it does not make rejected provider
output valid and is not an upstream workaround. Underlying provider behavior remains
an external investigation item. Candidate v2, remote labels, schema, corpus, retrieval,
expected outcomes, original Arabic question bytes, content and style were not tuned.

The original evaluation's sparse upload guidance and formal Arabic register remain
known quality gaps; four lexical-match cases remain visible. No new answer-quality
claim follows from this diagnostic control.

Setup remains at c4f5824 on codex/managed-prompts-and-corpus with an empty index.
The adapter/test correction and separate diagnostic/report/tooling changes remain
unstaged/uncommitted; all previous report/tooling work and fixture status flags remain.
Original main and architecture remain at 170f4b3 with unchanged tracked/index content.
The persistent fourgoats-setup-dev_pgdata volume and all 38 bindings remain intact.
No stage, commit, merge, push, deployment, worker, publication, ingestion, withdrawal,
schema initialization, database recreation, model load or download occurred.

## Official documentation and observed evidence

- [Groq structured outputs](https://console.groq.com/docs/structured-outputs): the chosen
  model supports strict mode; provider JSON validation can be an HTTP400 failure class.
  Documentation's strict-mode guarantees do not erase this run's observed error.
- [Groq error reference](https://console.groq.com/docs/errors): a structured error object
  and status are distinct pieces of evidence; 413 and 422 have different documented uses.
- [Official Groq SDK exceptions](https://github.com/groq/groq-python/blob/main/src/groq/_exceptions.py):
  APIStatusError exposes response/status and APIError.body. The pinned installed 1.7.0
  implementation was also inspected rather than assuming current main is identical.

The diagnosis uses actual structured fields and SDK behavior, not an exception name,
question language, diagnostic-message substring or undocumented failed-generation body.
