# Step 05A verification — 2026-11-24

## Starting state and scope

Actual starting state was `main` at
`e80246982f16fb303c1c90367e6aa47114fae3ad`, clean working tree and index.
No filesystem AGENTS.md was found in the repository or its parent; supplied AGENTS
instructions were applied. The backend-change skill guided implementation and
verification. Existing publication, chunking, ingestion, eligibility, storage,
schema, and harness code and tests were inspected before editing.

The implementation adds immutable retrieval requests/results and trusted revision
scope, a versioned Arabic/English analyzer, independently testable BM25 scoring,
bounded guarded reads and selected-source revalidation, and a synthetic labeled
evaluation. It does not change schema/version, publication rules, chunk identities,
eligibility policy, dependencies, or existing synthetic fixtures. Existing Arabic
product text is preserved. No LLM, embeddings, vector store, HTTP endpoint, paid
service, query rewriting, production index, or deployment was added.

BM25 primary references were consulted directly (Stanford IR text and Apache Lucene's
BM25Similarity documentation). Context7 supplied PostgreSQL 17 primary documentation
for row locks and binary byte-length inspection. Formula, analysis rules, transaction
scope, budgets, and limits are specified in `docs/lexical-retrieval.md`.

## Carried implementation verification before checkpoint review

The following successful results were reported from the original implementation.
Fresh evidence after the checkpoint correction is recorded separately below.

| Check | Command | Actual result |
|---|---|---|
| New retrieval unit tests | `.venv/Scripts/python.exe scripts/run_tests.py tests/test_lexical_retrieval.py` | **57 passed in 0.27s** |
| Final complete pure suite, including HTTP | `.venv/Scripts/python.exe scripts/run_tests.py` | **393 passed, 1 warning in 1.22s**, no skips or deselections |
| Native PostgreSQL plus persisted evaluation/restart | `.venv/Scripts/python.exe scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin' --evaluate-retrieval` | **110 passed in 70.24s**, persisted evaluation completed, restart/cleanup passed, exit 0 |
| Ruff | `.venv/Scripts/python.exe -m ruff check .` | Passed |
| Formatting | `.venv/Scripts/python.exe -m ruff format --check .` | Passed |
| Strict mypy | `.venv/Scripts/python.exe -m mypy src tests scripts examples/chunk_document.py` | Passed, 42 files |
| Lockfile | `uv lock --check --offline` | Passed, 31 packages |
| Locked development environment | `uv sync --locked --dev --offline` | Passed |
| Dependency compatibility | `uv pip check` | All 31 installed packages compatible |
| Whitespace | `git diff --check` plus all changed/new-file checks | Passed |
| Reference evaluation | `.venv/Scripts/python.exe scripts/retrieval_evaluation.py --output docs/retrieval-evaluation-reference-step05a.md` | Completed with reproducible labels/citations/metrics |

The uv commands used workspace-local `UV_CACHE_DIR=.cache/uv`. The native run was
authorized outside the sandbox and used a new harness-owned PostgreSQL 17.11 cluster.
Tests and evaluation used exact UUID-owned schemas with the existing server marker
guard. No development or production database was targeted. Cleanup completed and
left no task-owned `pg03c-*` directory. No execution policy changed.

The existing Starlette/httpx deprecation warning remains visible. No warning was
hidden, assertions weakened, or database tests skipped to get passing results.

## Verification correction, with failed-run evidence

The initial native run passed all **110 tests in 71.29s** but the harness exited 1
at its separate synthetic-evaluation stage. Direct script execution set Python's
import path to the scripts directory, so importing `tests.postgres_support` failed
with `ModuleNotFoundError: No module named 'tests'`. This was an incomplete harness
run, not a successful evaluation/restart result.

The harness now launches the evaluator with `python -m scripts.retrieval_evaluation`
from the repository root. Two lifecycle regressions verify module invocation and
cleanup on both successful and failed evaluation. They preserve the original
independent container/volume cleanup and failure-status policy. The final native
run in the table above freshly exercised the corrected command, persisted
evaluation, complete-record restart, and safe native shutdown. The original
ownership/refusal/failure-preservation tests remain intact.

## Evidence for retrieval behavior

- Unit tests check analysis rules, hand-calculated BM25 values, term saturation,
  length normalization, repeated query terms, empty analyzed documents, stable
  ties, lineage, immutable nested results, input types/bounds, distinct no-corpus
  and no-match statuses, and propagation of storage errors.
- Real PostgreSQL retrieval reads persisted ingested sets. An ineligible source
  with repeated query terms produces exactly the same results and scores as
  searching only the eligible source, proving exclusion from corpus statistics.
