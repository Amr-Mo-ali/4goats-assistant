# Step 03C verification — 2026-11-24

## Starting point and scope

Verified repository: `E:\4goats-assistant`, branch `main`, HEAD
`d5b908994d118dddf2f9301e129ba547549861d8`, initially clean. The previous
checkpoint had 188 passing tests. All existing production metadata, artifact,
eligibility, publication-service, in-memory-adapter, and HTTP code remains
unchanged. Existing Arabic fixtures remain unchanged.

Added Psycopg 3.3.x as a direct binary-extra dependency; the lock resolves Psycopg
and psycopg-binary **3.3.9**, plus Windows tzdata **2026.6**. Existing dependency
versions were retained. Documentation was checked against Psycopg 3.3.9 sources
and PostgreSQL 17 documentation, with Context7 used for initial API guidance.

## Carried Step 03C verification, before the cleanup correction

This section records the earlier implementation run. Fresh results for the
cleanup correction are recorded separately below; Docker execution remains
unverified.

| Check | Command | Result |
|---|---|---|
| Complete pure suite, including existing HTTP tests | `.venv/Scripts/python.exe scripts/run_tests.py` | **206 passed, 1 warning in 0.81s** |
| Shared publication suite against memory | Included in the pure run, `tests/test_publication.py` | All 47 cases pass; reference-only cases remain explicitly in-memory |
| Real PostgreSQL shared/integration/restart command | `.venv/Scripts/python.exe scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin'` | **64 passed in 23.45s**, then complete-record restart comparisons passed; exit 0 |
| Ruff lint | `uv run --locked --no-sync ruff check .` | Passed |
| Ruff formatting | `uv run --locked --no-sync ruff format --check .` | Passed |
| Strict source mypy | `uv run --locked --no-sync mypy` | Passed, 10 source files |
| Extended strict mypy | `uv run --locked --no-sync mypy src tests scripts` | Passed, 27 files |
| Lockfile consistency | `uv lock --check --offline` | Passed, 31 packages |
| Locked environment | `uv sync --locked --dev --offline` | Passed |
| Dependency compatibility | `uv pip check` | All 31 installed packages compatible |
| Installed schema command | `uv run --locked --no-sync fourgoats-catalog-schema --help` | Passed; repeated real schema initialization also passed in PostgreSQL tests |
| Docker-default verification | `.venv/Scripts/python.exe scripts/verify_postgres.py` | Exit 1 at runtime availability; Docker Desktop Linux engine endpoint is absent |

The pure command deliberately does not collect `tests/postgres`; this is separate
from the explicitly required database command. No tests are marked skipped, and
the real command never substitutes a fake for an unavailable server. The harness
invokes `pytest --postgres tests/test_publication.py tests/postgres`; its ownership
marker guard refuses an existing/unowned database. The native run was outside the
sandbox because native server startup requires permissions unavailable inside it.

## Evidence, not inferred guarantees

- **Database coordination:** independent adapters/connections pass identical and
  conflicting publication races and competing withdrawals. Barriers force stale
  initial reads; events delay an initial insertion until another adapter has
  published and withdrawn the same revision. It does not resurrect the row.
- **Actual processes:** four Windows spawn processes have distinct child PIDs and
  independent adapters. All contend for one revision and observe the same committed
  publication identity. Every child exits successfully; the parent reads the same
  binding from PostgreSQL.
- **Persistence:** adapters are recreated and compare complete decoded records.
  The harness then restarts the same task-owned PostgreSQL **17.11** cluster,
  retaining its data, recreates the service/adapter, and compares complete published
  and withdrawn records again, including IDs, metadata, bytes, digests, and audit
  fields. Both snapshots match.
- **Normal durability configuration:** `fsync`, `synchronous_commit`, and
  `full_page_writes` were checked as `on` before and after restart. This is an
  orderly restart test, not evidence for power loss, backup, or failover guarantees.
- **Failure boundaries:** a real SQL constraint failure rolls back without an
  inserted record. Connection subclasses inject commit rejection and a committed
  transaction with lost acknowledgement. Neither returns success. Service retries
  after lost publication/withdrawal acknowledgement preserve original audit fields.
  Connections are verified closed, including failed commit paths.
- **Sanitization:** invalid metadata, invalid stored audit state, and a mismatching
  stored digest fail with fixed typed errors and no retained driver/validation
  context. Unit fault injection proves rollback failure still closes the connection
  without driver logging. Driver diagnostics are not included in public errors.
- **Value compatibility:** real round trips include Arabic, NUL characters,
  10,000-character identifiers, allowed surrogate code points in audit identifiers,
  ordered applicability, and content larger than the default authoring limit.

## Corrections made during verification

1. Native daemon descendants held inherited stdout pipe handles on Windows. The
   first startup attempt did not finish its pipe wait despite server readiness.
   Only that task-owned cluster was stopped, and subprocess capture was changed to
   a file-backed sink. Subsequent bounded runs completed and cleaned up normally.
2. One shared test asserted Python `is` identity across withdrawal. The persistent
   adapter reconstructs equivalent objects. The shared test now checks full value
   equality; the original reference-identity assertion was retained in a separate
   in-memory test. No original coverage was dropped.
