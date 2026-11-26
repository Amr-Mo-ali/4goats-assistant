# Step 06 verification

## Starting checkpoint and scope

Verified on 2026-11-26: branch `main`, HEAD
`cba0a590aac71eba06d542bd98dbc285ad16a143`, clean working tree and index.
No filesystem AGENTS.md was found in the repository or applicable parents. The
supplied Context7 instructions applied. The backend-change, Context7 and code-review
skills were used. Actual retrieval, complete bindings, guarded-read SQL/contracts,
budgets, SDK source and existing tests were inspected before implementation.

The prior **450 pure / 118 native** and real E5 comparison results are carried
Step 05B evidence. The software checks below are fresh Step 06 executions. No E5
model/ranking code or schema/database SQL was changed. BM25/E5 remain explicit
choices; neither becomes an answer-confidence estimator.

Implemented: immutable answer/context contracts, bounded full-passage evidence,
structured exact-quote validation, synchronous use case, full pre-send/post-draft
source rechecks, lazy official Groq adapter, rendering, runnable CLI, explicit
synthetic live-evaluation command and separate generation annotations. HTTP/mobile,
streaming, memory, caching, hybrid/reranking and deployment remain outside scope.

## Fresh software verification

| Check | Command | Result |
|---|---|---|
| Complete pure suite, including HTTP | `.venv/Scripts/python.exe scripts/run_tests.py` | **490 passed, 1 warning in 2.04s**; no skips/deselections |
| Official SDK/mock transport | `.venv/Scripts/python.exe -m pytest -q --generation-tests tests/generation --tb=short` | **17 passed in 0.46s**; no network or paid calls |
| Native PostgreSQL authority/integration/evaluation/restart | `.venv/Scripts/python.exe scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin' --evaluate-retrieval` | **124 passed in 103.59s**; persisted BM25 evaluation, restart and cleanup passed; exit 0 |
| Ruff / formatting | `.venv/Scripts/python.exe -m ruff check .`; `.venv/Scripts/python.exe -m ruff format --check .` | Passed |
| Strict mypy | `.venv/Scripts/python.exe -m mypy src tests scripts examples/chunk_document.py` | Passed, 59 files |
| Lockfile | `uv lock --check --offline` | Passed, 79 resolved packages |
| Selected locked environment | `uv sync --locked --dev --group generation --group semantic --offline` | Passed; 62 installed packages checked |
| Dependency compatibility | `uv pip check` | All installed packages compatible |
| Dependency preservation | Compare parsed HEAD/current lockfiles | All 76 previous package versions unchanged; only `groq`, `distro`, `sniffio` added |
| CLI installation/help | `.venv/Scripts/fourgoats-answer.exe --help` | Passed; backend and live opt-in are required |
| Frozen retrieval inputs/reports | HEAD diff for corpus/questions and prior BM25/E5 reports | Unchanged |
| Whitespace | `git diff --check` and explicit scan of new text files | Passed |

The pure suite adds 38 answer/CLI contract cases and two harness cases to 450.
The opt-in 17 SDK tests require the `generation` group; ordinary pure tests do not
require that optional SDK or make provider calls. `--generation-tests` selects a
separate test directory, analogous to explicit native PostgreSQL collection; it
does not mark missing dependencies as passing skips. The normal pure suite still
runs all existing tests, including HTTP.

Coverage includes supported citations and exact source intervals, deterministic
zero-call no-evidence outcomes in both languages, structured insufficient and
clarification outcomes, invented IDs, wrong quotes, extra fields, wrong outcomes,
empty/oversized claims/references, duplicate JSON members, context/output boundary
sizes, immutable/canonical context payloads, malformed Unicode and missing SDK/key.
Dense composition is separately exercised with explicitly labeled embedding and
provider doubles; no semantic quality is inferred from those doubles.

