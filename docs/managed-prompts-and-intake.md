# Managed prompts and reviewed source intake

This slice adds optional managed chat prompts and offline editorial intake.
Prepared customer sources remain blocked; no production prompt is promoted.

## Prompt inventory and ownership

The former GroqGenerator system policy is the exact bundled grounded-answer/1
policy in answering's application implementation. Its hash is frozen by regression.
System/user roles, request JSON serialization, grounded-claims/1 schema, model
openai/gpt-oss-20b, 1024 completion limit, provider flags, official endpoint, timeout
bounds and zero retries remain unchanged. No model change was necessary.

Answering owns the SDK-free PromptProvider and immutable PromptSnapshot contracts.
The Langfuse adapter accepts system then user messages and exactly one request_json
variable in double braces. It compiles with pre-serialized EvidenceContext.payload
in one pass. Inserted braces and embedded instructions remain data.

Bootstrap composes the configured answer CLI. Direct GroqGenerator callers, the
existing Step 06 evaluation and synthetic tracing audit use the bundled baseline
unless a prompt provider is explicitly injected. There is no HTTP answering endpoint.
The evaluation reporter now recursively serializes the optional prompt identity;
its frozen cases and labels are unchanged.

GenerationMetadata.prompt records name, actual numeric remote version or bundled
identity, template digest, source and fallback status. Legacy prompt_version remains
grounded-answer/1 for bundled use and records name/version for remote use. The
infrastructure observation adapter links that selected version to the actual
generation, including when a label changes during the Groq call. Exports contain
identity metadata, not compiled messages, raw evidence, rejected drafts or reasoning.
Existing privacy masking and optional sanitized final-answer capture remain.

## Configuration

The existing allowlisted project/process loader supplies prompt settings. The answer
CLI's --project-env opts into this checkout's .env. Process values override project
file values. Prompt configuration is captured once during CLI composition. Application
code does not mutate process-global environment. No actual .env was written or copied.

| Variable | Meaning |
| --- | --- |
| FOURGOATS_GROQ_API_KEY | Explicit project Groq key; ambient GROQ_API_KEY is ignored. Existing opt-in project-file fallback remains. |
| FOURGOATS_PROMPT_SOURCE | bundled (default) or langfuse |
| FOURGOATS_PROMPT_NAME | Defaults to 4goats/grounded-answer |
| FOURGOATS_PROMPT_LABEL | Explicit staging or baseline selector, for example |
| FOURGOATS_PROMPT_VERSION | Positive numeric pin; label must be absent/empty |
| FOURGOATS_TRACING_ENABLED | Existing independent flag; default false |
| LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_BASE_URL | Required project configuration for remote prompts or tracing |
| LANGFUSE_SERVER_VERSION | Existing self-hosted compatibility confirmation |
| LANGFUSE_SAMPLE_RATE, FOURGOATS_TRACE_CONTENT, FOURGOATS_ENVIRONMENT, FOURGOATS_APP_RELEASE | Existing validation retained; metadata-only capture remains default |

Remote label/version selectors are mutually exclusive and explicit; latest is rejected.
Production may only be selected explicitly by a separately reviewed deployment.
Nothing in this slice creates or moves a production label.

With both integrations disabled, startup imports no Langfuse adapter or optional
observability SDK and creates no Langfuse client. Groq execution remains independently
opt-in, as before. Remote prompts with tracing off use one owned Langfuse 5.2.0 client without
an OTLP exporter/session or observations. Tracing on shares that same client.
The process/project ownership guard remains, including refusal of a second owner
after shutdown because SDK resources are cached. Existing offloaded HTTP lifecycle,
cancellation policy, five-second bounded shutdown, independent cleanup attempts,
inherited-header protections and effective HTTP environment attribution remain.
The synchronous CLI owns shutdown in finally.

## Resolution, cache and fallback

