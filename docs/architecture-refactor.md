# Architecture refactor: modular monolith

The complete A/B/C and revised D1-D8 refactor is accepted as a local architecture
checkpoint. The earlier sections retain their implementation-time ownership,
verification and uncommitted working-tree records. The final acceptance section
records the reviewed checkpoint scope, verification provenance and remaining limits.

## Phase A checkpoint record

Implemented on 2026-11-26 in `E:\4goats-assistant-architecture`, branch
`codex/architecture-isolation`, starting at
`46de5687a928a47dbb7ae1ea50d06ddf265148d6`. This is the selected contracts-only
first review checkpoint. Guarded retrieval extraction and later architectural
phases are not included. No commit or staging is part of this handoff.

## Responsibility and dependency change

Shared retrieval values and the guarded-reader port now have the canonical owner
`fourgoats_assistant.application.retrieval.contracts`. Answering, semantic
retrieval, CLI/evaluation/audit tooling and existing tests import shared contracts
from that owner instead of a BM25 implementation. This removes algorithm-module
ownership of the interface without replacing the interface or changing ranking.

| Existing public import | Canonical definition |
|---|---|
| `lexical_retrieval.InvalidRetrievalInput` | `application.retrieval.contracts.InvalidRetrievalInput` |
| `lexical_retrieval.RetrievalLimits` | `application.retrieval.contracts.RetrievalLimits` |
| `lexical_retrieval.RevisionScope` | `application.retrieval.contracts.RevisionScope` |
| `lexical_retrieval.RetrievalRequest` | `application.retrieval.contracts.RetrievalRequest` |
| `lexical_retrieval.RetrievalStatus` | `application.retrieval.contracts.RetrievalStatus` |
| `lexical_retrieval.RetrievedPassage` | `application.retrieval.contracts.RetrievedPassage` |
| `lexical_retrieval.RetrievalResult` | `application.retrieval.contracts.RetrievalResult` |
| `lexical_retrieval.GuardedChunkReader` | `application.retrieval.contracts.GuardedChunkReader` |
| `search_analysis.ANALYZER_VERSION`, `RANKER_VERSION` | `application.retrieval.provenance` |

Legacy paths re-export the exact canonical objects, with no wrappers, subclasses,
or duplicated definitions. Constructor fields, defaults, validation, enum values,
and the existing lexical-worded error message are preserved. Serialized default
lexical provenance labels remain `ar-en-conservative/1` and `bm25-positive-idf/1`.
The data-only provenance owner prevents default fields from importing scoring code.
BM25 parameters, analysis and scoring remain in their existing implementation.

Contract imports may use the existing publication, eligibility, chunking,
ingestion-receipt and read-budget contracts. Those existing definitions are reused,
not copied into a new model hierarchy. Neutral contract imports must not reach
rankers, telemetry construction, entrypoints, concrete integrations or optional
SDKs. Application package initializers perform no construction or eager re-exports.

The new tests enforce canonical imports for shared contracts, block integration
imports in a fresh subprocess, and assert identity at all eight compatibility
exports. Default result provenance is checked against the unchanged public values.
An AST comparison against the checkpoint established that all eight moved class
definitions, `_retrieve_guarded`, `LexicalRetrieval`, `analyze` and `bm25_scores`
retain their implementation bodies.

## Execution path and ownership

The existing CLI still constructs its explicit reader, scope, selected retriever,
provider and observer. An answer request uses the canonical retrieval request;
`GroundedAnswerService` calls its existing retriever port. BM25 and dense retrieval
still use the same guarded loading, ranking and selected-binding recheck path.
The unchanged guarded reader receives the same explicit request time and cumulative
read budget. Answering still rechecks before sending, makes at most one generation
attempt, validates structured claims, rechecks authority and renders citations.

No port methods, transaction boundaries or ownership rules changed. PostgreSQL
adapters still own fresh connections, publication-row coordination, commit/rollback
and cleanup. Groq still owns its bounded SDK request/client lifetime. HTTP still
owns its cancellation-safe observer lifespan; CLI/evaluation retain their existing
shutdown behavior. The effective-application-environment override, inherited-header
refusal, privacy filtering, and Step 06 final-failure metadata retention remain.

This applies dependency inversion to an already shared reader interface: consumers
can name the contract without importing a ranker. It separates contract ownership
from algorithm changes while preserving substitutability and existing behavior.
It does not introduce an interface per class or a new strategy/registry framework.

## Isolation and baseline preparation

The original checkout remains on `main` at the checkpoint. Before/after records
compare its branch, HEAD, index entries, tracked-file hashes and virtual-environment
configuration. The worktree uses a new virtual environment with the locked dev,
generation and observability groups, a separate cache, and copy-mode installation.
No original virtual environment, actual `.env`, database data or weights were copied.

The new Git checkout converted example line endings. After verifying identical
Git-clean blobs, only tracked synthetic example bytes were copied from the original
checkout so frozen source digests remained exact. No fixture definitions, expected
hashes, product content or assertions changed.

Offline setup initially lacked Hatch's cached editable-build dependency; seeding
the existing cached build artifacts resolved it without a download. An initial
baseline run had 520 passes and 16 setup errors from the shared pytest temporary
directory. Task-owned temporary paths resolved those setup errors. Windows option
quoting was corrected and the malformed task-owned temporary directory was removed.
The successful baseline below predates production edits; no failing assertion was
weakened or skipped.

## Fresh baseline and candidate verification

All following results were obtained in the isolated checkout during this slice,
using `.venv/Scripts/python.exe` and synthetic, tracing-disabled configuration.
They are not the historical observability handoff counts.

| Check | Baseline | Phase A candidate |
|---|---|---|
| Full pure suite, including HTTP | 536 passed, existing warning | 547 passed, existing warning; 11 new contract checks |
| Groq SDK/mock and Langfuse/OTel in-memory | 34 passed | 34 passed |
| Strict mypy, including tests/scripts/example | Passed, 67 files | Passed, 72 files |
| Ruff lint and format | Passed | Passed, 102 Python files formatted |
| Offline lockfile / installed compatibility | 92 locked / 50 installed, passed | Same, passed |
| Native PostgreSQL shared/integration suite | 124 passed in 92.73s | 124 passed in 89.10s |
| Persisted evaluation, restart/durability/cleanup | Passed | Passed; generated report exactly matches baseline |
| Frozen reference evaluation | 18 cases retained | All result values and report exactly match baseline |
| Optional SDKs absent | Not required for baseline | Neutral contracts import in separate 31-package environment |
| Installed wheel outside source checkout | Not required for baseline | Canonical imports, compatibility, console commands and startup target passed |

