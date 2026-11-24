# Step 04A verification — 2026-11-24

## Starting state and scope

Actual starting state: branch `main`, HEAD
`6450e90d08ed11e2c3c303333879d2b48aa4dfdc`, clean working tree and index.
No filesystem AGENTS.md was found in the repository or its parent; the supplied
AGENTS instructions were applied. The artifact, metadata, eligibility,
publication, in-memory storage, and PostgreSQL contracts were read before adding
the pure transformation. No existing production behavior was changed.

Added a standard-library-only chunker with frozen configuration and source-slice
contracts, focused tests, a runnable synthetic example, and an English contract
guide. README points to the current milestone. Intentional Arabic content and
all existing fixtures are preserved. There are no dependency, SQL, database,
HTTP, embedding, retrieval, ingestion, or deployment changes.

## Chosen behavior and coverage

`character-window` version `1` uses code points, not bytes, graphemes, or model
tokens. Development defaults are 1,000 maximum characters and 200 overlap.
Configuration rejects bool and coercible numeric types; overlap must be smaller
than the positive maximum. The function requires explicit configuration.

Windows advance without shifting when whitespace-only windows are omitted.
Emitted ordinals are contiguous from zero; original nonblank passages and all
non-whitespace code points remain covered. Each immutable chunk carries document,
revision, opaque source reference, full source digest, configuration/algorithm
identity, half-open original byte interval, exact text, and deterministic ID.
Source slices and IDs are derived during construction, including direct calls.

The 97 focused cases cover Arabic/mixed text, 1–4-byte code points, combining
marks and emoji sequences, LF/CRLF, embedded NUL/BOM, exact byte recovery,
non-whitespace coverage, all three existing synthetic fixtures, short/equal/long
documents, long uninterrupted text, whitespace gaps, zero/maximal overlap,
determinism, changed source/config/document/revision/source reference, algorithm
version capture, ambiguous delimiter pairs, equal passages at different intervals,
input ownership, immutable nested configuration, invalid configuration/offsets,
and sanitized decoder rejection without retained exception context.

## Fresh verification

All final commands below exited 0. Database execution is recorded separately.

| Check | Command | Result |
|---|---|---|
| Focused chunking tests | `.venv/Scripts/python.exe scripts/run_tests.py tests/test_document_chunking.py` | **97 passed in 0.22s** |
| Complete pure suite, including existing HTTP tests | `.venv/Scripts/python.exe scripts/run_tests.py` | **310 passed, 1 warning in 0.95s**, no skips or deselections |
| Ruff | `.venv/Scripts/python.exe -m ruff check .` | Passed |
| Formatting, including Python documentation fences | `.venv/Scripts/python.exe -m ruff format --check .` | Passed |
| Strict mypy, extended to tests/scripts/example | `.venv/Scripts/python.exe -m mypy src tests scripts examples/chunk_document.py` | Passed, 30 files |
| Locked environment | `uv sync --locked --dev --offline` | Passed, 31 packages |
| Lockfile consistency | `uv lock --check --offline` | Passed, 31 packages |
| Dependency compatibility | `uv pip check` | All 31 installed packages compatible |
| Runnable walkthrough | `.venv/Scripts/python.exe examples/chunk_document.py` | Four source-linked chunks; every byte-slice recovery assertion passed |
| Whitespace | `git diff --check`, plus new-file whitespace checks | Passed |
| Storage/dependency boundary | `git diff --exit-code HEAD --` followed by the existing adapter, schema, publication modules, harness, PostgreSQL tests/support, `pyproject.toml`, and `uv.lock` paths | No changes |

The uv commands use the task-local `UV_CACHE_DIR` at `.cache/uv`. An initial
`uv pip check` without that setting could not initialize the host cache; the
workspace-cache run passed. No execution policy or machine configuration changed.

Initial Ruff feedback identified a missing explicit zip policy and formatting in
the new test file and one documentation fence. These were corrected before final
checks. The first walkthrough failed to print Arabic through the host's cp1252
stdout. It now escapes only its display with `ascii()`, keeping exact source
bytes/text unchanged; the final run completed normally with no encoding override.

The full suite retains the existing Starlette/httpx deprecation warning. It was
not hidden or resolved by an unrelated dependency change. No assertions were
weakened or tests skipped to obtain a passing result.

## Carried database evidence and limitations

Step 03C's **64 native PostgreSQL checks plus complete-record restart verification**
remain carried evidence from the unchanged storage implementation; they were not
rerun or presented as fresh Step 04A database execution. The prior native run also
confirmed normal durability settings and successful cleanup. Details remain in
`docs/verification-step03c.md`.

Docker execution is still **unverified** because the earlier environment had no
running Docker engine. No Docker container/image/restart result is claimed here.

Code-point windows may separate graphemes, CRLF pairs, and Markdown structures.
Overlap duplicates text and increases processing/output cost. The offset index
and tuple materialize data in memory. No capacity, token-limit, semantic, or
retrieval-quality guarantee follows from these correctness tests. Configuration
defaults require future retrieval evaluation.

Step 04B still owns authoritative catalog reads, publication/configuration binding,
guarded publication-state rechecks before committing ingestion, prevention of stale
withdrawn-content availability, and current state plus request-eligibility checks
during retrieval. These operations are documented, not implemented here.

All Step 04A changes are left uncommitted and unstaged for review. No push,
deployment, or next-milestone work was performed.
