# Step 04B verification — 2026-11-24

## Starting state and scope

Actual starting state: branch `main`, HEAD
`94600addef4d6080b936311cda6da1fcaed18c9c`, clean working tree and index.
No filesystem AGENTS.md was found in the repository or its parent. The supplied
AGENTS instructions and backend-change skill were applied. Context7 was used to
check PostgreSQL 17 READ COMMITTED and row-lock semantics against primary docs.

The implementation adds an authoritative synchronous ingestion service, frozen
chunk-set/receipt contracts, append-only PostgreSQL chunk storage, guarded reads,
and explicit schema-v2 initialization/v1 upgrade. It reuses the existing chunker,
publication policy, eligibility policy, canonical encodings, and owned-connection
commit/error boundary. Existing Arabic fixtures and product content are preserved.
No dependencies, chunk IDs, HTTP routes, queues, embeddings, workers, vector store,
generation, authentication, or deployment were added or changed.

## Carried implementation verification before checkpoint review

These results were executed during the original Step 04B implementation and were
owner-reported inputs to the checkpoint review. Fresh checks after the review
correction appear separately below. No database tests were replaced with mocks.

| Check | Command | Result |
|---|---|---|
| Initial focused ingestion/cleanup/codec run | `.venv/Scripts/python.exe scripts/run_tests.py tests/test_chunk_ingestion.py tests/test_postgres_harness.py tests/test_postgres_codec.py` | **47 passed in 0.31s** |
| Complete pure suite, including HTTP | `.venv/Scripts/python.exe scripts/run_tests.py` | **333 passed, 1 warning in 1.06s**, no skips or deselections |
| Native PostgreSQL integration/concurrency/migration | `.venv/Scripts/python.exe scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin'` | **96 passed in 46.83s**, then restart verification passed; exit 0 |
| Ruff | `.venv/Scripts/python.exe -m ruff check .` | Passed |
| Formatting | `.venv/Scripts/python.exe -m ruff format --check .` | Passed |
| Strict mypy, including tests/harness/example | `.venv/Scripts/python.exe -m mypy src tests scripts examples/chunk_document.py` | Passed, 36 files |
| Lockfile consistency | `uv lock --check --offline` | Passed, 31 packages |
| Locked development environment | `uv sync --locked --dev --offline` | Passed, 31 packages |
| Dependency compatibility | `uv pip check` | All 31 installed packages compatible |
| Whitespace | `git diff --check` plus checks over new files | Passed |

The uv commands used workspace-local `UV_CACHE_DIR=.cache/uv`. The native run was
authorized outside the sandbox, using a newly owned PostgreSQL 17.11 cluster under
the workspace cache. All migrations ran only against its UUID-owned test schemas.
Native cleanup completed; no `pg03c-*` directory remained. No existing development
or production database was targeted. No execution policy was changed.

The existing Starlette/httpx deprecation warning remains visible. It was not hidden,
and no tests were skipped or assertions weakened to obtain passing results. The
existing schema CLI/version assertions were updated from v1 to v2; the incompatible
version probe now uses v3. All original publication behavior tests remain present.

## Evidence for the guarantees

- **Authority:** integration tests ingest only after obtaining a stored publication.
  Unknown, withdrawn, internal, and draft sources are rejected. Future-effective
  approved sources are ingested while early reads fail eligibility.
- **Complete binding:** changing metadata, source bytes, publication identity, or
  publication actor between snapshot and finalization rejects the stale proposal
  without inserting a set. Digest equality alone is not the fence.
- **Exact retry:** independent adapter/service recreation returns equal receipts.
  PostgreSQL tuple `xmin` values for manifests and chunks remain unchanged on exact
  retry; original ingestion time is retained. Different configs coexist explicitly.
  A conflicting binding for the same ingestion ID fails without overwriting rows.
