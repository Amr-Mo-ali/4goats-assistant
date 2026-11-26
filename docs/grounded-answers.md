# Step 06: first grounded-answer vertical slice

The synchronous `GroundedAnswerService.answer(AnswerRequest(...))` composes:

```text
question -> explicit retriever -> bounded evidence context
         -> complete authority recheck -> one Groq call
         -> structured claim/quote validation -> complete authority recheck
         -> immutable answer -> application-derived citation rendering
```

The use case can be called without HTTP. `AnswerRetriever` and `AnswerGenerator`
are narrow composition boundaries; storage authority remains in the existing
guarded chunk reader. No authentication, HTTP/mobile endpoint, streaming, memory,
cache, hybrid retrieval, reranking, tools, browsing, execution, or deployment is added.

## Contracts and responsibility

| Module | Responsibility |
|---|---|
| `answer_contracts.py` | Frozen request, context, structured claims, generation metadata and answer; bounded local response validation |
| `grounded_answer.py` | Whole-passage context budgets and pre-send/post-draft authority orchestration |
| `groq_generation.py` | Lazy official SDK, explicit generation profile, exactly one request, sanitized typed provider failures and owned-resource closure |
| `answer_rendering.py` | Escaped output text and numbered citations derived from validated references |
| `answer_cli.py` | Explicit backend/scope/context composition and project-only opt-in credentials |
| `scripts/answer_evaluation.py` | Capped synthetic live evaluation with separate manual assessment fields |

`AnswerRequest` holds the existing validated `RetrievalRequest` plus language
`ar-EG` (Egyptian Arabic) or `en`. The CLI captures UTC once unless `--at` is given;
that explicit request time is reused for all eligibility checks.

Each context source has a fresh opaque `s_` + 24-hex context-local ID. Its immutable
mapping retains the complete `RetrievedPassage`: full publication/artifact/metadata,
revision/content hash, chunk configuration, ingestion identity/audit time, exact
chunk identity, ordinal, original text and half-open byte interval. Provider IDs
cannot supply document links or open new sources. Titles and original passages
are serialized as untrusted user JSON, separately from the fixed system policy.
No search-analyzer output is supplied to generation.

Context payload is derived by the immutable context itself, not independently
supplied by callers. Source collections must be immutable tuples with unique IDs.
There is no mutable caller buffer or separately forgeable payload field.

| Default limit | Behavior |
|---|---|
| Included passages | At most 5; excess is a typed budget failure |
| Serialized user evidence JSON | At most 24,000 UTF-8 bytes, including query, language, IDs, titles and full text |
| Raw structured output | At most 16,000 UTF-8 bytes |
| Claims | At most 6; answered requires at least one |
| Claim text | 1–1,200 characters, nonblank |
| References per claim | 1–3 |
| Reference ID / quote | 1–80 / 1–1,200 characters; quote must be nonblank and exact |
| Clarification | At most 500 characters |
| Generation | One call, at most 1,024 completion tokens; no repair calls |
| Authority read allowance | Separate cumulative budget shared by both answer checks: 2 MiB source, 4 MiB record/text, 2,000 chunks, 4,000,000 window characters |

Byte/character bounds are conservative engineering allowances, **not model-token
counts**. Fixed system/schema overhead is separate from the user-context byte
budget. The existing E5 token checks still apply when E5 is explicitly selected.
Context construction never trims a passage or drops excess passages while keeping
their original full citation interval. Budget/corruption/storage failures are not
insufficient evidence. A complete empty retrieval result deterministically returns
insufficient evidence without calling or initializing the provider.

## Answer and evidence policy

The provider schema requires exactly `outcome`, `claims`, and `clarification`, with
unknown fields forbidden throughout. Outcomes are:

- `answered`: nonempty factual claims, each with source IDs and exact quotes;
  clarification is empty.
- `insufficient_evidence`: empty claims and clarification; application supplies
  the localized non-answer text.
- `clarification_required`: empty claims and a nonblank clarification question.

