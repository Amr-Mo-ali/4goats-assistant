# Optional Langfuse tracing

Tracing is an optional application boundary, disabled by default. The existing
answer CLI and evaluation runner inject one owned observer into the actual answer,
retrieval, embedding and provider paths. Domain models, eligibility policies,
source bindings, database transactions and ranking formulas remain unchanged.
Importing application modules does not initialize Langfuse or load its SDK.

## Dependencies and compatibility

The optional group pins `langfuse==5.2.0` and the directly used OpenTelemetry
API, SDK and OTLP HTTP exporter at `1.45.2`. SDK 5.2.0 was the latest official
PyPI release checked on 2026-11-26. Its Python requirement is compatible with this
project's Python 3.12. SDK v5 requires Langfuse Cloud or self-hosted **4.59.0 or
newer**. Unknown or older self-hosted versions disable tracing with a sanitized
status; they are not silently accepted.

Install only the groups needed for the selected path:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.cache\uv'
uv sync --locked --dev --group generation --group observability
# Add --group semantic for the E5 backend.
```

The [official Langfuse skill](https://github.com/langfuse/skills/tree/main/skills/langfuse)
and its instrumentation reference informed this integration. Explicit observations
retain the official Groq SDK and its existing sanitization, retries and timeouts.
Automatic argument/result decorators and a second provider integration would risk
capturing raw evidence or duplicate generations, so neither is used.

## Configuration

Only project configuration supplies credentials. Entry points read these named
environment values; CLI/evaluation commands can additionally opt into this
repository's `.env` with `--project-env`. Environment values take precedence.
The checked-in `.env.example` contains empty credential placeholders.

HTTP telemetry uses the effective application's environment. An explicit
`create_app(Settings(...))` environment takes precedence over the tracing values
loaded from `FOURGOATS_ENVIRONMENT`. Without explicit settings, `Settings.from_env`
captures that variable when the app is created, defaulting to `local`; lifespan
startup passes that captured application environment to the existing telemetry
factory. The override is applied before normal tracing configuration validation.
Credentials, endpoint, release, sampling and content/privacy settings retain their
existing project configuration sources and validation. No process environment is
mutated. Disabled tracing still creates no SDK client or adapter.

CLI/evaluation callers do not supply this HTTP ownership override. Their existing
environment/opt-in project-file precedence and explicit injected tracing
configuration behavior remain unchanged.

| Setting | Behavior |
|---|---|
| `FOURGOATS_TRACING_ENABLED` | `false` by default; explicit `true` enables setup |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | All required when enabled; never printed or put in observation attributes |
| `LANGFUSE_SERVER_VERSION` | Explicit verified `major.minor.patch` confirmation required for self-hosted deployments; minimum `4.59.0` |
| `LANGFUSE_SAMPLE_RATE` | Finite probability from 0 through 1; default 1; parent-based sampling keeps a request's observations together |
| `FOURGOATS_TRACE_CONTENT` | `false` by default; `true` permits bounded sanitized query and delivered claim/clarification text |
| `FOURGOATS_ENVIRONMENT` | Existing `local`, `test` or `production` setting |
| `FOURGOATS_APP_RELEASE` | Bounded deployment identifier; default `0.1.0` |

Base URLs require HTTPS except explicit loopback HTTP, with no embedded user info,
query, fragment or path. No legacy `LANGFUSE_HOST` credential fallback or other
project search is used. The audit subprocess alone bridges the already validated
project URL to the CLI's supported host variable. Self-hosted runtime configuration
is an operator confirmation; the opt-in audit also checks the server health version.

For the default HTTP exporter, nonempty `OTEL_EXPORTER_OTLP_HEADERS` or
`OTEL_EXPORTER_OTLP_TRACES_HEADERS` disables tracing with `unsupported_otel_headers`
before SDK initialization or project ownership is claimed. The pinned exporter
merges these ambient headers even when explicit project headers are provided;
refusing them prevents unrelated credentials or Host/content-type overrides from
entering a request. Unset those variables for this process. Disabled tracing and
explicit test exporters are unaffected; process environment is never rewritten.

## Actual trace hierarchy

```text
answer-question                         span, one per answer attempt
  retrieve-context                      retriever
    embed-query                         embedding, E5 only when called
    embed-passages                      embedding, E5 only when called
  prepare-context                       span
  recheck-authority                     span, before provider send
  generate-answer                       generation, actual Groq HTTP attempt only
  validate-evidence                     span
  recheck-authority                     span, before delivery