Actual verification commands, executed by the task driver with worktree-local
temporary paths and logs:

```powershell
.venv/Scripts/python.exe scripts/run_tests.py
.venv/Scripts/python.exe -m pytest -q --generation-tests --observability-tests tests/generation tests/observability --tb=short
.venv/Scripts/python.exe -m ruff check .
.venv/Scripts/python.exe -m ruff format --check .
.venv/Scripts/python.exe -m mypy --strict src tests scripts examples/chunk_document.py
uv lock --check --offline --python .venv/Scripts/python.exe
uv pip check --python .venv/Scripts/python.exe
.venv/Scripts/python.exe -m scripts.retrieval_evaluation --output .cache/architecture/final/reference.md
```

For baseline and final native verification the task driver delegates the existing
`scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin'
--evaluate-retrieval` invocation. It changes only the evaluation child's report
destination to `.cache/architecture/<baseline-or-final>/persisted-reference.md`.
The actual native tests, migration/concurrency cases, owned-server validation,
durability settings, restart probe and independent cleanup are unchanged.

The packaging check uses `uv build --offline --wheel`, then installs the wheel
without resolving dependencies into a separate environment prepopulated from the
lockfile. Imports run outside the source directory without `PYTHONPATH`. The server
entrypoint is exercised with a Uvicorn double; no server is started. Installed
`fourgoats-answer --help`, `fourgoats-catalog-schema --help`, their module equivalents,
all evaluation/audit module help paths, and `examples/chunk_document.py` passed.
Logs, exact evaluation values, original-checkout snapshots, wheel and driver copies
are retained under ignored `.cache/architecture`.

## Residual coupling at the Phase A checkpoint

`semantic_retrieval` still imports `_retrieve_guarded` from `lexical_retrieval`.
Extracting that shared orchestration is Phase B and is deliberately deferred until
this contracts-only checkpoint is reviewed. Publication/service separation, shared
identity/time ownership, runtime/infrastructure separation, telemetry construction
and CLI/bootstrap extraction also remain future work. No empty packages for those
future responsibilities were created.

Python class `__module__` values now identify the canonical contract owner. The
inspected persistence encodings store explicit values/IDs rather than Python class
names; legacy imports still resolve to the same objects. Native spawn-process tests
pass. Undocumented external object serialization is not established by that evidence.

No models were loaded, no weights were downloaded, and no live provider or telemetry
requests were made. Real-model E5 parity remains carried evidence because this slice
does not change its runtime/profile/scoring implementation. Live Groq quality,
live Langfuse delivery and Docker remain unverified. Existing Starlette/httpx and
Git newline notices remain visible. Historical verification reports are preserved.


## Phase B: shared guarded retrieval

Implemented on 2026-11-26 on the existing `codex/architecture-isolation` branch,
still at HEAD `46de5687a928a47dbb7ae1ea50d06ddf265148d6`. The accepted Phase A
working tree, not committed HEAD, was captured before editing. Phase A and Phase B
remain unstaged and uncommitted; Phase C has not begun.

### Ownership and exact move comparison

`application.retrieval.guarded.retrieve_guarded` now owns scoped loading, the
single cumulative chunk-read budget, unavailable-source handling, deterministic
candidate selection, full selected-receipt comparisons and bounded reselection.
It consumes the existing reader/scope/request contracts and scoring callable.
It imports neither ranker, the lexical analyzer, nor concrete adapters.

Both `LexicalRetrieval` and `DenseRetrieval` import the canonical `guarded` module
and call its supported `retrieve_guarded` function. BM25 analysis, positive-score
filter selection, and formulas remain with their lexical implementation. Semantic
prefixing/embedding validation, cosine scoring, work counters and timing remain
with the existing semantic/embedding implementations. Dense retrieval supplies
the same explicit provenance and `positive_only=False` arguments as before.

The moved function's complete AST, including signature/defaults, matches the saved
accepted Phase A `_retrieve_guarded` after normalizing only its function name.
Both ranker bodies match their Phase A ASTs after normalizing only the old helper
call to the canonical module-qualified call. `_UNAVAILABLE` and the default
provenance strings are unchanged. There is one orchestration implementation.

Inspection of source, scripts, tests, doubles, examples and monkeypatch targets
found that the private helper's only callers were the two rankers. They are now
migrated; no compatibility alias for that private name is retained. Phase A's
eight public contract compatibility exports and lexical provenance exports remain.
No other supported constructor, command, module invocation or entry-point target
changed.

The implementation changes are relocation, renaming, import/call updates and new
focused verification. No algorithm, authority, budget, exception-handling, SQL,
prompt, profile, fixture, label or dependency behavior was rewritten. New tests
add coverage rather than modifying existing assertions.

Legacy telemetry coupling is intentionally retained: `guarded` imports the existing
SDK-free `Telemetry` and `NO_TELEMETRY`. That module also owns lazy configuration
and adapter construction. This is not full application-layer isolation; separating
those responsibilities remains the later telemetry phase. The extraction adds no
SDK import or initialization. Observation names, parentage, metadata, privacy and
failure handling remain unchanged.

### Actual Phase B scope versus carried Phase A

Only these six project paths differ from the saved accepted Phase A baseline:

- Updated `src/fourgoats_assistant/lexical_retrieval.py`: delegate shared work and
  retain the public contract/provenance exports.
- Updated `src/fourgoats_assistant/semantic_retrieval.py`: remove its lexical
  implementation dependency and use the shared canonical module.
- Added `src/fourgoats_assistant/application/retrieval/guarded.py`: the moved shared
  implementation with the same scoring-callable interface.
- Added `tests/test_guarded_retrieval.py`: eight focused cases.
- Updated this report and the README checkpoint description.

The other accepted Phase A files retain their exact bytes. All existing test files,
Phase A canonical contracts and initializers, examples, source artifacts, lockfile,
manifest, SQL and historical reports remain unchanged from the Phase B baseline.
The combined working tree has 17 modified tracked and eight untracked project files.
Task drivers, snapshots, logs, reports and the wheel remain ignored artifacts under
`.cache/architecture-phase-b`, rather than part of the project diff.