The provider receives the strict schema subset. Local validation independently
enforces size/list bounds, duplicate-JSON-member rejection, outcome consistency,
known IDs and exact quote containment in the referenced supplied passage. Links,
HTML and bracket citation markers are rejected in claim/clarification text. The
renderer escapes formatting and assigns `[1]`, `[2]`, etc. from validated IDs;
citations show the original document/revision, interval and chunk ID. It never
trusts model-generated links or citation numbers.

Exact quotes establish provenance, **not semantic entailment**. A model can attach
an irrelevant valid quote to a false paraphrase. Likewise, a clarification string
may be semantically poor despite passing shape validation. These checks cannot
prove every claim is supported, enforce language quality, or guarantee resistance
to every prompt injection. Manual assessment and further application policy are
needed. No retrieval score becomes answer confidence or an abstention threshold.

The fixed English system policy requests Egyptian Arabic or English answers,
evidence-only factual claims, clarification where needed, and insufficient evidence
for unsupported questions. It treats questions, titles and passages as untrusted,
rejects embedded instructions, and forbids inventing navigation, features, prices
or policies. General documentation cannot establish an actual user's account,
video, payment or private state; no access to that state is claimed.

## Authority and snapshots

Every included source is reloaded through `read_eligible_chunk_set` before evidence
is sent. The service compares the full publication, chunk configuration, ingestion
ID/time and exact included chunk against the validated stored set. After a valid
draft, it repeats these checks for **all included sources**, including uncited ones.
Withdrawal, missing/ineligible sets or changed bindings produce `EvidenceChanged`;
the draft is discarded wholesale. Budget and corruption errors retain their types.
If a final read fails after generation, its original exception also retains only
the immutable generation audit metadata, including usage when supplied; no draft
or source body is attached. Evaluation callers receive the same failure category.
There is no automatic second generation call or partial-answer delivery.

No database transaction or publication lock spans provider inference. Real
PostgreSQL event-ordered tests commit withdrawal from independent connections while
generation is paused, and verify pre-send blocking, post-generation rejection,
uncited-source rejection, audit-binding changes and cumulative recheck budgets.

Checks are per source, not an atomic cross-source snapshot. A completed check
cannot prevent a later withdrawal. The fixed request time does not prove future
eligibility. Effective/expiry dates are evaluated at the captured request time,
including the final check; expiry during inference is not detected by advancing
the wall clock.
`--at` selects that eligibility time, not a historical publication snapshot:
withdrawal and source bindings are still checked against current storage state.
Data already sent to Groq cannot be retroactively unsent. This slice provides no
cache revocation, streaming guarantee, or lasting authorization for
later delivery. Future async HTTP composition must offload synchronous database,
local model and provider work rather than block the event loop.

## Generation profile and failures

The optional `generation` group locks the official Groq SDK **1.7.0**. The profile
uses provider Groq, model alias `openai/gpt-oss-20b`, prompt `grounded-answer/1`,
schema `grounded-claims/1`, strict JSON Schema, temperature 0, reasoning effort
low, reasoning excluded, one nonstreaming choice, and no tools. The model alias
is **not an immutable snapshot**. The adapter records configured/returned model,
provider request ID, token usage, system fingerprint and provider latency when
available, including rejected billed drafts. Unknown usage remains unknown.

The endpoint is pinned to `https://api.groq.com/openai/v1/chat/completions`.
Inherited endpoint settings cannot redirect authentication. HTTP environment proxies
and redirects are disabled; outgoing headers are restricted to the explicit project
credential and fixed protocol headers. The SDK's raw-response control header is
retained explicitly to access response request IDs. Timeout is 30 seconds with a
5-second connect bound; SDK retries are zero. These are per-I/O timeouts, not a
production wall-clock deadline.

Owned HTTP/SDK clients close on success and failure. No credentials are read and no
client is created during module import. SDK request/error payload debug loggers are
filtered even with inherited `GROQ_LOG=debug`; raw provider errors, prompts, source
bodies, credentials and reasoning are not logged or attached to errors.