Real SDK tests use `httpx.MockTransport` against the actual locked Groq SDK. They
verify the official endpoint, explicit key despite hostile endpoint/custom-header
environment values, no redirects/retries, bounded request settings, strict schema,
reasoning exclusion, resource closure and privacy under DEBUG logging. They cover
401/403, 429, 400/413/422, 500, redirect refusal, timeout, refusal, truncation and
invalid structured output. No raw provider errors, source bodies or credentials
are logged, retained in error payloads or exposed through exception cause/context.
Source-free immutable generation metadata is intentionally retained when available.

Six new native checks add to the prior 118. Independent connections commit
withdrawal before the pre-send check or during a paused provider double, including
withdrawal of an uncited but included source. An independent audit-time update
also rejects the draft. Event ordering proves no publication lock spans provider
inference. Another check exhausts the cumulative authority budget across the two
checks; it remains a budget failure. The final check exercises all 18 frozen cases
plus two injection probes over real owned persisted sources using a **provider
double** and an owned temporary report. That report is deleted; it is not live
Groq or manual semantic evidence.

The successful native run used a new owned PostgreSQL **17.11** cluster, with
`fsync`, `synchronous_commit`, and `full_page_writes` on. Restart retained complete
publication, chunk-set and audit fields and denied withdrawn chunks. Shutdown and
cleanup completed; no task-owned `pg03c-*` directory or temporary answer report
remained in `.cache`. Existing ownership/refusal/recovery safeguards are unchanged.

## Review findings and corrections

The independent standards review found no demonstrated standards/correctness
defect. The independent specification review found one demonstrated audit gap:
truncated/refused completions and drafts rejected by local validation lost provider
metadata even when actual usage/request/model data were supplied.

Added regressions for truncation, refusal and invalid JSON:

```powershell
.venv/Scripts/python.exe -m pytest -q --generation-tests tests/generation -k rejected_billed_draft --tb=short
```

Before correction: **3 failed, 14 deselected in 0.47s**, because metadata was absent.
After correction: **3 passed, 14 deselected in 0.41s**. Metadata is extracted before
discarding failed provider drafts. Typed failures and rejected validated drafts
retain only sanitized metadata, not draft content or input-bearing exceptions.
Evaluation failure rows retain metadata, per-case latency and conservative attempt
counts, including source/storage failures after a completed provider call. Unknown
token usage is left unknown. A read-only follow-up confirmed the finding resolved.

An additional request-level regression exposed that SDK `timeout=30.0` overrode
the HTTP client's 5-second connect setting. Before correction, the mock transport
observed `connect=30.0`: **1 failed, 16 deselected in 0.59s**. Passing the same
granular timeout explicitly to the SDK fixed it: **1 passed, 16 deselected in
0.38s**, observing connect 5 and read/write/pool 30. No timeouts are described as a
strict end-to-end wall-clock deadline.

The first native attempt had **123 passed and 1 setup error in 87.36s**: Windows
denied the elevated runner access to pytest's shared Temp directory for the new
evaluation report fixture. The test now creates one uniquely owned temporary file
inside the workspace cache and deletes only that file in its finalizer. No machine
policy changed, assertion was weakened, test was skipped or prior directory removed.
The subsequent complete 124-test native run passed as recorded above.

## Live provider status and evaluation

The official model/SDK documentation was consulted through Context7 and primary
Groq documentation. The optional group pins `groq==1.7.0` and explicitly declares
the directly used HTTPX dependency. The generation alias is `openai/gpt-oss-20b`,
not an immutable snapshot. Prompt/schema are `grounded-answer/1` and
`grounded-claims/1`; output cap is 1,024 completion tokens and SDK retries are zero.

This explicit live command was actually invoked after implementation:

```powershell
.venv/Scripts/python.exe -m scripts.answer_evaluation --live --backend bm25 --project-env
```

