# Step 03B verification — 2026-11-24

## Starting state and scope

The actual repository is `E:\4goats-assistant`, branch `main`, at
`abc11a43d49ab75055d6e31713f26a3c8b99cbec`. The six existing Step 03B files
were uncommitted and the index was empty. No unrelated changes were found.
The earlier Step 03B run reported 184 passing tests, including HTTP; this report
records fresh verification after the audit-time correction.

The original Step 03B implementation is preserved: immutable publication records,
explicit configured actor permissions, complete metadata/content revision binding,
idempotent publication and withdrawal, retained withdrawn bindings, and atomic
compare/exchange in a single shared in-memory catalog.

## Confirmed finding and correction

`_audit_time` checked timezone awareness, then called `value.astimezone(UTC)`.
A locally representable datetime can normalize outside Python's representable
UTC range. Both confirmed inputs raised `OverflowError`:

- `datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=1)))`: UTC underflow.
- `datetime(9999, 12, 31, 23, 59, 59, tzinfo=timezone(timedelta(hours=-1)))`: UTC overflow.

Only `OverflowError` from the UTC conversion is translated to
`InvalidPublicationTime`. Other exceptions are not broadly intercepted. The
domain error is raised after leaving the exception handler: suppressing display
with `from None` alone would retain the original exception in `__context__`.

The correction uses the existing shared audit-time validation path. It applies to
publish, withdraw, and publication-record construction without duplicating checks.
Authorization order, revision rules, audit chronology, and storage behavior are
unchanged. Error messages are static and contain no rejected values or artifacts.

## Regression evidence

Four focused cases cross the two boundary timestamps with publish and withdraw.
Publication starts from an absent revision; withdrawal starts from a published
record. Each case asserts the typed error, unchanged catalog state, static error
arguments, no retained exception context or cause, no instance payload, and no
structured validation errors.

- Before the correction: **4 failed, 42 deselected in 0.21s**. Every selected case
  failed because `OverflowError: date value out of range` escaped UTC conversion.
- After the correction: **4 passed, 42 deselected in 0.04s**.
- The deselections belong only to the focused `-k unrepresentable_audit_time`
  reproduction. The complete publication and project runs below exclude nothing.

## Fresh verification results

| Check | Command or evidence | Actual result |
|---|---|---|
| Focused regression | `.venv/Scripts/python.exe scripts/run_tests.py tests/test_publication.py -k unrepresentable_audit_time --tb=short` | 4 passed after the demonstrated red run |
| Publication tests | `.venv/Scripts/python.exe scripts/run_tests.py tests/test_publication.py` | **46 passed in 0.12s** |
| Complete suite | `.venv/Scripts/python.exe scripts/run_tests.py` | **188 passed, 1 warning in 0.64s**, including existing HTTP tests; no skips or deselections |
| Ruff lint | `uv run --locked --no-sync ruff check .` | Passed |
| Ruff formatting | `uv run --locked --no-sync ruff format --check .` | Passed |
| Strict mypy, source | `uv run --locked --no-sync mypy` | Passed, 8 source files |
| Strict mypy, extended | `uv run --locked --no-sync mypy src tests scripts/run_tests.py` | Passed, 15 files |
| Lockfile consistency | `uv lock --check --offline` | Passed, 28 packages |
| Locked environment sync | `uv sync --locked --dev --offline` | Passed; no dependency upgrades |
| Installed dependencies | `uv pip check` | All 28 packages compatible |

The existing tests retain coverage for authorization before catalog access,
owner/department not granting authority, public/approved admission, full revision
conflicts, immutable snapshots, retries after withdrawal, release coexistence,
and content-free rejection errors. Step 03A's UTF-8 exception-context regression
also remains in the full suite.

The concurrency tests use eight threads and a Barrier that forces competing
initial reads to observe absence before insertion, without sleeps. They verify
one binding for identical publications and one winner plus typed conflicts for
different publications. Stale expected records cannot overwrite a withdrawn row.

Commands were run individually without changing PowerShell execution policy.
The existing `StarletteDeprecationWarning` about using `httpx` with TestClient
remains visible. No warning was hidden and no assertions were weakened.
HTTP evidence comes from the existing HTTP tests, not a newly launched server.

## Remaining limits and commit scope

Actor identity is supplied by trusted application code; it is not authenticated.
The reference lock coordinates threads sharing one catalog instance only.
It provides neither persistence after restart nor multi-process coordination.
Future retrieval must enforce current publication state and request eligibility.

Complete validated metadata values are compared using `model_dump()`, without
excluding defaults, unset fields, or None; exact content bytes are compared
separately. Applicability tuple order remains significant. No metadata digest,
global latest-revision selection, database, retrieval, ingestion job, authentication
adapter, or Step 03C implementation was added.

Only these Step 03B paths are intended for the local commit:

- `src/fourgoats_assistant/publication.py`
- `src/fourgoats_assistant/publication_catalog.py`
- `tests/test_publication.py`
- `docs/publication-catalog.ar.md`
- `docs/verification-step03b.md`
- `README.md`

Existing Arabic content outside this verification report is preserved. This
report is written before the requested local commit; staging review and
`git diff --cached --check` are required immediately before committing.