### Fresh Phase B verification

The pre-edit focused suite passed 173 tests. Its reference evaluation captured all
18 BM25 cases from the accepted Phase A working tree. After extraction:

| Check | Fresh Phase B result |
|---|---|
| Focused lexical, semantic, answer, contract, telemetry and new guarded tests | 181 passed, existing warning |
| Complete pure suite, including HTTP | 555 passed, one existing warning in 5.67s |
| Groq SDK/mock and Langfuse/OTel in-memory suites | 34 passed in 2.04s |
| Native PostgreSQL shared/integration suite | 124 passed in 94.45s |
| Persisted evaluation, durability, restart and owned-resource cleanup | Passed; report exactly matches Phase A's retained persisted report |
| Frozen BM25 reference evaluation | All 18 exact result values and report match the fresh pre-edit Phase B baseline |
| Ruff lint / format | Passed; 105 Python files formatted |
| Strict mypy over source, tests, scripts and example | Passed; 74 files |
| Offline lockfile / installed dependency consistency | Passed; 92 locked and 50 installed packages; no installation/change |
| Wheel/import/startup and command smoke checks | Passed, offline in existing environments |

The eight new cases cover two fresh subprocess import scenarios, both rankers'
actual use of the canonical shared function, and each ranker's fallback after a
selected source becomes unavailable or its ingestion audit binding changes while
publication identity remains the same. The fallback checks retain sorted read
order, a single shared budget, two ranking rounds and dense encoding/text counts
at the configured work limit. Existing native tests exercise unavailable/current
authority, withdrawal during CPU work, cumulative recheck budgets, storage failures,
corruption and deterministic reselection. Existing answer and in-memory observation
tests retain provider-call counts, authority checks, trace nesting and privacy.

The 18 evaluation cases use production `LexicalRetrieval`/BM25 with
`ar-en-conservative/1` and `bm25-positive-idf/1`. Reference mode uses the synthetic
`ReferenceReader`; persisted mode uses `PostgresChunkSetCatalog` on the task-owned
native server and checks equality against reference results. No embedding runtime
or real model produced these evaluation results. Dense behavior here is verified
using the explicitly labeled deterministic runtime double, not model inference.

Commands below were invoked by the task driver using the existing worktree Python,
tracing-disabled synthetic process configuration, cache-disabled pytest and unique
task-owned temporary paths:

```powershell
.venv/Scripts/python.exe -B scripts/run_tests.py tests/test_guarded_retrieval.py tests/test_lexical_retrieval.py tests/test_semantic_retrieval.py tests/test_grounded_answer.py tests/test_retrieval_contracts.py tests/test_telemetry.py
.venv/Scripts/python.exe -B scripts/run_tests.py
.venv/Scripts/python.exe -B -m pytest -q --generation-tests --observability-tests tests/generation tests/observability --tb=short
.venv/Scripts/python.exe -B -m ruff check .
.venv/Scripts/python.exe -B -m ruff format --check .
.venv/Scripts/python.exe -B -m mypy --strict src tests scripts examples/chunk_document.py
uv lock --check --offline --python .venv/Scripts/python.exe
uv pip check --python .venv/Scripts/python.exe
.venv/Scripts/python.exe -B -m scripts.retrieval_evaluation --output .cache/architecture-phase-b/final/reference.md
```

The native check delegates the documented harness:

```powershell
.venv/Scripts/python.exe -B scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin' --evaluate-retrieval
```

Only the evaluation child report destination is redirected into the Phase B
artifact directory. The harness's complete shared/integration selection includes
retrieval, answers, migration, concurrency, transaction/failure and process checks;
restart and cleanup use its unchanged ownership protections. No tracked historical
report is overwritten.

`uv build --offline --wheel` packages the candidate. The resulting wheel is imported
directly outside the source tree using the existing minimal environment, where Groq,
Langfuse/OTel, Torch and Sentence Transformers are absent. It checks semantic imports
without lexical implementation imports, canonical module identity, Phase A public
contract identity and the unchanged server entry-point target with a Uvicorn double.
Existing installed console `--help` commands, module/evaluation/audit help paths and
the synthetic chunking example also pass. No package/dependency installation is
performed. The first smoke command was not executed because automatic approval
review hit a usage limit; the approved retry completed successfully.

### Isolation and remaining work

Before/after snapshots compare the original checkout's branch, HEAD, index and all
tracked content hashes. It remains clean on `main` at the original checkpoint.
The isolated index is unchanged and contains no staged Phase A or Phase B changes.
Disposable native resources were cleaned by the documented harness. No unrelated
temporary resource was removed.

Phase C and all later phases remain pending: domain/publication ownership, shared
identity/time support, concrete embedding runtime separation, PostgreSQL internals,
telemetry/configuration construction and CLI/bootstrap composition. They are not
included in this checkpoint. No new registry, generic pipeline or interface was
introduced.

Real-model E5 parity is carried evidence only. No live provider/export request,
model load or weight download occurred. Live Groq quality, live Langfuse delivery
and Docker remain unverified. The existing Starlette/httpx warning remains visible.


## Phase C: document/publication ownership and shared policies

Implemented on 2026-11-29 in the existing isolated worktree and branch, still at
HEAD `46de5687a928a47dbb7ae1ea50d06ddf265148d6`. The accepted current A/B
working tree was saved before editing under ignored
`.cache/architecture-phase-c/phase-ab-files`, with a hash/index/state manifest.
Committed HEAD alone is not this behavioral baseline. Phase A/B/C remain unstaged
and uncommitted. Phase D has not begun.

### Current ownership and dependency inversion

| Former definition owner | Canonical owner and responsibility |
|---|---|
| `document_metadata` | `domain.documents.metadata`: unchanged Pydantic metadata values, validation and applicability ordering |
| `document_artifact` | `domain.documents.artifact`: immutable bytes, digest/size validation and artifact builder |
| `document_eligibility` | `domain.documents.eligibility`: request context, eligibility values and ordered eligibility policy |
| `publication` values/errors/authorization | `domain.publication`: revision identity, publication record/state, invariants, authorization and relevant errors |
| `publication.PublicationCatalog` and `PublicationService` | `application.publication.service`: atomic storage port and existing command orchestration together |
| `document_chunking._identity` | `domain.identity.deterministic_identity`: shared ordered JSON/SHA-256 operation |
| `publication._audit_time` | `domain.publication.normalize_publication_time`: publication-specific audit-time policy |