- Real tests select exact coexisting configurations and deny withdrawn sets even
  while physical chunk rows remain. Missing configuration sets do not occupy slots.
- An event pauses retrieval before its selected-source recheck. A separate adapter
  commits withdrawal, then retrieval resumes and fills top_k from the remaining
  eligible revision. No sleeps establish ordering, and withdrawal is not undone.
- Real tests exhaust source-byte, chunk-count, text-byte, record-byte, and window-work
  budgets explicitly. A source-size test proves rejection before source rehydration.
  A cumulative-budget test proves selected-source rechecks consume allowance.
- Corrupt stored text and injected driver failure propagate sanitized storage errors
  even for a nonmatching query; they are not converted to empty search results.
- The persisted evaluation runs the same manually labeled cases as the reference
  double and checks equality of per-case outcomes/citations. This is reproducibility
  evidence, not a passing quality assertion. Real native restart checks retain the
  existing publication/chunk/audit guarantees and deny withdrawn content; normal
  fsync, synchronous_commit, and full_page_writes remain on.

## Original retrieval evaluation

The 12-document corpus is clearly synthetic, including existing product/mobile
fixtures and fictional training procedures. The 18 questions and supporting quotes
were authored independently of ranking results. There are 11 answerable and seven
no-relevant-document cases, with direct Arabic/English, diacritics/tatweel, mixed
error-code lookup, weak-overlap paraphrases, ambiguity, unsupported questions,
platform/release mismatch, withdrawal, future effectiveness, and expiry.

The native persisted report is `docs/retrieval-evaluation-step05a.md`; the separate
double report is `docs/retrieval-evaluation-reference-step05a.md`. Both report:

- Macro document-revision **Recall@3 = 0.8182** and **MRR@3 = 0.8182** over the
  11 answerable cases. Overlapping chunks cannot add revision relevance.
- **Two paraphrase misses:** `استبدال اللقطة الرمزية` and `silence inbox pings`
  have insufficient vocabulary overlap with their labeled source passages.
- **One false-positive case among seven unsupported cases:** `training email invoice`
  returns password and notification passages due to incidental training/email terms.
  Neither source supports invoice instructions. No-relevant cases are excluded
  from Recall/MRR and reported separately.
- Ambiguous settings questions can return multiple relevant revisions. Scores and
  matching terms do not disambiguate intent or establish answerability.

The mixed query `ما FG-UPLOAD-042` retrieves `synthetic-upload/rev-a`, byte interval
`[0,181)`, chunk ID
`355382a92c4e5b3f90db1295774b1199ff25fe46c7d640307f796f8b10d08337`.
The passage is exact original source text; no analyzer-normalized text is returned.
Reports identify the corpus, labels, analyzer, ranker, and chunking configuration.
These results are not evidence of real 4goats documentation quality. An approved
real corpus and held-out user questions are required before assessing production use.

## Carried evidence and remaining limits

The preceding Step 04B checkpoint reported 334 pure tests and 97 native PostgreSQL
checks with restart/cleanup verification. Those are historical inputs, separate
from the original implementation's 393/110 results above and the fresh checkpoint
results below. Existing assertions and behavior remain covered.
Schema v2 and its migration implementation are unchanged; migration tests still run.

Docker execution is **unverified**. The native Windows PostgreSQL result does not
establish Linux image pull/startup/restart behavior. Orderly restart is not a backup,
power-loss, failover, or replication test.

This scan has bounded work but no production capacity or global deadline claim.
Each selected source has its own guarded snapshot; results do not authorize later
caching/generation, and there is no atomic cross-source snapshot. Physical deletion,
approved corpus discovery, production authorization/roles, tokenizer limits, capacity,
cache revocation, semantic retrieval, and answerability evaluation remain future work.

## Changed files

- `src/fourgoats_assistant/search_analysis.py`
- `src/fourgoats_assistant/lexical_retrieval.py`
- `src/fourgoats_assistant/chunk_read_budget.py`
- `src/fourgoats_assistant/postgres_chunks.py`
- `scripts/retrieval_evaluation.py`
- `scripts/verify_postgres.py`
- `tests/test_lexical_retrieval.py`
- `tests/postgres/test_retrieval.py`
- `tests/test_postgres_harness.py`
- `examples/retrieval/corpus.json`
- `examples/retrieval/questions.json`
- `docs/lexical-retrieval.md`
- `docs/retrieval-evaluation-step05a.md`
- `docs/retrieval-evaluation-reference-step05a.md`
- `docs/verification-step05a.md`
- `README.md`

At the original implementation handoff, all Step 05A changes were uncommitted and
unstaged for review. No push, deployment, or next-milestone work had been performed.

## Checkpoint review

