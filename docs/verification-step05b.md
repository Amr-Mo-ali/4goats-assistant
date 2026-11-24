# Step 05B verification

## Starting state and scope

Work started on `main` at `5d380db535511decfea613525dc5f334a8fa7790` with a clean
working tree and index. Repository/parent instruction discovery found no filesystem
AGENTS.md; the supplied Context7 instructions applied. The backend-change and
Context7 skills were used. Official E5 documentation, version-specific Sentence
Transformers documentation, and the installed 5.1.1 implementation were consulted.
No unrelated work was present or overwritten.

The preceding checkpoint's **394 pure / 111 native** results were supplied baseline
evidence. The initial results below were fresh executions for Step 05B on this machine,
separate from software-test doubles and from retrieval quality metrics.

Implemented scope: lazy explicit pinned CPU runtime; immutable embedding profile;
role formatting, actual-token preflight, work budgets and vector validation;
exact cosine ranking through the existing guarded authority/reselection path;
real persisted frozen comparison; contract, authority and harness tests. No schema,
SQL, catalog semantics, fixture labels, chunk configuration, or source bytes changed.

## Runtime finding and correction

The first real-model instrumentation exposed a token-count discrepancy for the
mixed Unicode probe with trailing whitespace: direct tokenizer preflight counted
**54 tokens**, while Sentence Transformers' actual encode path counted **53**.
Its pinned Transformer implementation calls `str.strip()` before tokenization.

Preflight now mirrors that operation on the formatted string, without modifying
stored source text or passing rewritten strings to encode. The runtime also rejects
an unexpected lowercasing configuration. The original actual-runtime parity
assertion failed; the corrected explicit model-only command passed, followed by
the full real persisted comparison. Both roles now have equal preflight/encode
counts. No threshold, evaluation label, or chunking parameter was tuned.

## Initial implementation verification, 2026-11-24

Commands ran from the repository root with the existing Python 3.12 environment.
The uv commands used `UV_CACHE_DIR` under ignored workspace `.cache/uv`.

| Check | Command | Result |
|---|---|---|
| Full pure suite, including HTTP | `.venv/Scripts/python.exe scripts/run_tests.py` | **441 passed, 1 warning in 1.66s**; no skips or deselections |
| Native PostgreSQL, both evaluations, restart and cleanup | `.venv/Scripts/python.exe scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin' --evaluate-retrieval --compare-semantic` | **118 passed in 72.81s**; both evaluations and restart passed; exit 0 |
| Ruff | `.venv/Scripts/python.exe -m ruff check .` | Passed |
| Formatting | `.venv/Scripts/python.exe -m ruff format --check .` | Passed, 71 files |
| Strict mypy | `.venv/Scripts/python.exe -m mypy src tests scripts examples/chunk_document.py` | Passed, 48 files |
| Lock consistency | `uv lock --check --offline` | Passed, 76 resolved packages |
| Opt-in locked environment | `uv sync --locked --dev --group semantic --offline` | Passed, 59 installed packages checked |
| Dependency compatibility | `uv pip check` | Passed, all 59 installed packages compatible |
| Existing dependency preservation | Compare HEAD/current parsed lockfile versions | All 31 prior package versions unchanged |
| Frozen baseline preservation | `git diff --exit-code HEAD -- examples/retrieval/corpus.json examples/retrieval/questions.json docs/retrieval-evaluation-step05a.md docs/retrieval-evaluation-reference-step05a.md` | Unchanged |
| Whitespace and index | `git diff --check`, `git diff --cached --check`, and explicit untracked-text whitespace scan | Passed; nine untracked files checked; index empty |

The pure suite adds 45 embedding/dense contract cases and two harness cases to
the prior 394. Deterministic doubles are explicitly labeled and prove no semantic
quality. They cover prefix/original-text preservation, input identity/order,
512/513 token rejection, wrong vector counts/dimensions, NaN/infinity/zero/bool,
profile mismatch, unit vectors, stable zero-score ties, budgets, static failures
without retained exception context, unavailable model/runtime, exact citations,
and lazy ordinary imports.

Seven new real PostgreSQL checks add to the prior 111. They verify that ineligible
persisted text never reaches embedding; independent withdrawal commits while
embedding or cosine scoring is paused; selected-source rechecks return the eligible
fallback without undoing withdrawal; and read-budget, embedding-budget, token-limit,
and inference failures stay explicit. These checks use deterministic vectors only
for orchestration assertions. Events and bounded waits establish race ordering;
the independent withdrawal commit proves no publication lock spans CPU inference.