- **Atomicity:** a test-only SQL constraint rejects a chunk after ordinal zero.
  The transaction rolls back both the manifest and all chunk rows. Injected real
  Psycopg commit rejection returns no success and stores no set. A commit whose
  acknowledgement is lost stores a complete set, reports failure, and a later
  ordinary retry returns the original audit time. Owned connections close.
- **Concurrent identical ingestion:** four independent adapters/connections read
  stale snapshots through a barrier and converge on one complete set and receipt.
- **Delayed stale work:** an event pauses a fully computed proposal. Another
  connection commits withdrawal before it resumes. Finalization is rejected both
  for a new set and for an already stored set. Counts and withdrawal state remain
  unchanged; guarded reads deny access.
- **Racing finalization/withdrawal:** both lock orderings are tested with independent
  connections. Tests observe `pg_blocking_pids` through bounded polling to prove the
  competing transaction actually waits on the held row lock. No sleeps establish
  ordering. Withdrawal-first leaves no set; ingestion-first retains a complete set
  that becomes unavailable after withdrawal. Neither case restores publication.
- **Concurrent guarded read:** a reader captures a set while holding the publication
  lock. Withdrawal is observed waiting, then commits after the read transaction.
  The earlier read may return; the next read is denied. This demonstrates the
  documented snapshot guarantee rather than a lasting availability claim.
- **Eligibility:** exact effective-from inclusion and effective-until exclusion,
  unknown/mismatched platform, missing/mismatched release, and current visibility
  and approval are checked through the existing policy and typed rejection reasons.
- **Rehydration:** unit and real SQL corruption tests reject missing/extra rows,
  text, offsets, chunk IDs, ordering, manifest counts/config, malformed JSON, and
  unsupported algorithm/version. Raw source and structured validation exceptions
  are not retained in public exception context. Real Arabic/Unicode/CRLF/NUL and
  long identifiers/surrogate audit IDs round-trip without narrowing publication data.
- **Migration:** a frozen Step 03C schema-v1 SQL fixture is populated with complete
  published and withdrawn records, including unusual accepted values. Ordinary
  operations and initialization refuse v1 without changing its version. Explicit
  upgrade, repeat upgrade, concurrent upgrade, and repeated CLI upgrade preserve
  records. Unsupported versions are refused. A DDL collision rolls back both the
  new table and version; removing the test collision allows a successful upgrade.
- **Restart:** the extended harness compares complete publication records, a guarded
  published receipt, and physically retained withdrawn manifest/chunk rows before
  and after restarting the same owned cluster. Original ingestion audit time and
  exact source slices remain intact. Withdrawn chunks are denied on both sides.
  `fsync`, `synchronous_commit`, and `full_page_writes` remain on.
- **Cleanup:** existing ownership checks, independent container/volume cleanup,
  preservation of original failures, and safe native shutdown are unchanged. The
  existing lifecycle regression tests pass in the pure suite.

## Carried evidence and limits

Prior evidence was 310 pure tests and 64 native database checks plus restart.
Those are historical checkpoints, not the fresh Step 04B results above. The 96-check
native run includes the existing shared publication/storage/concurrency checks and
the new migration/ingestion cases. It does not prove Docker execution.

**Docker remains unverified.** The previously unavailable Docker engine was not
substituted with mocks or represented as a successful container run in this step.
The native PostgreSQL result exercises real SQL/transactions/restart on Windows,
not Linux image pull/startup/restart. Restart is orderly; it is not power-loss,
backup, replication, failover, or cross-host verification.

The implementation remains synchronous, with per-operation connections, materialized
chunk sets, per-statement safeguards, and serialized publication-row guarded reads.
There is no overall capacity/deadline guarantee or pool. Rehydration recomputes the
supported deterministic algorithm outside locks; unsupported historical versions
fail explicitly and need a future decoder/migration decision. Physical deletion,
production roles/authentication, cache revocation/use-time checks, tokenizer limits,
ranking evaluation, and generation-time authority remain future responsibilities.