The document modules retain their useful separate boundaries and Pydantic validation.
Publication errors and audit-time validation live with publication domain values,
so their dependency graph needs no error/time cycle. Domain imports only other
domain modules and standard/Pydantic libraries. New package initializers contain
only docstrings. No ranker, application port/service, telemetry, entry point,
adapter or optional SDK is imported by domain code.

`PublicationService` consumes its co-located `PublicationCatalog` port and domain
objects. It imports neither in-memory nor PostgreSQL storage. Both existing
adapters stay at their original locations and consume canonical domain values.
For example, a caller may inject `InMemoryPublicationCatalog` into
`PublicationService`, while the same application code works with PostgreSQL or the
minimal catalog double exercised under the import blocker. Storage implements the
port's full-record compare/exchange semantics; the service retains authorization,
immutable binding, exact retry and withdrawal orchestration. This is dependency
inversion without moving command policy into an adapter or adding a registry.

The catalog port retains insert-only `expected=None`, full-record comparisons,
identity-mismatch errors, unchanged state on failed comparison, and storage-failure
propagation. Service definitions are unchanged except for the canonical audit-time
name/imports. Authorization still precedes command/retry work. Publication requires
public/approved metadata for a new binding, exact retries retain original identity
and audit fields, delayed retries cannot restore withdrawn records, and revisions
coexist without automatic latest-version selection.

### Compatibility and identity/time decisions

The four former document/publication modules are thin same-object compatibility
facades. They preserve supported classes, enums, exceptions, functions, annotated
metadata types and the artifact size constant. Existing private cross-feature
policy paths are retained as assignments to the canonical functions:
`document_chunking._identity` and `publication._audit_time`. All internal callers
now use the supported canonical operations; the aliases introduce no second
implementation or validation path.

The identity function differs only in name. It retains the ordered input arrays,
`json.dumps(..., ensure_ascii=True, separators=(",", ":"))`, ASCII encoding and
SHA-256 bytes, without normalization. Chunking, ingestion, embedding profiles/input
IDs and evaluation provenance all use this operation. Search analysis and chunking
remain at their existing locations.

Audit time remains publication-specific. The renamed function preserves accepted
inputs, awareness checks, UTC normalization, conversion overflow handling and
`InvalidPublicationTime` identity. It raises outside the overflow handler to avoid
retaining conversion data in exception context. Retrieval retains its existing
translation to sanitized `InvalidRetrievalInput`; ingestion and storage retain their
original errors. No configurable universal time utility was introduced.

Moved classes now report canonical `__module__` owners. Inspected persistence uses
explicit metadata JSON, byte encodings, string enum values and timestamps, rather
than Python module-qualified class identities. The native spawn/process and codec
checks pass. Legacy import attributes still identify the canonical objects; no
unsupported external pickle guarantee is inferred from this evidence.

### Definition and scope comparison against accepted A/B

Complete document module ASTs match A/B except for imports. Every publication
domain/port/service definition matches after normalizing only the audit-time name
and imports. The identity function matches after normalizing only its name.
All 70 other existing Python files match after removing import statements and
normalizing the two policy call names (accounting separately for the moved identity
function and its compatibility assignment). Existing assertions were not weakened.

Accepted A/B contract ownership and compatibility exports remain intact. Shared
guarded retrieval retains its exact selection body; only its publication import
changes. Canonical imports were migrated across retrieval, ingestion, embeddings,
answers/CLI, memory/PostgreSQL adapters, codecs, harnesses, tests/doubles and the
synthetic example. SQL, schema tooling, migration fixtures, dependency manifest,
lockfile, model profiles, labels, prompts and content fixtures remain unchanged.
HTTP, telemetry and provider implementations also retain their A/B bytes.

Phase C adds nine implementation/package files and `tests/test_domain_ownership.py`.
The latter adds fourteen checks: five groups of same-object exports, known private
aliases, six fresh-process dependency checks (including executable service commands
through a minimal catalog port), inert package initializers, and canonical caller
imports. The compatibility regression caught aliases removed by unused-import
cleanup during implementation; explicit alias assignments now pass.

The Phase C delta is 52 project paths: 10 added and 42 updated against A/B. The exact
inventory follows at the end of this section. The combined A/B/C project diff is
separate from ignored drivers, snapshots, logs, temporary tests and wheels.

### Fresh Phase C verification

| Check | Fresh result |
|---|---|
| Pre-edit metadata/artifact/eligibility/publication/chunking/ingestion/profile/codec suite | 369 passed |
| Same focused suite plus new ownership checks | 383 passed in 4.10s |
| Full pure suite, including HTTP and accepted A/B regressions | 569 passed in 8.64s; existing Starlette/httpx warning |
| Existing Groq SDK/mock and Langfuse/OTel in-memory suites | 34 passed in 6.31s |
| Shared publication contracts and complete native PostgreSQL suite | 124 passed in 99.15s |
| Native persisted BM25 evaluation, restart/durability and cleanup | Passed; persisted report exactly matches accepted B |
| Frozen reference evaluation | All 18 BM25 result values and report exactly match pre-edit A/B |
| Captured framing, chunk/config/ingestion and embedding profile/input identities | Exact pre/post equality |
| Ruff / formatting / strict mypy | Passed; 115 formatted files and 84 type-checked files |
| Offline lock and installed dependency consistency | Passed; 92 locked, 50 installed; no dependency change |
| Offline wheel, SDK-free import/port checks, installed command help and example | Passed; no package installation |

Captured identities include all published synthetic corpus records under three
existing chunk configurations, complete chunk fields/offsets/text, ingestion IDs,
content digests, default/two-dimensional embedding profiles and role-specific input
IDs. Framing vectors include Unicode, NUL, a surrogate, numeric/boolean/null values
and ambiguous-concatenation alternatives. This is deterministic identity evidence,
not model inference. Existing time regressions freshly cover invalid/retry inputs,
UTC conversion underflow/overflow, no mutation, typed errors and exception hygiene.