The review started on `main` at `e80246982f16fb303c1c90367e6aa47114fae3ad`
with the expected 16 unstaged, uncommitted Step 05A files. No unrelated changes or
filesystem AGENTS.md instructions were found. The code-review and backend-change
skills were applied, with parallel read-only standards/specification reviews.
Actual code, callers, SQL, tests, evaluation labels, and all new files were inspected.

### Standards finding and correction

One demonstrated P2 budget defect was found in `postgres_chunks.py` at the source
preflight and subsequent source read (pre-correction lines 164 and 269). If the
preflight found no publication, it neither reserved bytes nor locked any row.
Under READ COMMITTED, a publication committed between that statement and `_read`
could then be materialized without source/record-byte reservation. The independent
review reproduced a 168-byte source being loaded with one-byte source and record
limits while both budget counters remained zero.

The correction rejects an absent preflight immediately with `SourceNotFound`
(`postgres_chunks.py:165`). A new operation may observe the later publication and
must perform normal budget reservation. No ranking/analyzer parameters, evaluation
labels, SQL statement text, schema, or harness behavior were changed for this fix.

A new unit regression failed against the original implementation with
`AssertionError: unreserved source read after absent preflight`:

```powershell
.venv/Scripts/python.exe scripts/run_tests.py tests/test_lexical_retrieval.py -k absent_budget_preflight
```

The meaningful red run reported **1 failed, 57 deselected in 0.33s**; deselections
were only this targeted reproduction. The corrected test verifies no source read,
zero counters, sanitized `SourceNotFound`, rollback, and connection close.

The real PostgreSQL regression orders an independent publication and ingestion
commit after an absent preflight using events and bounded waits. The original read
still rejects the absence; its counters remain zero. A later read sees the new
publication and rejects its source size through `ChunkReadBudgetExceeded`. The
reviewer re-inspected the correction and both regressions and confirmed the sole
standards finding was resolved. No additional demonstrated standards defects remain.

### Specification review

The independent specification review found no additional demonstrated defects in
authority before scoring, full selected bindings, fallback reselection, budgets,
BM25/analysis, lineage, or evaluation treatment. The actual winner-withdrawal test
and selection code retain lower-ranked eligible candidates, remove only invalid
revisions, recompute statistics, and refill top_k within the documented bounds.
No speculative abstractions, unrelated refactors, or benchmark-specific tuning
were introduced.

### Fresh checkpoint verification

| Check | Command | Fresh result |
|---|---|---|
| Retrieval and harness tests | `.venv/Scripts/python.exe scripts/run_tests.py tests/test_lexical_retrieval.py tests/test_postgres_harness.py` | **71 passed in 0.39s** |
| Complete pure suite, including HTTP | `.venv/Scripts/python.exe scripts/run_tests.py` | **394 passed, 1 warning in 1.56s**, no skips or deselections |
| Native PostgreSQL plus persisted evaluation/restart | `.venv/Scripts/python.exe scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin' --evaluate-retrieval` | **111 passed in 71.60s**, evaluation/restart/cleanup passed, exit 0 |
| Ruff | `.venv/Scripts/python.exe -m ruff check .` | Passed |
| Formatting | `.venv/Scripts/python.exe -m ruff format --check .` | Passed |
| Strict mypy | `.venv/Scripts/python.exe -m mypy src tests scripts examples/chunk_document.py` | Passed, 42 files |
| Lockfile | `uv lock --check --offline` | Passed, 31 packages |
| Locked environment | `uv sync --locked --dev --offline` | Passed |
| Dependency compatibility | `uv pip check` | All 31 packages compatible |
| Whitespace | `git diff --check` and `git diff --cached --check` for the checkpoint | Passed |

The uv commands used the workspace cache. The fresh native run used a new disposable
PostgreSQL 17.11 cluster and UUID-owned schemas with unchanged ownership guards.
Persisted evaluation matched the reference outcomes; restart retained full source,
chunk, and audit records and denied withdrawn content. Normal durability settings
remained on. Safe shutdown/cleanup completed with no task-owned native directory
remaining. The original 393/110 results are carried owner-reported implementation
evidence; the 394/111 results in this section were freshly executed after correction.

The persisted report was regenerated without changing its results or identities:
Recall@3 and MRR@3 remain **0.8182** over 11 answerable cases. Both paraphrase misses
and one incidental-match false-positive case among seven unsupported cases remain
visible. Overlap does not inflate relevant revision counts, unsupported cases remain
outside metric denominators, and scores remain lexical weights rather than confidence.

Docker remains unverified and the existing Starlette/httpx warning remains visible.
Per-source snapshot and later-use authority limits are unchanged. This checkpoint
does not introduce semantic retrieval, push, or deployment.