One immutable snapshot is resolved per generation, outside database transactions,
after retrieval and pre-generation source checks. No eligible evidence or withdrawn
sources cause zero prompt fetches and zero generation calls.

Fetches have a three-second timeout and zero SDK retries. Label reads use TTL zero
for fresh lookup. Immutable numeric pins use the SDK's 60-second cache. Langfuse
uses stale-while-revalidate: TTL is NOT a maximum staleness guarantee. A cached pinned
snapshot may survive failed background refreshes. Actual used version/hash is recorded;
cache reuse does not establish a fresh authentication/server check. Verify cold fetches
in a fresh process.

Only typed network/transport/timeouts select the compatible bundled baseline with
source=bundled and fallback=true. Authentication, missing labels/versions, rate limits,
server errors and malformed/incompatible templates fail with sanitized PromptUnavailable.
A fallback is not a passing pinned-version verification. Remote config is ignored
in full; it cannot change models, schema, destinations, credentials, tools or budgets.

## Prepared remote objects

docs/prompts/baseline.json contains the exact original chat policy with a stable baseline
label. candidate.json contains the supplied proposed policy, adapted to the actual
ar-EG/en language and claims/outcome contract, with a separate user-data wrapper.
These are authoring payloads, not remote objects or a default policy change. Neither
contains compiled per-user messages.

Remote operations are blocked by missing project configuration. After configuration,
use the installed official Langfuse skill's documentation and CLI schema-discovery
workflow: discover api __schema, then resource/action help; inspect the deployed
self-hosted API/version rather than inferring it from the installed SDK.
List/read existing versions of this exact project name and inspect type, content
and labels. Reuse exact matching chat content. Reconcile a lost create acknowledgement
by readback before another write; never blindly create a duplicate. Do not overwrite
a text prompt or unrelated object. Create baseline and staging candidate only, then
record observed numeric versions after readback/compilation. Production label moves
are outside this slice. A tested-label move is an explicit later promotion operation,
never application startup behavior.

No seed command ran and no remote IDs/versions were observed. The existing Step 06
evaluation may exceed this task's four-call limit; it is not the bounded live check.
A credentialed follow-up must cap total actual Groq attempts at four, use disposable
approved synthetic evidence, test grounded/unsupported/no-evidence requests, flush the
owned lifecycle and retrieve the actual trace through current CLI/API discovery.
No-evidence must consume zero calls. In-memory export is not live delivery or semantic
quality verification.

## Source review and publication

Actual bundle: E:/4goats-assistant-inputs/4goats-setup-handoff. The extra dated directory
in the supplied path did not exist. All four raw hashes and sizes matched the inventory.
Raw files remain external and unchanged. Duplicate uploads are reported in the supplied
inventory; those copies were absent here and were not freshly compared. Exact-byte
duplicate detection is separately tested.

source-intake/corpus.json is a validated sidecar with four raw digests, 18 worksheet
units, and nine small qualified topic derivatives. Each derivative has file/line
mappings, transformations, status and blockers, with no fabricated reviewer.
dry-run.json reports IDs/digests/statuses without document bodies. evaluation-draft.json
contains six separate, unverified question/source proposals, preserving frozen fixtures.

Backend commands, Flutter engineering/authentication/local-machine history, raw prompts,
design schemas, conversation examples and internal notes are excluded from factual
retrieval. Repeated FAQ facts inherit pending status; absence of a warning does not
approve them. Unselected raw sections are not indexed. Pricing, entitlements, refund/
privacy promises, planned chat/groups, guardians, role-changing and support placeholders
remain held.

Flutter 0.0.10+5 is repository-snapshot evidence, not confirmed store/Shorebird deployment.
Role/navigation drafts remain held: RequestContext cannot enforce role eligibility and
deployed platform/release mapping is missing. English route descriptions were used
without repairing damaged raw Arabic labels. No global re-encoding or chunk algorithm
change was made.