The 18 cases use production `LexicalRetrieval`/BM25: `ReferenceReader` for reference
mode and `PostgresChunkSetCatalog` on the task-owned native server for persisted
mode. They use no embedding/model runtime. Dense tests use the explicitly labeled
deterministic runtime double. No fresh real-E5 parity is claimed.

The task driver invokes these commands using the existing worktree environment,
synthetic tracing-disabled process configuration, offline model flags, cache-disabled
pytest and unique task-owned temporary directories:

```powershell
.venv/Scripts/python.exe -B scripts/run_tests.py tests/test_document_metadata.py tests/test_document_artifact.py tests/test_document_eligibility.py tests/test_publication.py tests/test_document_chunking.py tests/test_chunk_ingestion.py tests/test_semantic_retrieval.py tests/test_postgres_codec.py tests/test_domain_ownership.py
.venv/Scripts/python.exe -B scripts/run_tests.py
.venv/Scripts/python.exe -B -m pytest -q --generation-tests --observability-tests tests/generation tests/observability --tb=short
.venv/Scripts/python.exe -B -m ruff check .
.venv/Scripts/python.exe -B -m ruff format --check .
.venv/Scripts/python.exe -B -m mypy --strict src tests scripts examples/chunk_document.py
uv lock --check --offline --python .venv/Scripts/python.exe
uv pip check --python .venv/Scripts/python.exe
.venv/Scripts/python.exe -B -m scripts.retrieval_evaluation --output .cache/architecture-phase-c/final/reference.md
.venv/Scripts/python.exe -B scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin' --evaluate-retrieval
uv build --offline --wheel --out-dir .cache/architecture-phase-c/dist --python .venv/Scripts/python.exe
```

As in B, the native driver changes only the evaluation child's output destination
to `final/persisted-reference.md`; test selection, migration/concurrency/failure
checks, owned-server validation, durability, restart and independent cleanup remain
the documented harness behavior. Only imports changed in the harness itself.
The task-owned PostgreSQL directory is removed after confirmed shutdown; unrelated
temporary resources are not removed.

The wheel is imported directly outside source in the existing minimal SDK-free
environment without installation. All six new canonical owner modules are exercised
under the dependency blocker there, including publication commands through a minimal
catalog port. Legacy/canonical identities, A/B retrieval ownership, absent optional
SDKs, unchanged entry points and the server startup target with a Uvicorn double
pass. Existing installed answer/catalog console help, module/evaluation/audit help
and the synthetic chunking example pass. Wheel source bytes match the candidate.
The offline build succeeds despite packaging-cache warnings; no download is enabled.

Logs and captured values are retained under ignored
`.cache/architecture-phase-c/{baseline,final}` with the A/B baseline and task driver.
These are new Phase C runs; earlier A/B or observability suite counts are not
presented as fresh C verification. Historical reports remain unchanged.

### Isolation and remaining architecture

The original checkout remains on `main` at the same HEAD. Its tracked paths/content
and index match the pre-edit snapshot; unrelated untracked `.vscode/settings.json`
remains untouched and was not opened. The isolated index remains unchanged with
no staged changes. All A/B/C work remains uncommitted.

Phase D and later work remain pending: PostgreSQL transaction seams and storage
internals, concrete embedding-runtime separation, telemetry/configuration ownership,
and CLI/bootstrap composition. Retrieval still imports the existing SDK-free
telemetry module, which also owns lazy configuration/adapter construction. No full
architecture completion or full application-layer isolation is claimed.

Real-model E5 evidence remains carried. Live Groq quality, live Langfuse delivery
and Docker remain unverified. No live requests, model loading, weight downloads,
dependency changes or original-checkout writes occurred. No requested check is
blocked at this checkpoint.

### Exact Phase C project inventory relative to A/B

- `README.md`
- `docs/architecture-refactor.md`
- `examples/chunk_document.py`
- `scripts/answer_evaluation.py`
- `scripts/retrieval_evaluation.py`
- `scripts/semantic_comparison.py`
- `scripts/verify_postgres.py`
- `scripts/verify_tracing.py`
- `src/fourgoats_assistant/answer_cli.py`
- `src/fourgoats_assistant/application/publication/__init__.py` (added)
- `src/fourgoats_assistant/application/publication/service.py` (added)
- `src/fourgoats_assistant/application/retrieval/contracts.py`
- `src/fourgoats_assistant/application/retrieval/guarded.py`
- `src/fourgoats_assistant/chunk_ingestion.py`
- `src/fourgoats_assistant/document_artifact.py`
- `src/fourgoats_assistant/document_chunking.py`
- `src/fourgoats_assistant/document_eligibility.py`
- `src/fourgoats_assistant/document_metadata.py`
- `src/fourgoats_assistant/domain/__init__.py` (added)
- `src/fourgoats_assistant/domain/documents/__init__.py` (added)
- `src/fourgoats_assistant/domain/documents/artifact.py` (added)
- `src/fourgoats_assistant/domain/documents/eligibility.py` (added)
- `src/fourgoats_assistant/domain/documents/metadata.py` (added)
- `src/fourgoats_assistant/domain/identity.py` (added)
- `src/fourgoats_assistant/domain/publication.py` (added)
- `src/fourgoats_assistant/local_embeddings.py`
- `src/fourgoats_assistant/postgres_catalog.py`
- `src/fourgoats_assistant/postgres_chunks.py`
- `src/fourgoats_assistant/publication.py`
- `src/fourgoats_assistant/publication_catalog.py`
- `tests/conftest.py`
- `tests/observability/test_langfuse_tracing.py`
- `tests/postgres/test_chunk_migration.py`
- `tests/postgres/test_concurrency.py`
- `tests/postgres/test_grounded_answer.py`
- `tests/postgres/test_ingestion.py`
- `tests/postgres/test_ingestion_concurrency.py`
- `tests/postgres/test_retrieval.py`
- `tests/postgres/test_semantic_retrieval.py`
- `tests/postgres/test_storage.py`
- `tests/test_chunk_ingestion.py`
- `tests/test_document_artifact.py`
- `tests/test_document_chunking.py`
- `tests/test_document_eligibility.py`
- `tests/test_document_metadata.py`
- `tests/test_domain_ownership.py` (added)
- `tests/test_grounded_answer.py`
- `tests/test_guarded_retrieval.py`
- `tests/test_lexical_retrieval.py`
- `tests/test_postgres_codec.py`
- `tests/test_publication.py`
- `tests/test_semantic_retrieval.py`