At the implementation handoff, all changes were uncommitted and unstaged for review.
No commit, push, deployment, or next-milestone work had been performed.

## Checkpoint review and correction

The checkpoint review started on `main` at
`94600addef4d6080b936311cda6da1fcaed18c9c` with the expected 15 Step 04B files
unstaged and uncommitted. No unrelated changes or filesystem AGENTS.md instructions
were found. The code-review and backend-change skills were applied, including
independent standards and specification reviews. Actual callers, SQL, contracts,
tests, migration fixtures, harness changes, and documentation were inspected.

### Standards review

One demonstrated stored-input contract violation: `postgres_chunks.py:104` decodes
the manifest with `json.loads`, but its rejection handler at line 122 did not catch
`RecursionError`. A manifest containing 10,000 nested arrays therefore escaped as
a raw decoder exception instead of `InvalidStoredChunkSet`. No other demonstrated
standards defects were found; speculative design/style changes were not made.

### Specification review

The same defect violates the requirement to detect inconsistent stored data with
sanitized typed errors. The independent specification review reproduced it and
confirmed the correction. It found no additional demonstrated defects in fencing,
atomicity, guarded reads, stored-data validation, or migration behavior.

The unit regression was added before changing production code. The red command
`.venv/Scripts/python.exe scripts/run_tests.py tests/test_chunk_ingestion.py -k deep_json`
reported **1 failed, 23 deselected in 0.30s**, failing with the raw `RecursionError`.
The deselections belong only to this intentionally targeted red run.

The correction adds only `RecursionError` to the existing narrow rejection handler.
The static `InvalidStoredChunkSet` is still raised after leaving that handler,
without retained cause/context or structured payloads. Unit and real database
corruption regressions assert this policy with a synthetic private-data marker.
No SQL, transaction, migration, publication, chunking, or harness semantics changed
during the correction. A final read-only review of the correction resolved the
sole independent specification finding.

### Fresh checkpoint verification

| Check | Command | Fresh result |
|---|---|---|
| Focused ingestion/cleanup/codec tests | `.venv/Scripts/python.exe scripts/run_tests.py tests/test_chunk_ingestion.py tests/test_postgres_harness.py tests/test_postgres_codec.py` | **48 passed in 0.34s** |
| Complete pure suite, including HTTP | `.venv/Scripts/python.exe scripts/run_tests.py` | **334 passed, 1 warning in 1.34s**, no skips or deselections |
| Native PostgreSQL integration/concurrency/migration | `.venv/Scripts/python.exe scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin'` | **97 passed in 48.14s**, restart checks passed, cleanup completed, exit 0 |
| Ruff | `.venv/Scripts/python.exe -m ruff check .` | Passed |
| Formatting | `.venv/Scripts/python.exe -m ruff format --check .` | Passed |
| Strict mypy | `.venv/Scripts/python.exe -m mypy src tests scripts examples/chunk_document.py` | Passed, 36 files |
| Lockfile | `uv lock --check --offline` | Passed, 31 packages |
| Locked environment | `uv sync --locked --dev --offline` | Passed |
| Dependency compatibility | `uv pip check` | All 31 packages compatible |
| Whitespace | `git diff --check`, followed by `git diff --cached --check` for the checkpoint | Passed |

The uv commands again used the workspace cache. The fresh native run used a new
task-owned PostgreSQL 17.11 cluster and retained all harness ownership and cleanup
guards. Its restart probe retained publication records, chunk sets, source slices,
and original audit fields, and denied withdrawn content. Normal durability
settings remained on. No task-owned native data directory remained after cleanup.

The original 333/96 results above are carried implementation evidence; the 334/97
results in this section were freshly executed after correction. Docker execution
remains unverified. The existing Starlette/httpx warning remains visible. Snapshot
read limits, physical chunk retention, and future cache/generation authority
responsibilities are unchanged. This checkpoint includes only Step 04B and does
not begin retrieval or deployment.