The new explicit comparison harness flag has success/failure contract tests that
retain both owned-resource cleanup attempts and a failing verification status on
comparison failure. Ownership checks, native shutdown, recovery retention,
publication rules, migrations, and database SQL are unchanged.

The native run used a new disposable **PostgreSQL 17.11** cluster and owned schemas.
Restart retained publications, withdrawn state, chunk sets, and original audit
fields; withdrawn chunks stayed unavailable. `fsync`, `synchronous_commit`, and
`full_page_writes` remained on. Shutdown/cleanup completed; no task-owned
`pg03c-*` native directory remained under `.cache`.

## Real-model execution and quality evidence

The optional group was actually installed, and public weights were downloaded at
revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`. The cold download/load took
about **120.19 seconds**. Cached model-only verification then exited 0 in about
9.29 seconds; the same real checks also passed in the native persisted comparison.

```powershell
uv sync --locked --dev --group semantic
.venv/Scripts/python.exe -m scripts.semantic_comparison --download-model --model-only
.venv/Scripts/python.exe -m scripts.semantic_comparison --model-only
```

Actual probes checked 384-dimensional inference, exactly one adapter prefix per
role, suppression of a deliberately configured default prompt, matching token
counts, and restored batch order against single-input inference. An actual
**1,805-token** synthetic input raised `EmbeddingTokenLimitExceeded` before model
encoding. None of these checks substituted a test double.

The [generated comparison](semantic-comparison-step05b.md) records full model/profile
identities, frozen fingerprints, all 18 per-case rankings, hardware/versions,
timings, counts, and exact citation samples. Both rankers read the same real
persisted eligible sources with unchanged contexts, evaluation time, labels,
and 160/40 character chunking configuration.

| Ranker | Recall@1 | Recall@3 | MRR@3 | Unsupported cases returning hits / 7 |
|---|---|---|---|---|
| Frozen BM25 | 0.7727 | 0.8182 | 0.8182 | 1 |
| Real E5 exact cosine | 0.8182 | 0.9545 | 0.8939 | 6 |

Recall/MRR use only the **11 answerable cases**, macro averaged at document-revision
level. Repeated chunks cannot inflate relevant revision counts; ranks remain
passage ranks. Unsupported cases have their own seven-case denominator.

Both existing paraphrases moved from no BM25 hits to their relevant revision at
rank 1. The Arabic tatweel query regressed from rank 1 to rank 3 (RR 1 to 1/3).
Ambiguous settings recall fell from 1 to 0.5 and RR from 1 to 0.5. The mixed
`FG-UPLOAD-042` lookup retained its relevant revision at rank 1 and exact original
`[0,181)` citation; E5 additionally returned unrelated passages.

E5 returned hits on six unsupported cases, including unrelated queries and cases
whose supporting revision was context/time-ineligible. Those hits are **other
eligible passages**, not an authority bypass, and are not labeled support. The
withdrawn-only scope returned none. Returning top-k whenever eligible candidates
exist is intentional; no score threshold, automatic abstention, or calibrated
answer confidence is claimed.

The initial cached run measured model initialization **8.106s** (load alone **1.666s**),
query encoding **0.281s**, passage encoding **1.980s**, and cosine scoring **0.0038s**.
Full 18-case retrieval wall times were BM25 **11.136s**, E5 **18.271s**. Encoding
counted 17 queries, 121 passages, and 4,794 formatted tokens across 17 ranking
rounds. The report separates import/load, encode-only, cosine-only, and full wall
times; this single run is not a latency/capacity benchmark.

## Warnings and limitations

- The existing Starlette/httpx deprecation warning remains visible. It was not
  filtered or changed to obtain passing tests.
- Git emitted its existing Windows LF-to-CRLF working-copy notices; whitespace
  checks still passed, and existing Arabic text was preserved.
- Hugging Face warned that Windows symlinks were unavailable and used its larger
  copy-based cache. A transient uv cache-rename access warning retried successfully
  during initial installation. Neither warning prevented the real run.
- The untruncated oversized tokenizer probe emitted its expected sequence-length
  warning (1,805 > 512). The adapter rejected it; it was never model-encoded.
- Docker execution remains **unverified**. Native Windows PostgreSQL evidence does
  not establish Docker image startup/restart or Linux runtime compatibility.
- The shared per-source guarded snapshots do not form an atomic cross-source
  snapshot or authorize later caching/generation. Work is bounded, but there is no
  production global deadline, capacity, model-serving concurrency, or vector-cache
  lifecycle claim. The model is explicit and CPU-bound for this experiment.
- The universal optional lock includes platform-specific ML dependencies; CPU
  inference was verified on Windows only. No model weights, caches, credentials,
  database data, or embedding dumps are part of the source changes.
- These 18 synthetic cases do not establish production quality. Approved department
  documents and held-out user questions are required before selecting an approach;
  the higher recall and worse unsupported-hit behavior are both material results.

## Changed files and handoff

- `src/fourgoats_assistant/local_embeddings.py`
- `src/fourgoats_assistant/semantic_retrieval.py`
- `src/fourgoats_assistant/lexical_retrieval.py`
- `scripts/semantic_comparison.py`
- `scripts/retrieval_evaluation.py`
- `scripts/verify_postgres.py`
- `tests/semantic_doubles.py`
- `tests/test_semantic_retrieval.py`
- `tests/postgres/test_semantic_retrieval.py`
- `tests/test_postgres_harness.py`
- `pyproject.toml`
- `uv.lock`
- `docs/semantic-retrieval.md`
- `docs/semantic-comparison-step05b.md`
- `docs/verification-step05b.md`
- `README.md`

The initial Step 05B handoff left these changes unstaged and uncommitted. The
checkpoint below reviews and commits that complete scope with the profile-binding
correction. No push, deployment, or subsequent milestone was started.

## Profile-binding checkpoint

The checkpoint began on `main` at the same base
`5d380db535511decfea613525dc5f334a8fa7790`, with the expected 16 unstaged Step 05B
files and empty index. Existing implementation was preserved. No additional
filesystem AGENTS.md, standards file, or unrelated change was found. The
backend-change and code-review skills were applied; parallel read-only standards
and specification reviews covered the full tracked diff and all nine untracked
files, actual callers, PostgreSQL contracts/SQL, tests, and the frozen evaluation.

### Confirmed finding and regression

Before correction, `SentenceTransformerRuntime` loaded the fixed E5 model, but
`E5Embedder.__init__` independently accepted a different profile. Vector-batch
validation could only compare that supplied profile with its own claimed identity,
so it could not establish the actual model revision. The demonstrated all-zero
revision configuration therefore could mislabel output vectors.

The deterministic loader regression constructs the concrete runtime at the pinned
revision and supplies incompatible model ID, revision, and dimension profiles.
It asserts rejection at construction with no tokenizer/encoder call and sanitized
exception data. This is a contract reproduction, not real-model inference evidence.

```powershell
.venv/Scripts/python.exe scripts/run_tests.py tests/test_semantic_retrieval.py -k concrete_runtime_rejects
```

Before correction: **3 failed, 45 deselected in 0.16s**, each `DID NOT RAISE
EmbeddingProfileMismatch`. After correction and the additional tests: **3 passed,
51 deselected in 0.05s**. Deselections are limited to this targeted reproduction;
the complete pure suite runs without skips or deselections.

The correction adds the frozen runtime-owned `EmbeddingModelIdentity` and one
`require_compatible` rule in `local_embeddings.py`. Concrete model identity is
read-only; the rule runs at embedder construction and before every embed. Model
ID, revision, and dimension must match, and effective token limit cannot exceed
native capacity. Deterministic doubles declare an explicit compatible identity.
Six additional cases cover stricter limits at/beyond the boundary for both roles,
native-capacity rejection, and ordinary embedder reconfiguration rejected before
tokenization or budget consumption. The default pinned profile/hash, prefixes,
token-preflight behavior, authority, budgets, and citations are preserved.

The runtime owns model properties/native capacity; the embedder profile owns
formatting/preprocessing and its effective limit. A stricter token limit changes
profile identity without relabeling or reloading the model. Errors remain static
with no content, structured payload, or retained exception cause/context.

### Standards review

No additional demonstrated standards or correctness findings. Review confirmed
lazy optional imports, runtime/profile binding, guarded authority/reselection,
cumulative budgets, complete receipts/citations, static failures, and unchanged
existing dependency versions. No impactful heuristic code smell was established.

### Specification review

No additional specification findings. Original-text tokenization, actual runtime
prompt/order checks, authority outside inference, bounded fallback selection,
frozen labels/configuration, and honest unsupported/regression reporting align
with the task. The reviewers executed no native/ML checks; fresh execution below
belongs to the checkpoint verification, not the read-only review.

### Fresh checkpoint verification

| Check | Command | Fresh result after correction |
|---|---|---|
| Targeted regression | `.venv/Scripts/python.exe scripts/run_tests.py tests/test_semantic_retrieval.py -k concrete_runtime_rejects` | **3 passed, 51 deselected in 0.05s** |
| Embedding/dense and harness cases | `.venv/Scripts/python.exe scripts/run_tests.py tests/test_semantic_retrieval.py tests/test_postgres_harness.py` | **69 passed in 0.86s** |
| Full pure suite, including HTTP | `.venv/Scripts/python.exe scripts/run_tests.py` | **450 passed, 1 warning in 2.10s**, no skips/deselections |
| Native PostgreSQL plus BM25/real E5 evaluations, restart/cleanup | `.venv/Scripts/python.exe scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin' --evaluate-retrieval --compare-semantic` | **118 passed in 78.00s**, both evaluations/restart/cleanup passed, exit 0 |
| Ruff / formatting | `.venv/Scripts/python.exe -m ruff check .` / `.venv/Scripts/python.exe -m ruff format --check .` | Passed; 72 files formatted |
| Strict mypy | `.venv/Scripts/python.exe -m mypy src tests scripts examples/chunk_document.py` | Passed, 48 files |
| Lockfile / selected environment / dependencies | `uv lock --check --offline`; `uv sync --locked --dev --group semantic --offline`; `uv pip check` | Passed; 76 resolved / 59 installed, compatible |
| Frozen baseline and existing dependencies | HEAD fixture/report diff and parsed lock comparison | Unchanged BM25 fixtures, labels and reports; all 31 prior package versions unchanged |