## Revised D1-D8 checkpoint: explicit business modules

Implemented on 2026-11-29 in the existing `codex/architecture-isolation` worktree,
still at HEAD `46de5687a928a47dbb7ae1ea50d06ddf265148d6`. The entire accepted
current C working tree, including A/B, was retained before editing under ignored
`.cache/architecture-modules/phase-c-files`, with branch/HEAD/index/content hashes.
This baseline is distinct from committed HEAD. The implementation handoff left all work unstaged and
uncommitted; no extra worktree or branch was created.

### Current business ownership

The target is a modular monolith rather than global technical-layer packages.
Canonical implementations now live under `fourgoats_assistant.modules`:

| Module | Responsibility and data ownership | Public interface | Private implementation |
|---|---|---|---|
| `knowledge` | Validated documents, eligibility, publication/withdrawal, chunk derivation, authoritative stored chunk sets and ingestion audit fields; existing publication/chunk tables and schema | `contracts`, `ports`, `api`; separate guarded-reader and storage interfaces | `_domain` document/publication/chunk policies, `_application` publication/ingestion, `_adapters` memory/PostgreSQL/codecs/schema |
| `retrieval` | Trusted scope, limits, guarded selection, BM25/dense scoring, embedding identity/profiles/work and request-local vectors; no authoritative tables | `contracts`, `ports`, `api` | `_domain` analysis/embedding rules, `_application` one guarded implementation and separate rankers/embedding policy, `_adapters` optional runtime and observed embedder |
| `answering` | Evidence context, structured generation/grounding, citations, authority rechecks and generation audit metadata; no new persistence | `contracts`, `ports`, `api` | `_application` answer/context/rendering behavior, `_adapters` Groq |

Public contracts/ports do not import orchestration or concrete adapters. Public
`api` modules expose the existing operation classes/functions as the same objects;
they are explicit operation surfaces, not extra forwarding service classes.
`AnswerRetriever`, `AnswerGenerator`, `LocalEmbedder`, `EmbeddingRuntime`,
`PublicationCatalog`, `ChunkSetStorage` and `GuardedChunkReader` each have one
canonical definition, separate from orchestration.

Allowed business dependencies are answering -> retrieval, answering -> knowledge,
and retrieval -> knowledge, through public interfaces. Knowledge imports neither
ranker nor answering. Raw publication/chunk storage ports are restricted to their
knowledge owner and trusted composition/test tooling. Retrieval and answering use
`knowledge.ports.GuardedChunkReader`; they do not query knowledge tables or access
its adapter internals. Existing DTOs reference public upstream values directly,
without copied contracts, version conversions or parallel validation.

### Mapping the accepted A/B/C work

- A's retrieval values remain canonical retrieval-owned contracts. The existing
  guarded-reader interface is now knowledge-owned; A's old path is an alias.
- B's shared guarded orchestration remains one retrieval application implementation.
  Both rankers call it and retain separate scoring bodies.
- C's metadata/artifact/eligibility/publication rules become knowledge-owned domain
  implementations. Its publication service becomes knowledge application behavior,
  with the catalog protocol separately declared in public ports.
- C's exact identity encoder becomes `shared.identity.deterministic_identity`.
  The global C path and earlier private identity path remain aliases.
- Publication audit-time policy remains in knowledge publication domain code and is
  exported through knowledge contracts. It is not a configurable generic time tool.

Chunking belongs to knowledge because its identities, lineage and constructors bind
its authoritative stored content. This does not move unrelated pure helpers into a
catch-all domain layer. Constructor validation and chunk derivation remain cohesive.

### Atomic storage and lifecycle preservation

Publication and chunk storage were deliberately not divided between business
modules. `PostgresPublicationCatalog` retains its behavior and now inherits the
private knowledge `PostgresTransactions` implementation. `_run` and
`_owned_connection` bodies are unchanged; connection types and encoding helpers
have private knowledge owners. Both catalog adapters retain their collaboration.
No generic repository or new public unit-of-work abstraction was introduced.

Publication compare/exchange keeps insert-only absence handling, full-record
comparison, identity checks and READ COMMITTED behavior. Withdrawal uses the same
publication-row locking. Ingestion computes proposals/encodings before locking,
then checks complete publication binding and writes chunk metadata/rows within the
existing transaction. Guarded reads retain reservation, authority/eligibility,
locked loading and post-transaction decoding order. SQL strings, timeouts,
commit/rollback/close behavior, uncertain-outcome errors, original audit fields
and explicit schema maintenance remain unchanged. No schema or migration changed.

Answering retains one provider call when evidence is usable, none for empty or
invalid requests, existing pre/post-generation authority checks and their shared
budget. No database lock spans model/provider work. Step 06's rejected-generation
metadata retention and all sanitized errors remain intact.

### Observability, configuration and composition

`observability.contracts` is the SDK-free interface over the existing observer,
no-op behavior, configuration value and privacy policy. Configuration validation,
policy and observer implementation have explicit owners; the optional Langfuse
adapter is separate. Read-only structural observation views replace the old
answer-contract type import, so observability has no business-module dependency.
Existing values satisfy those views without new DTOs or validation paths.

`bootstrap` owns project credential/configuration loading and explicit dependency
construction. Two answer factories preserve the original ordering: construct the
reader/retriever before request validation, then construct the generator/service
only after a valid request. HTTP and answer/schema CLI entry points handle
transport and lifecycle. Existing installed command targets and `python -m`
compatibility entry paths remain supported.

The effective HTTP application environment still reaches the tracing factory.
Credential precedence/isolation, explicit CLI `.env` opt-ins, release/sampling,
content capture validation, SDK laziness, offloaded startup/shutdown, cancelled
startup ownership and independent cleanup are preserved. No environment mutation
or additional global settings object was introduced. The shared path constant
retains the former source/installed-layout relative path behavior.