3. Psycopg 3.3.9's connection context manager can bypass close after commit failure
   and can log a raw rollback diagnostic. The adapter uses explicit owned cleanup
   instead. Rollback and close are independently attempted, and errors are sanitized
   after leaving handlers. Fault tests cover these paths.

## Remaining blockers and operational limits

The **Docker path is not end-to-end verified**: both sandboxed and unsandboxed
Docker checks found no running Docker engine. The image is pinned to
`postgres:17.11-bookworm`; image pull/container startup/restart were not exercised.
Cleanup ownership refusal is unit-tested for both container and volume, including
exact-name matching. Native PostgreSQL exercised the actual SQL and persistence
contracts; it is not a claim that Linux/container operation has been tested.

The existing Starlette/httpx deprecation warning remains visible. No assertions
were weakened to obtain green results, warnings hidden, or dependencies upgraded
unrelated to Psycopg installation. No machine execution policy was changed.

Operational limits include per-call connections rather than a bounded pool,
five-second per-statement/lock/idle transaction safeguards rather than a global
request deadline, PostgreSQL field/resource limits, and an explicitly detected
SHA-256 identity-locator collision. A collision fails closed with a typed error;
no record is substituted. Authentication, secret provisioning, production DB
roles, backup, failover, pooling, retrieval, and deployment remain outside scope.

All Step 03C changes remain uncommitted and unstaged for review. No existing
development/production database was targeted or removed. The task-owned native
clusters were stopped and their temporary directories removed by the harness.

## Cleanup-finalizer correction — fresh verification

The starting Git state was still `main` at
`d5b908994d118dddf2f9301e129ba547549861d8`, with the existing Step 03C changes
uncommitted and unstaged. This correction changes only
`scripts/verify_postgres.py`, `tests/test_postgres_harness.py`, and this report.
No catalog semantics, adapter code, schema SQL, dependencies, or fixtures changed.

### Confirmed findings and regression evidence

The Docker finalizer invoked container cleanup followed by volume cleanup with
no independent error handling. A container cleanup exception therefore prevented
the volume attempt and could replace an earlier verification failure. The native
path also used automatic TemporaryDirectory removal, so a failed stop could still
delete cluster data while shutdown was unconfirmed.

Six new regression cases failed before the correction:

- Four Docker cases recorded only `["container"]`, instead of attempting both
  resources, across verification success/failure and secondary volume failure.
- A cleanup exception replaced the original unhandled verification exception.
- A failed native stop was followed by deletion of the data directory.

The targeted red run reported **6 failed, 4 deselected in 0.41s**. These were
selected regression cases, not a claimed complete-suite result. A further test
now covers failed native shutdown without a PID file: absence is not proof that
the server cannot still be running.

### Correction and error policy

Each independent resource cleanup is attempted through a small orchestration
boundary. Ordinary cleanup exceptions produce only a fixed resource-specific
diagnostic and a failure flag; raw exception arguments, command output, and
environment values are never printed. The existing exact-name and ownership
checks in `cleanup_docker` are unchanged. A refusal does not trigger a bypass or
an unsafe retry, but it does not prevent the other resource's guarded attempt.

The original nonzero verification exit code remains unchanged, including the
tested code 7. An otherwise successful verification returns 1 if cleanup fails.
An unhandled verification exception propagates as the same object after cleanup;
secondary cleanup errors do not replace it. There are no return statements in
finally blocks.

The harness owns its new directory explicitly instead of using unconditional
automatic deletion. A native initialization/start attempt requires confirmed
`pg_ctl ... -w stop` success before directory removal. Failed shutdown retains
the directory and reports failure, whether or not a PID file exists. Before
recursive deletion, the resolved exact target is checked to be an unchanged
immediate child of this run's workspace cache, with the task-owned prefix.

### Fresh commands and results

| Check | Command | Fresh result |
|---|---|---|
| Harness and relevant pure regressions | `.venv/Scripts/python.exe scripts/run_tests.py tests/test_postgres_harness.py tests/test_postgres_codec.py tests/test_publication.py` | **71 passed in 0.35s**, including all 11 harness cases |
| Complete pure suite | `.venv/Scripts/python.exe scripts/run_tests.py` | **213 passed, 1 warning in 0.97s**; includes existing HTTP tests, no skips or deselections |
| Ruff lint | `.venv/Scripts/python.exe -m ruff check .` | Passed |
| Ruff formatting | `.venv/Scripts/python.exe -m ruff format --check .` | Passed |
| Extended strict mypy | `.venv/Scripts/python.exe -m mypy src tests scripts` | Passed, 27 files |
| Real native PostgreSQL harness | `.venv/Scripts/python.exe scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin'` | **64 passed in 24.36s**; complete-record restart checks passed, native cleanup completed, exit 0 |

The native run was freshly executed outside the sandbox because its server
startup requires that permission. Its durability settings remained on. The
carried 64-check database run above is historical evidence; the run in this table
verifies the changed native execution path.

Docker engine/container execution is still **unverified**. Docker failure and
ownership behavior here use unit mocks, not a substitute for a real container
run. The existing Starlette/httpx deprecation warning remains visible. If native
shutdown cannot be confirmed, retained task-owned data requires later safe
recovery; the harness deliberately does not delete it or claim cleanup success.

All prior Step 03C work is preserved. Changes remain uncommitted and unstaged;
no push, deployment, or next-milestone work was performed.