The native run used a fresh owned PostgreSQL 17.11 cluster. Normal durability
settings remained on; restart retained full publication/chunk/audit state and
denied withdrawn content. Safe shutdown/cleanup succeeded with no task-owned
`pg03c-*` directory remaining. PostgreSQL results above are fresh, rather than
carried from the unchanged SQL implementation.

The actual pinned CPU runtime additionally rejected all three incompatible model
configurations before model encoding and accepted a compatible 32-token profile,
rejecting text above that stricter limit before encoding. The generated report
records `incompatible_profiles_rejected_before_encode` and
`stricter_token_limit_enforced` as true, alongside the existing prefix/order/token
parity and 1,805-token rejection checks. These are real cached-model observations,
distinct from the deterministic loader regression and PostgreSQL vector doubles.

The regenerated comparison preserves the original default profile identity and all
rankings/metrics: BM25 Recall@1 **0.7727**, Recall@3/MRR@3 **0.8182**; E5 Recall@1
**0.8182**, Recall@3 **0.9545**, MRR@3 **0.8939**. Both paraphrases remain rank-1
successes; Arabic tatweel/ambiguous-settings regressions and unsupported hits
**1/7 versus 6/7** remain visible. No fixtures or thresholds changed.

Fresh timings: model initialization **28.432s** (load alone **2.099s**), BM25 wall
**13.641s**, E5 wall **17.459s**, query encoding **0.364s**, passage encoding
**2.228s**, cosine scoring **0.0039s**. Evaluation counts remain 17 encoded queries,
121 passages, 4,794 formatted tokens and 17 ranking rounds over 18 cases. The
earlier 441/118 test counts and earlier model timings above are carried initial
implementation evidence; this section and the regenerated comparison are the
fresh checkpoint evidence. Single-run timing differences are not capacity claims.

The existing Starlette/httpx warning remains visible; no warnings, assertions or
test selections were weakened. Docker remains unverified. The authority and
synthetic-quality limitations documented above are unchanged.

The complete 16-file milestone, including untracked files and this correction, is
reviewed and staged explicitly for the authorized local checkpoint. Staged scope
excludes weights, caches, credentials, environment files, and database/recovery
data. Whitespace checks include `git diff --cached --check`. No amend, push,
deployment, or next milestone is part of this checkpoint.