knowledge.api.prepare_reviewed_artifact requires a reviewed derivative without blockers,
a matching reviewer, approval bound to the full draft digest, and the existing validated
DocumentMetadata with approved/public status and matching title. Editorial approval is
trusted caller input, not a signature or replacement for publisher authorization.
Persist complete owner/department/revision/language/classification, applicability and
fixed effective intervals with the approval. Unknown applicability stays unknown; no
date or version-independent scope is invented.

Prepared artifacts use existing PublicationService.publish with a trusted authorized
actor, followed by ChunkIngestionService.ingest using the published identity. Inspect
a retry's publication state: withdrawal remains withdrawal and ingestion rejects it.
Do not bypass services, write tables directly or reopen source_ref. Full-binding CAS,
byte hashes, transactions, guarded reads and budgets are unchanged. Preparation does
no storage I/O. The offline script has no publication mode:
.venv/Scripts/python.exe scripts/review_source_intake.py --bundle E:/4goats-assistant-inputs/4goats-setup-handoff --output docs/source-intake/dry-run.json

All 18 worksheet rows and all nine drafts remain blocked. Zero real documents were
published or ingested. Remaining inputs include approved product wording, mobile
platform/release mapping, role eligibility, metric definitions, policy owners,
support workflow/contacts and complete publication metadata.

## Verification boundaries

See setup-verification.md for final commands/results. Source intake adds preparation
only. Storage adapters, SQL, schemas and publication/ingestion/guarded-read implementations
are unchanged; accepted PostgreSQL evidence is carried, not fresh for this slice.
Real-E5 evidence remains carried. No model was loaded.

Live Groq, Langfuse prompt read/write/authentication/export retrieval, deployed server
compatibility, Docker, real-corpus semantic quality and production capacity are unverified.

Initial Git checkout converted four examples/documents Markdown files to CRLF, causing
the existing frozen source identity guard to fail. Exact accepted Git blob bytes were
restored in this task worktree only, leaving fixtures/labels and index unchanged.
The same frozen guard then passed for 12 records. The original checkout was untouched.

## Documentation consulted