```

Stages appear only when execution reaches them. A no-evidence answer ends after
context preparation, with no invented generation or usage. Provider doubles do not
produce generation observations. A draft rejected by validation or withdrawal
records a failed application outcome and never becomes a delivered trace output.
Existing provider limits, final authority checks and citations are preserved.

Allowlisted metadata includes a fresh request correlation ID, environment/release,
backend/configuration/profile identities, pinned embedding revision, counts, timing,
application outcome and static error category. Context-local state isolates
concurrent roots. No user/session identity is invented. Generations record actual
returned model/request identifiers and token usage when available; unavailable
usage remains absent. No cost is supplied and `cost_status` is `unknown`; any
server-side inferred pricing has not been verified by this integration.

## Privacy boundary

Metadata-only tracing exports no input/output. Explicit content mode limits query
and delivered claim/clarification text to 2,000 characters after sanitization.
Registered credentials, credential patterns, URLs/DSNs, email/phone patterns and
credential assignments are redacted. Exact evidence passages and referenced quotes
are removed from delivered text. Content sanitization is heuristic, not a general
PII or semantic leakage guarantee; keep content mode disabled for sensitive data.

No source bodies, vectors, raw provider exceptions, rejected drafts, model reasoning,
request objects or configuration objects are serialized. Application exceptions
are classified locally and never passed into the SDK context manager's automatic
exception capture. The original exception still propagates to the application.
SDK `mask_otel_spans` removes attributes outside the allowlist at export time. A
final exporter guard additionally strips events, links, status descriptions,
uncontrolled resources and scope attributes (the pinned SDK otherwise includes the
public key in scope attributes). SDK diagnostics retain their log level but replace
raw messages and exception details with a static diagnostic.

## Ownership, buffering and failures

One observer is created per CLI/evaluation lifetime and injected into all stages.
FastAPI owns one observer on lifespan startup, exposes it at `app.state.telemetry`,
and shuts it down on lifespan exit. Its existing liveness route creates no AI
observations; no answer HTTP endpoint is introduced. Initialization/shutdown run
outside the event loop. Clients are never created per observation or on import.
If startup is cancelled while initialization is running in a worker, ownership of
the late result is retained: an abandoned observer is shut down in the worker
instead of being published to the application. A result already handed back during
that race is cleaned up by the cancellation handler. Cleanup failure does not
replace the original cancellation.

SDK 5.2.0 caches resources by public key, including after shutdown. The factory
refuses a second owner for that project in the same process with
`process_client_already_initialized`, rather than reusing stale transports or
masking. Reuse the injected owner; restart the process after closing or changing
configuration. A failed initialization also consumes that process ownership claim.

Export uses a private provider, explicit project endpoint/credentials, no environment
proxy/endpoint overrides, no redirects, a 512,000-byte exporter request cap and a
bounded batch queue. Batches flush at 64 observations or approximately 2 seconds;
`OTEL_BSP_MAX_QUEUE_SIZE` must be 64 through 4,096 (default 2,048). HTTP export
timeout is 5 seconds. No synchronous flush occurs after an ordinary request and no
export call is placed inside application database transactions.

CLI/evaluation shutdown drains the SDK and closes owned transports. Explicit audit
flush and shutdown each bound their caller's wait to 5 seconds. The pinned OTel
processor ignores its own flush timeout, so an owned daemon worker enforces this
caller deadline. A timeout marks export failed and refuses subsequent export
batches; already in-flight I/O or cleanup may continue in that worker. This is
best-effort delivery, permits dropped telemetry, and cannot cancel an existing
network request. Partial initialization attempts independent owned-resource cleanup.
Telemetry setup, update, export and cleanup failures preserve application results
and the original application exception, including cancellation.

## Live audit

With project settings configured, this command executes the real application use
case with a synthetic repository reader, flushes, fetches current observation rows
and audits them before writing a verified trace URL:

```powershell
.venv/Scripts/python.exe -m scripts.verify_tracing --live --backend bm25 --project-env
# Optional: --backend e5 loads the pinned local model.
# Optional: --with-provider authorizes one actual Groq call and requires its project key.
```

The default request uses only withdrawn synthetic revisions and makes zero provider
calls. The audit forces sampling to 1 and content capture off for its own request.
It discovers current `@langfuse/cli` schema/help, then uses `api observations list`
with explicit trace ID, fields and bounded cursor pagination. It does not use
removed legacy trace-read endpoints. Each CLI subprocess has a 25-second timeout;
ingestion polling has a 60-second outer deadline (an in-progress bounded CLI/page
read can finish after that deadline). The audit checks hierarchy, types, stage
counts, attribution and masking. Identifiers must be unique and nonempty; direct
stages must belong to the answer root and embeddings to the retriever. Orphans and
disconnected cycles cannot be accepted as a verified hierarchy. Static failure
categories distinguish configuration,
network, HTTP/auth, schema, export and audit failures without printing response bodies.

The [current live audit](langfuse-live-audit.md) is blocked by missing project
configuration. No trace URL or successful live delivery has been verified. The
[verification report](verification-observability.md) separates deterministic tests,
real-SDK in-memory export, fresh native database checks and carried model evidence.

## Official references

- [Best practices](https://langfuse.com/docs/observability/best-practices)
- [Python instrumentation](https://langfuse.com/docs/observability/sdk/instrumentation)
- [Export masking](https://langfuse.com/docs/observability/features/masking)
- [Sampling](https://langfuse.com/docs/observability/features/sampling)
- [Batching, flushing and shutdown](https://langfuse.com/docs/observability/features/queuing-batching)
- [Python v5 migration and compatibility](https://langfuse.com/docs/observability/sdk/upgrade-path/python-v4-to-v5)
- [Current CLI and response envelope](https://github.com/langfuse/langfuse-cli)
- [Exact package release](https://pypi.org/project/langfuse/5.2.0/)