It exited **1**, with static diagnostic `no project Groq credential configured`.
Presence-only inspection found no `FOURGOATS_GROQ_API_KEY` in the process environment
and no recognized Groq key in this project's `.env`. No other project was searched,
no secret was displayed, and no provider or database call was made by that command.
The [live evaluation status](answer-evaluation-step06.md) records **0 actual calls**.
There are no live answers, actual provider token usage, latency, or manual semantic
grounding results to report. Deterministic tests are not substitutes for these.

The ready live path uses an owned disposable database, the 18 unchanged retrieval
questions/labels/contexts/time, and two separately annotated injection probes. Its
default cap is 20 attempts, with a hard CLI maximum of 24. Failed/uncertain attempts
consume allowance; no repair calls are made. Reports label attempt reservations
conservatively rather than claiming every preflight failure reached the provider.
Each case records outcome/failure, technical quote/citation validity, model/request
metadata, known usage and latency. Manual factual support, usefulness and unsupported
claims remain explicitly pending until a human assesses the real output.

Unsupported-query behavior established by software checks is limited: no retrieved
evidence produces a deterministic localized non-answer without a provider call.
With incidental retrieved hits, the model is instructed to abstain or clarify;
there is no score threshold or proof that a model obeys this policy. Exact quote
checks can still accept a semantically unsupported claim with an irrelevant quote.
Instruction-injection tests verify untrusted-data separation and invented-ID
rejection, not universal model resistance. Live behavior remains unverified.

The [documented synthetic cited-answer example](grounded-answers.md) was generated
through the real use case and renderer with an explicitly labeled provider double.
It preserves `synthetic-profile/rev-a`, byte interval `[0,168)`, and chunk identity
`320cdc22ef56fa61b0b840a5dce152a44e5df65881d71612d3ccfef967e72cc5`.

## Remaining limits and handoff

The existing Starlette/httpx deprecation warning remains visible. Git's Windows
LF-to-CRLF notices do not invalidate whitespace checks. Docker execution remains
**unverified**. The unchanged Step 05B real E5 comparison is carried evidence;
it was not rerun or promoted to a default in Step 06.

Per-source checks are not an atomic cross-source snapshot. Later withdrawal can
follow a completed check, and data already sent cannot be unsent. No streaming,
cache revocation, production deadline/capacity, authorization, private user-state
access or production grounding quality is claimed. Before application integration,
configure project credentials, execute and manually assess live synthetic cases,
review real approved department documents/held-out questions and provider data
handling, then design use-time authority and synchronous-work offloading for HTTP.

Changed files:

- `src/fourgoats_assistant/answer_contracts.py`
- `src/fourgoats_assistant/grounded_answer.py`
- `src/fourgoats_assistant/groq_generation.py`
- `src/fourgoats_assistant/answer_rendering.py`
- `src/fourgoats_assistant/answer_cli.py`
- `scripts/answer_evaluation.py`
- `scripts/verify_postgres.py`
- `tests/answer_doubles.py`
- `tests/test_grounded_answer.py`
- `tests/test_answer_cli.py`
- `tests/generation/test_groq_generation.py`
- `tests/postgres/test_grounded_answer.py`
- `tests/conftest.py`
- `tests/test_postgres_harness.py`
- `examples/answers/annotations.json`
- `examples/answers/scope.json`
- `docs/grounded-answers.md`
- `docs/answer-evaluation-step06.md`
- `docs/verification-step06.md`
- `README.md`
- `pyproject.toml`
- `uv.lock`

At the implementation handoff, Step 06 changes were unstaged and uncommitted.
The subsequent checkpoint review and verification are recorded below.

## Step 06 checkpoint review

The checkpoint review started from the same `main` HEAD above, with pending
Step 06 and Langfuse changes sharing several files. The selected checkpoint has
22 Step 06 files. Tracing imports, wrappers, lifecycle wiring, SDK dependencies,
configuration placeholders and observability documentation/tests remain outside
it. The mixed working-tree implementation is preserved; only selective Step 06
contents are staged. No architecture refactor is included.