Current official references:
[Langfuse caching](https://langfuse.com/docs/prompt-management/features/caching),
[prompt linkage](https://langfuse.com/docs/prompt-management/features/link-to-traces),
[Python SDK](https://github.com/langfuse/langfuse-python), and
[Groq structured outputs](https://console.groq.com/docs/structured-outputs).
Groq currently lists openai/gpt-oss-20b for strict mode, so the approved model remains.
Context7 did not have indexed 5.2.0 documentation and served current SDK docs;
the installed locked 5.2.0 implementation and actual SDK/mock tests established the
used signatures, tagged chat shape, cache, tracing-disabled prompt API and linkage.
These checks do not establish deployed-server compatibility.


## Review follow-up and safe smoke procedure

The follow-up review restored the Arabic company overview derivative, which had
literal question marks from an earlier shell encoding error. It is now stored as
UTF-8 with its draft qualifier, original source spans and unchanged blockers.
The transformation record and dry-run digest were updated. This is a derivative
repair only; all four raw sources are unchanged, and no publication was authorized.

The earlier execution history called the server entry point with --help in argv.
That entry point unconditionally dispatches uvicorn.run; it has no help parser.
The retained initial log confirms startup and the final log confirms intercepted
dispatch; no original driver file was retained. This was a smoke-procedure error,
not a demonstrated application defect. Do not execute fourgoats-assistant --help
as an offline smoke check. Use these service-free commands from this worktree:

    .venv/Scripts/python.exe -m pytest tests/test_architecture.py::test_public_imports_are_inert_and_sdk_free tests/test_architecture.py::test_server_entry_point_smoke_intercepts_runner -q
    .venv/Scripts/fourgoats-answer.exe --help
    .venv/Scripts/fourgoats-catalog-schema.exe --help

The server dispatch test injects a fake uvicorn module before invoking main, verifies
the expected runner arguments and never imports or executes the real runner.
No server behavior was changed.

### Exact local configuration steps for blocked live verification

The follow-up presence check found no .env in E:/4goats-assistant-setup. The original
project's opt-in loader also reports the four required values absent. No authenticated
request was attempted; this is missing configuration, not an authentication failure.

1. In E:/4goats-assistant-setup, create/edit a local .env using the variable names
   in .env.example. Enter the actual project-specific FOURGOATS_GROQ_API_KEY,
   LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY and LANGFUSE_BASE_URL locally. Do not
   copy another project's keys or put values in command arguments or chat.
   The original checkout's .env is not read automatically by this worktree.
2. For the bounded live check, set FOURGOATS_PROMPT_SOURCE=langfuse,
   FOURGOATS_PROMPT_NAME=4goats/grounded-answer and FOURGOATS_PROMPT_LABEL=staging.
   Leave FOURGOATS_PROMPT_VERSION absent/empty. Once numeric versions have been
   observed, a numeric pin requires clearing the label.
3. Set FOURGOATS_TRACING_ENABLED=true, FOURGOATS_TRACE_CONTENT=false and
   FOURGOATS_ENVIRONMENT=test for the trace-delivery check. Keep existing release
   and sampling settings. For self-hosting, set LANGFUSE_SERVER_VERSION only after
   verifying the actual deployment against the documented compatibility policy.
4. Invoke project configuration with --project-env where supported. Allowlisted
   process values override this worktree's file; remove conflicting values in
   your shell intentionally if needed. Application code does not change them.
5. Recheck presence without displaying values, using the command below. This only
   checks local configuration availability, not authentication. After it reports no
   missing names, continue the already-authorized prompt inspection/seed/readback
   and maximum-four-call synthetic workflow described above. Do not run the
   historical 20-case live evaluator or start an answering server.

    .venv/Scripts/python.exe -c "from fourgoats_assistant.bootstrap.credentials import project_groq_key; from fourgoats_assistant.bootstrap.telemetry import project_tracing_values; v=project_tracing_values(project_env=True); print('Missing:', (['FOURGOATS_GROQ_API_KEY'] if not project_groq_key(project_env=True) else []) + [n for n in ('LANGFUSE_PUBLIC_KEY','LANGFUSE_SECRET_KEY','LANGFUSE_BASE_URL') if not v.get(n)])"

No task .env was created by this review. Baseline/candidate objects remain prepared
only; no remote versions or trace URLs were observed. All 18 worksheet units and
nine derivatives remain unapproved/blocked. Complete owner approval, applicability,
release/role mapping and policy/support inputs remain necessary for customer use.


## Subsequent configured live verification

The previously blocked configuration was later supplied in this worktree's local
.env. Actual Langfuse authentication, baseline v1/staging candidate v2 creation and
exact readback, three capped Groq requests, zero-call no-evidence behavior, owned
flush/cleanup and all four retrieved trace audits passed. No production label moved.
See [the observed live verification report](setup-live-verification.md) for versions,
usage, trace URLs, configuration sources and limits. Earlier blocked entries above
are historical; they are not the current live status. Normal defaults still remain
bundled/tracing-off unless explicitly configured; audit overrides did not edit .env.
Real customer sources remain unapproved and unpublished.

## Subsequent owner-approved corpus curation

The user subsequently confirmed Amr Mohamed as content owner/approver and authorized
clear general material across Android/iOS/web. The historical nine-draft snapshot
remains; it was split into a broader topic corpus with frozen general approvals and
specific remaining holds. See [current curation and publication workflow](source-intake/curation-and-publication.md).
Owner metadata does not grant publishing permission. The later container slice
configured a separate trusted local development target and persisted the 38 approved
general documents. See [container verification](container-verification.md). The earlier
native-only blocker is historical; no production/customer answering activation occurred.