Typed failures distinguish missing credentials/runtime, authorization, rate limits,
timeout, request/context rejection, truncated output, refusal, generic provider
failure, invalid structured generation, context budgets and changed evidence.
400/413/422 are conservatively request/context rejection, not a claim that every
400 response specifically exceeded tokens. Error messages are static. Only bounded
source-free immutable generation metadata may accompany failures; input-bearing
exception causes/contexts are not retained. Timeout outcomes may be uncertain and
are never silently retried or converted into no evidence.

References consulted: [official SDK configuration](https://github.com/groq/groq-python),
[Groq strict structured outputs](https://console.groq.com/docs/structured-outputs),
[reasoning controls](https://console.groq.com/docs/reasoning). The installed 1.7.0
source was inspected for options, response handling and payload logging behavior.

## Runnable CLI and explicit live evaluation

Install the generation group explicitly; add `--group semantic` only for E5:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.cache\uv'
uv sync --locked --dev --group generation
uv run --locked --no-sync fourgoats-answer --help
uv run --locked --no-sync fourgoats-answer --backend bm25 --live --scope-file examples/answers/scope.json --configuration-id 3701ad484b97ae8aa50aac744a259e3b4f37415438201e8eba53dbe63374ed5f --platform android --language ar-EG --question 'ازاي أغيّر صورة الحساب؟' --project-env
```

The example scope names synthetic records which must already be published/ingested
in the explicitly configured PostgreSQL database. The CLI never initializes a schema
or inserts fixtures. Schema defaults to the existing `fourgoats_publications`;
use `--schema` for another preinitialized schema and the existing libpq connection
configuration described in the [storage guide](postgres-publication-catalog.md).
Trusted scope configuration is independent of query text. There is no default
retrieval backend; E5 is not promoted based on synthetic recall. E5 requires its
optional dependencies and cached pinned weights; errors do not fall back to BM25.

Configure `FOURGOATS_GROQ_API_KEY` explicitly for this project. With `--project-env`
only, this repository's `.env` may provide `FOURGOATS_GROQ_API_KEY` or `GROQ_API_KEY`.
Unrelated process-level `GROQ_API_KEY` and other projects are not searched. No key is
shipped in examples or reports. `--live` explicitly authorizes up to one generation
request for that CLI attempt; no-evidence attempts make zero calls.

Live evaluation on a disposable owned database is separately opt-in:

```powershell
uv run --locked --no-sync python scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin' --evaluate-answers-live --answer-backend bm25 --answer-project-env
```

This runs the 18 unchanged frozen retrieval cases plus two separate injection
probes, default cap **20** calls. The evaluation module enforces an absolute cap
of **24** with `--max-calls`; failed/uncertain attempts consume the cap. No automatic
repair calls occur. Without project credentials, the explicit diagnostic command
below exits nonzero before connecting to a database or calling Groq:

```powershell
uv run --locked --no-sync python -m scripts.answer_evaluation --live --backend bm25 --project-env
```

The live report includes per-case outcome/failure, technical citation/quote validity,
claims/quotes, source bindings, configured/returned model and request metadata,
attempt latency and actual usage where supplied. Separate manual factual-support,
usefulness and unsupported-claim assessments start **pending**, not passing. A
human must review them before claiming semantic grounding success. Frozen labels
are unchanged; separate generation annotations are in `examples/answers/annotations.json`.
See [live status](answer-evaluation-step06.md) and [verification](verification-step06.md).

## Synthetic cited-answer example

This is an application-rendered **deterministic provider-double example**, not a
live Groq result or a real 4goats product claim. The existing synthetic fixture says
to open profile settings, choose a new image and save the change.

Question: `ازاي أغيّر صورة الحساب؟`

```text
في المثال التدريبي، افتح إعدادات الملف الشخصي واختار صورة جديدة واحفظ التغيير. [1]

[1] synthetic-profile/rev-a [0,168) chunk=320cdc22ef56fa61b0b840a5dce152a44e5df65881d71612d3ccfef967e72cc5
```

Validated exact quote: `لتغيير صورة الحساب افتح إعدادات الملف الشخصي ثم اختر صورة جديدة واحفظ التغيير.`
The display marker is assigned by the application. The supporting passage itself
is unchanged. Synthetic examples and software tests do not establish production quality.