The standards review found no demonstrated Step 06 standards defect. The focused
specification review found one additional failure-path gap in the independently
callable answer service: a successful generation followed by a final budget,
storage or corruption failure lost its generation audit metadata. Evaluation had
already retained this data through `CappedGenerator.last_generation`, but direct
service callers did not receive it.

Three regressions in
`test_post_generation_read_failures_retain_usage_without_changing_failure` failed
before correction: **3 failed, 34 deselected in 0.41s**. After correction they
passed: **3 passed, 34 deselected in 0.23s**. The post-generation failure path now
attaches only immutable generation metadata and re-raises the original exception.
It does not translate budget/storage/corruption into another category, retain a
draft body, introduce a provider retry, or attach raw SDK exceptions. The native
cumulative-budget check also asserts retained usage and empty exception chaining.
A read-only follow-up confirmed the finding resolved in both the mixed tree and
the selected Step 06 candidate.

Fresh verification of the isolated Step 06-only candidate:

| Check | Actual result |
|---|---|
| Complete pure suite, including HTTP | **493 passed, 1 warning in 2.83s**; the three new failure-path cases add to the previous 490 |
| Official Groq SDK/mock transport | **17 passed in 0.52s**; no live requests |
| Native PostgreSQL tests | **124 passed in 98.41s** |
| Native persisted evaluation, restart and cleanup | Passed; harness exit 0; durability enabled and withdrawn chunks unavailable |
| Ruff and formatting | Passed; 86 Python files formatted |
| Strict mypy, including tests/scripts/example | Passed; 59 files |
| Candidate lockfile check | Passed; 79 resolved packages |
| Dependency preservation | All 76 HEAD versions unchanged; only Groq, distro and sniffio added |
| Installed dependency compatibility | `uv pip check` passed for the reused 75-package environment; optional Langfuse packages present there are not checkpoint dependencies |
| CLI help | Passed; explicit backend and live opt-in remain required |
| Live evaluation preflight | Exit 1: `no project Groq credential configured`; zero provider/database calls |
| Complete staged review and `git diff --cached --check` | Passed; all 22 selected blobs match the verified candidate after Git newline normalization |

Commands used the existing project Python with `PYTHONPATH` selecting the candidate
`src` and repository directories. A module-path check confirmed candidate code was
loaded. No dependency installation or machine execution-policy change was needed.

The first candidate native run had **123 passed, 1 failed and 2 cache warnings in
80.38s**. Git archive had converted unchanged fixture line endings, violating the
existing frozen source-byte hashes. The candidate was corrected by copying the
existing unchanged working-tree bytes after confirming their Git-clean blobs match
HEAD. No fixture definitions, source bytes in the actual working tree, labels,
hashing algorithm or assertions were changed. A fresh native-owned pytest cache
resolved the Windows cache-ownership warnings. The subsequent complete native run
passed as recorded above. No owned native data directory or temporary answer report
remains in either workspace cache.

The preserved mixed working tree was also checked after the correction:
**519 pure tests passed with the existing Starlette/httpx warning**, and **32
SDK/mock tests passed**, including the pending observability tests. Ruff, formatting
and strict mypy passed there too. These combined-tree counts are separate from the
Step 06-only checkpoint evidence above.

The review confirmed one actual SDK request at most, zero automatic retries, pinned
authenticated destination, context-local validated citations, complete pre-send and
post-valid-draft source checks, and zero-call no-evidence behavior. Explicit request
time is reused for eligibility; final checks do not advance expiry time or provide
a historical publication snapshot. Current withdrawal/binding changes still deny
delivery. Quote matching remains provenance evidence, not semantic entailment.

Presence-only inspection again found no project Groq credential; no other project
was searched. Live grounding/quality remains blocked. Docker remains unverified;
the real E5 comparison is carried unchanged-model evidence. No confidence threshold
or production-readiness claim was introduced. Langfuse work remains pending and
uncommitted, including its separately identified configuration inconsistency.