The installed Langfuse skill and current official
[overview](https://langfuse.com/docs/observability/overview) and
[best-practices documentation](https://langfuse.com/docs/observability/best-practices)
were consulted. The SDK remains pinned to 5.2.0 with unchanged SDK interaction,
observation names/types/nesting, metadata-only default and privacy filters.
Source bodies, vectors, rejected drafts and model reasoning remain excluded;
this preservation requirement takes precedence over broader instrumentation
recommendations. No live export or trace-read request was made.

### Automated ownership and compatibility rules

`scripts/check_architecture.py` runs independently and through the normal pure
suite. It resolves absolute/relative imports, aliases/re-exports, type-only imports,
and literal dynamic imports, detects cycles, and enforces:

- The explicit three-module dependency policy and public cross-module interfaces.
- Knowledge-only raw storage ports, including rejection of re-export bypasses.
- Pure domain dependencies, application independence from concrete adapters, and
  business independence from legacy facades/bootstrap/entry points.
- Public contract/port independence from orchestration, adapters and SDK loading.
- Observability/shared independence from business consumers and SDK placement.
- Inert package initializers and thin legacy compatibility files.

No business-source migration exception remains. Existing white-box tests and
synthetic/native audit tooling have a fixed, reviewable exception inventory:
`tests/architecture_import_exceptions.json` names 57 module targets in 28 files.
Checks reject new imports absent from that inventory and stale entries. They do not
automatically grow it. These exceptions are test/audit access, not product-module
permissions or an authentication mechanism.

`tests/architecture_compatibility.json` records 248 retained objects across 34
legacy modules, based on the saved C declarations. Tests assert same-object
exports, rather than wrappers/subclasses or equal replacement objects. Additional
fresh subprocess checks cover all eleven public contract/port/API surfaces and
shared identity without optional SDK loading; API imports also reject adapter
construction/imports. Negative tests cover forbidden/type-only imports, relative
and dynamic imports, re-export bypasses, transitive implementations, cycles,
unknown modules and duplicate implementation in compatibility files. Composition
regressions exercise actual CLI entry and factory paths with doubles, proving
provider construction/call order and zero provider work for invalid input.

The old import paths remain compatibility shims. New implementation callers use
canonical business interfaces. Python module-qualified class names have changed;
inspected persistence uses explicit bytes/JSON/enum values/timestamps. Native
spawn/process verification passes; no undocumented external pickle guarantee is
inferred.

### Checkpoint and fresh verification provenance

The revised plan was implemented in ordered checkpoints; focused checks and strict
typing were run as each responsibility moved:

| Checkpoint | Focused result |
|---|---|
| Pre-edit accepted C pure baseline | 569 passed |
| D1 knowledge values/ports | 315 passed |
| D2 knowledge orchestration/adapters | 198 passed |
| D3 transaction/codec extraction | 101 focused checks passed; native evidence below |
| D4 retrieval module | 157 passed |
| D5 optional runtime separation | 62 passed using doubles |
| D6 answering module | 54 passed |
| D7 observation/factory behavior | 61 passed |
| D8 entry points/lifecycle | 55 passed |
| Combined A/B/C and new architecture focused checks | 95 passed before the final unknown-module regression |

The first native check caught two real compatibility failures: the old schema
module imported `main` without executing it under `python -m`. Its explicit
entry-point guard was restored and an offline parser regression was added. The
next native test selection passed all 124 tests, but the task driver's evaluation
output directory was missing. That task-only destination was corrected; no mock or
skipped result was substituted. The final complete native run below passed all
stages, including the schema module paths.

| Final candidate check | Fresh result |
|---|---|
| Full pure suite including HTTP, accepted A/B/C checks and new module regressions | 632 passed in 14.98s; existing Starlette/httpx warning |
| Groq SDK/mock and Langfuse/OTel in-memory suites | 34 passed in 2.28s |
| Native PostgreSQL/shared catalog contracts | 124 passed in 103.58s |
| Persisted BM25 evaluation, restart/durability and owned cleanup | Passed |
| All 18 frozen reference BM25 cases | Complete result values/report exactly match saved C |
| Captured chunk/config/ingestion/profile/input identities | Exact saved-C equality |
| Architecture import/public-interface/cycle checks | Passed |
| Ruff / formatting / strict mypy | Passed; 190 formatted files, 159 type-checked files |
| Offline lockfile / installed dependency consistency | Passed; 92 locked, 50 installed, no dependency changes |
| Final wheel, public import blockers, 248 compatibility objects, command/entry-point/example smoke checks | Passed in existing environments; no installation |

Static comparison verifies 167 moved definitions after accounting for imports,
structural observer annotations, the relocated factory's adapter name and explicit
project path. PostgreSQL transaction ownership/cleanup method bodies and all SQL
string values match C exactly. CLI `main` composition changes are reviewed
separately and exercised by entry-point/order/native regressions. Existing behavior
assertions and frozen labels are retained; architecture assertions and monkeypatch
targets follow their new owners. Manifest, lockfile, corpus, labels and migration
fixtures retain exact baseline bytes.

The 18 evaluation cases still use production `LexicalRetrieval`/BM25 with
`ReferenceReader` in reference mode and task-owned `PostgresChunkSetCatalog` in
persisted mode. They do not establish fresh real-E5 parity. Semantic tests use
explicit deterministic runtime doubles. PostgreSQL evidence is fresh native
verification, not mock storage.

Actual commands are invoked by the retained task driver with tracing-disabled
synthetic configuration, offline model flags, cache-disabled pytest and unique
worktree-owned temporary paths:

```powershell
.venv/Scripts/python.exe -B scripts/check_architecture.py
.venv/Scripts/python.exe -B scripts/run_tests.py
.venv/Scripts/python.exe -B -m pytest -q --generation-tests --observability-tests tests/generation tests/observability --tb=short
.venv/Scripts/python.exe -B -m ruff check .
.venv/Scripts/python.exe -B -m ruff format --check .
.venv/Scripts/python.exe -B -m mypy --strict src tests scripts examples/chunk_document.py
uv lock --check --offline --python .venv/Scripts/python.exe
uv pip check --python .venv/Scripts/python.exe
.venv/Scripts/python.exe -B -m scripts.retrieval_evaluation --output .cache/architecture-modules/final/reference.md
.venv/Scripts/python.exe -B scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin' --evaluate-retrieval
uv build --offline --wheel --out-dir .cache/architecture-modules/dist --python .venv/Scripts/python.exe
```

The native driver redirects only the evaluation report destination into task
artifacts. It delegates the existing harness's complete shared/integration,
publication/ingestion/retrieval/concurrency/migration/failure checks, durability,
restart and independent cleanup. No historical evaluation report is overwritten.
Final offline wheel checks pass directly outside source in the existing minimal
environment, with Groq, Langfuse/OTel, Torch and Sentence Transformers absent. All
eleven public surfaces pass fresh subprocess import blockers. All 248 retained
objects share their canonical definitions from the wheel. Entry-point metadata and
the unchanged server startup target pass with a Uvicorn double. Existing installed
answer/schema command help, legacy/new module help, evaluation/audit help and the
synthetic chunking example pass. No package installation is performed. The final
wheel contains exact candidate source bytes and the final README.

Two independent read-only review axes examined canonical implementations, callers,
compatibility and tests against saved C. Standards: no actionable finding. Spec:
no concrete finding. Their static reviews do not substitute for the fresh runtime
checks above. Documentation receives a separate final review.

### Isolation and remaining limits

The original checkout's tracked bytes, branch, HEAD and index are compared with
its pre-edit snapshot. Its unrelated untracked `.vscode/settings.json` is neither
opened nor changed. At the implementation handoff, the architecture index was unchanged and empty of
staged changes, and all A/B/C and D1-D8 work was uncommitted. Task snapshots, logs,
definition comparisons, wheel and scripts remain ignored artifacts under
`.cache/architecture-modules`; no unrelated temporary resources were removed.

The revised business-module/port/composition migration is implemented. This does
not establish product readiness or live model/provider quality. Real-model E5
verification remains carried; live Groq quality, live Langfuse delivery and Docker
remain unverified. No live provider/export requests, model loads/downloads,
dependency upgrades, schema migrations or original-checkout writes occurred.
Compatibility removal and future product capabilities require separate scope.

Before acceptance, the combined A/B/C/D working tree had 61 modified tracked and
95 untracked project files, with nothing staged. The exact D1-D8 inventory against accepted C and final
content manifest are retained as ignored `changed-paths.json` and `candidate.json`
under `.cache/architecture-modules`. The original checkout remains on `main` at
the same HEAD with only its previously reported untracked editor settings file.

The final scope audit restored the accepted raw bytes of nine unrelated Python
files whose only changes were formatting/line endings. Pure, SDK/in-memory,
quality, dependency and identity/evaluation checks were rerun afterward. The native
result applies to unchanged production/test ASTs and SQL; those restorations did
not alter any transaction or executable body. The wheel is rebuilt and smoke
checked against the restored final source bytes. Relative to accepted C, this
checkpoint changes 151 project paths: 77 added and 74 updated.


## Final acceptance and local checkpoint

Acceptance review on 2026-11-29 found no demonstrated application defect requiring
correction. The complete candidate was compared with original baseline
`46de5687a928a47dbb7ae1ea50d06ddf265148d6`, the accepted phase snapshots, retained
verification manifests and the final wheel. This review clarified the historical
working-tree wording and explicitly names the formatting-only restorations below.

The local checkpoint uses subject
`refactor(architecture): enforce modular monolith boundaries` on
`codex/architecture-isolation`, without amending or merging earlier commits.
Its complete scope is the 156 previously pending project paths: 61 modified and
95 added against the original baseline. This includes all accepted A/B/C work,
business modules and ports/adapters, compatibility shims, bootstrap/entry points,
architecture rules, tests, example/import updates and documentation. Credentials,
actual `.env` files, caches, weights, database data, temporary task drivers and
editor settings are excluded. Earlier counts describe pre-checkpoint handoffs.

### Verification used for acceptance

Fresh focused acceptance checks passed **91 tests** across architecture rules,
HTTP/lifecycle, tracing and CLI behavior; strict mypy passed over **159 files**.
The existing Starlette/httpx deprecation warning remains. The retained 632 pure,
34 SDK/mock/in-memory and 124 native PostgreSQL results were inspected rather than
presented as new acceptance runs. Production source, tests, configuration,
non-Python resources and wheel contents match the verified candidate; the only
acceptance edit is this documentation clarification. Final staged content is
reviewed with `git diff --cached --check` and matched to the reviewed working tree
using Git's path-aware clean-filter hashes, including normal newline handling.

All 18 BM25 case values and identity captures match accepted C. Native persisted
evaluation, restart, durability and cleanup passed. The 248-object/34-module
compatibility checks and 28-file/57-target white-box exception inventory were
reviewed. The exception list is limited to tests and synthetic/native audit tools;
it is not permission for business modules to reach implementation internals.

### Nine formatting-only restorations

These files were restored to their exact accepted C bytes before the final pure,
SDK, quality, identity/evaluation and rebuilt-wheel checks:

- `scripts/__init__.py`
- `scripts/run_tests.py`
- `src/fourgoats_assistant/__init__.py`
- `src/fourgoats_assistant/application/__init__.py`
- `src/fourgoats_assistant/application/retrieval/__init__.py`
- `tests/__init__.py`
- `tests/postgres/__init__.py`
- `tests/test_postgres_harness.py`
- `tests/test_trace_audit.py`

The native result remains applicable: the package initializers contain unchanged
docstrings or the unchanged lazy server launcher; `scripts/run_tests.py` is not
the native harness's pytest launcher; the restored harness/audit unit-test files
are outside its selected native suite. No native transaction, adapter, codec,
publication/ingestion/retrieval body, test assertion, SQL, schema/migration fixture,
configuration or runtime path changed. This is supported by direct implementation
and resource comparisons, not an AST comparison standing in for non-Python review.

Knowledge still owns the coupled publication/chunk storage transactions. Private
collaboration inside that owner and explicit upstream DTO references are retained
coupling; neither is a cross-module storage shortcut. Compatibility facades remain
supported and do not establish a promise that rebinding a legacy module's globals
changes canonical implementation globals. Native spawn/process evidence does not
create an undocumented external pickle guarantee.

Real-E5 evidence remains carried. Live Groq quality, live Langfuse delivery, Docker
and production capacity remain unverified. No live requests, model loading,
downloads, dependency upgrades, new product behavior or architectural expansion
were part of acceptance. The original checkout remains on `main` at the original
baseline, with tracked contents and index unchanged; unrelated untracked
`.vscode/settings.json` remains untouched and was not opened.
