# Setup implementation verification ? 2026-11-29

## Candidate and isolation

Task worktree: E:/4goats-assistant-setup.
Branch: codex/managed-prompts-and-corpus.
Base and unchanged HEAD: 170f4b3cd29a64b4bcb648637baa6b1d34b063b0.

Original E:/4goats-assistant remains on main at that HEAD with no tracked/index
changes and only unrelated .vscode/settings.json untracked.
The accepted architecture worktree remains clean on codex/architecture-isolation
at the same HEAD. No staging, commits, reset, stash, clean, merge, push or deployment
was performed. Task changes remain unstaged/uncommitted.

The new environment was created using uv sync --locked --offline --dev --group
generation --group observability. The default cache lacked charset-normalizer;
retrying with the existing architecture uv package cache succeeded offline.
The task environment has 50 installed packages from the existing 92-package lock;
Langfuse remains 5.2.0 and Groq remains 1.7.0. No dependency or lockfile change,
model download or original-environment installation was made.

## Implementation-run checks (carried into follow-up review)

Commands ran from the task worktree with its .venv, unless noted. Task-owned
.cache directories avoided an inaccessible shared pytest temp directory.

| Command/check | Final result |
| --- | --- |
| .venv/Scripts/python.exe -m pytest -q --basetemp .cache/setup-pure-final --tb=short | 665 passed in 9.99s |
| .venv/Scripts/python.exe -m pytest tests/generation tests/observability --generation-tests --observability-tests --basetemp .cache/setup-sdk-final -q --tb=short | 49 passed in 1.86s; mock HTTP/in-memory only |
| .venv/Scripts/python.exe scripts/check_architecture.py | Passed; no rule relaxation |
| .venv/Scripts/ruff.exe check . | Passed |
| .venv/Scripts/ruff.exe format --check . | 201 files already formatted |
| .venv/Scripts/mypy.exe src | Passed, 119 source files |
| uv lock --check --offline --python .venv/Scripts/python.exe | Passed, 92 resolved packages |
| uv pip check --python .venv/Scripts/python.exe | Passed, 50 compatible packages |
| uv build --offline --wheel --out-dir .cache/setup-dist --python .venv/Scripts/python.exe | Built fourgoats_assistant-0.1.0-py3-none-any.whl |
| git diff --check | Passed; Git emits existing LF/CRLF checkout notices |

uv commands used the existing architecture cache explicitly; no registry downloads
were allowed. The pure suite reports the existing FastAPI/Starlette httpx deprecation
warning. No dependency was upgraded to suppress it.

An isolated subprocess imported all three business public surfaces and prompt
composition directly from the wheel, asserting wheel-origin paths while blocking
Groq/Langfuse/OTel/model SDK imports. It resolved the bundled policy, checked the two
argparse CLI help paths, and intercepted the server entry-point's uvicorn.run call.
All passed. The wheel's packaged Python files match current candidate source
(normalizing Python text line endings for this comparison); raw document bytes and
frozen evaluation definitions were verified separately.

The task environment's installed fourgoats-answer.exe --help and
fourgoats-catalog-schema.exe --help passed. The server entry point has no help parser;
its dispatch was verified with a spy, not a final running server.

The unchanged frozen-input guard passed for 12 records. Both accepted main's existing
environment and the task environment evaluated the 18 BM25 cases using ReferenceReader;
all complete case results matched, including identities/citations/metrics/statuses.
This was a deterministic in-memory reference comparison, not PostgreSQL or real-E5.
Details remain in ignored .cache/setup-bm25-reference.json.

The real bundle dry run command:
.venv/Scripts/python.exe scripts/review_source_intake.py --bundle E:/4goats-assistant-inputs/4goats-setup-handoff --output docs/source-intake/dry-run.json

Result: four raw sources verified; 18 unapproved units; nine blocked topic drafts;
zero published documents, no database access. Six real-source evaluation proposals
remain separately marked draft/unverified.

## Regression evidence and corrections

Prompt tests freeze the exact original system-policy hash and message serialization;
exercise double-brace data without recursive expansion; reject unexpected variables,
roles, placeholders/shapes and invalid selectors; verify numeric pins and label moves;
check sanitized API failures versus network-only bundled fallback; exercise the actual
SDK cache and three-second/zero-retry HTTP boundary; prove remote use with tracing off
shares one owned client and initializes no OTLP exporter; and inspect real in-memory
generation spans for exact selected prompt version and privacy.

Initial focused execution demonstrated SDK 5.2 adds type=message to normalized chat
messages. Validation was corrected to accept that legitimate field while rejecting
placeholder and unsupported fields. Final SDK tests pass.

The structured prompt identity exposed the Step 06 evaluation reporter's shallow
dataclass serialization. The new isolated report test reproduced:
TypeError: Object of type PromptIdentity is not JSON serializable.
Replacing shallow field extraction with dataclasses.asdict fixed it. All five
answer CLI/evaluation tests passed afterward; final full pure verification includes
that regression. The test uses doubles and is not live provider/evaluation evidence.
No frozen assertions or labels were weakened.

Source tests exercise inherited pending status, placeholders/conflicts, role context,
internal-source exclusion, exact-byte duplicates, bounded paths/reads, full-draft
approval digests, immutable retry metadata, missing applicability/effective values,
and original publication retry/withdrawal behavior through public interfaces.
The existing full suite covers ingestion rejection and guarded eligibility.

Creating the worktree under existing Git conversion settings initially converted
four example Markdown files to CRLF:
examples/documents/README.md, internal-support.md, mobile-release.md, product.md.
This triggered the existing frozen source identity guard. Only these new-worktree
files were restored to their exact HEAD blob bytes; no fixture definition or label
changed. Git diff for those paths is empty, and byte comparisons to HEAD pass.
Git status still lists their stat/line-ending flags as modified; they are not content
changes. The index was deliberately not refreshed or staged to remove those flags.

One initial smoke invocation incorrectly assumed the server entry point recognized
--help. It briefly started the loopback development server. The task-owned smoke
processes were stopped; their PIDs and the port 8010 listener were confirmed absent.
No HTTP requests or provider/export/database operations were made by that smoke.
Final entry-point verification intercepts uvicorn.run and does not start services.
This deviation is recorded rather than claimed as a successful help check.

## Carried and blocked evidence

The accepted architecture report records 124 native PostgreSQL/shared-contract checks,
persisted BM25 evaluation/restart/cleanup, compatibility checks and carried real-E5
evidence. These are prior-checkpoint evidence, not fresh results of this slice.
Storage adapters, SQL, publication/ingestion transactions, guarded-read implementations,
rankers, hashes/profiles and schemas are unchanged. New intake preparation performs
no storage I/O; the public publication path is exercised offline. No native server or
model was started to repeat unchanged expensive checks.

The original project's explicit secret-loading path was checked for presence only.
Missing: FOURGOATS_GROQ_API_KEY, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY,
LANGFUSE_BASE_URL. Its .env exists and was not modified. The task worktree has no .env.
No values, credentials or headers were printed. No unrelated project was searched.

Remote baseline/candidate prompt creation/readback/compilation, authentication,
deployed server compatibility, actual Langfuse export/retrieval and live Groq
generation remain blocked/unverified. Remote payloads are prepared only; no observed
prompt version, object ID or trace URL exists. No live provider/export requests were
made. No semantic approval or publication is inferred from quote matching.
Docker and production capacity remain unverified.

## Scope

Modified implementation/configuration:
.env.example; bootstrap/answering.py; bootstrap/telemetry.py;
entrypoints/answer_cli.py; answering/_adapters/groq.py; answering/api.py;
answering/contracts.py; answering/ports.py; knowledge/api.py;
observability/_adapters/langfuse.py; observability/core.py; observability/policy.py.

New implementation:
bootstrap/prompts.py; bootstrap/source_intake.py;
answering/_application/prompts.py; answering/_adapters/langfuse_prompts.py;
knowledge/intake_contracts.py; knowledge/_application/intake.py.

Tooling/tests: scripts/review_source_intake.py; scripts/answer_evaluation.py;
tests/test_managed_prompts.py; tests/observability/test_managed_prompts.py;
tests/test_source_intake.py; tests/test_answer_cli.py;
tests/architecture_import_exceptions.json. The exception inventory adds only the two
explicit adapter imports for the new SDK test; enforcement rules are unchanged.

Documentation: README.md; managed-prompts-and-intake.md; this verification record;
docs/prompts/baseline.json and candidate.json; docs/source-intake/corpus.json,
dry-run.json and evaluation-draft.json.

All package paths above are under src/fourgoats_assistant/modules unless identified
as bootstrap, entrypoints or observability. Generated environments, wheel and logs
remain ignored. No credentials, raw bundle files or temporary editing drivers were
added to the candidate.

Final inventory: 16 tracked files have content changes and 17 project files are
untracked. Four additional example-file status flags have no Git diff and exact
HEAD bytes, as explained above. The task index is empty. A final hash comparison
confirmed all verified Python contents remained unchanged after the final suites.
Both accepted checkout tracked trees/indexes remained unchanged at final inspection.


## Follow-up acceptance review

The two review axes independently identified the same bounded defect: the Arabic
overview in docs/source-intake/corpus.json contained literal ASCII question marks
instead of Arabic. The artifact was restored as UTF-8 from its intended qualified
summary, preserving source spans, pending status, missing reviewer and all three
blockers. An English transformation note records the repair; dry-run.json was
regenerated. Raw source hashes remain unchanged.

The new test test_arabic_overview_survives_utf8_intake_and_stays_blocked failed
before correction on title '???? ?? 4GOATS' and passed afterward. It checks meaningful
Arabic text, UTF-8 preservation, retained publication gates and matching report digest.
Independent read-only verification found 180 Arabic characters and zero replacement
question marks in the repaired body.

Smoke inspection found a procedure error, with no application defect demonstrated.
The prior command in execution history assigned --help to argv and called the server
main; that function has no help parser and dispatches uvicorn.run unconditionally.
The retained logs show startup and later intercepted dispatch; the original driver
was not retained as a file. The new persistent architecture test injects a fake
uvicorn module before invoking main. Documentation now gives exact safe import/
dispatch/help commands and explicitly prohibits using the server command for help.
No server was started during this review.

### Fresh review checks

| Check | Result |
| --- | --- |
| New Arabic regression before fix | Failed on the corrupted title as expected |
| New Arabic regression and safe dispatch test after fix | 2 passed |
| .venv/Scripts/python.exe -m pytest tests/test_source_intake.py tests/test_architecture.py tests/test_managed_prompts.py tests/test_answer_cli.py --basetemp .cache/setup-review-focused -q --tb=short | 102 passed in 4.32s |
| .venv/Scripts/python.exe scripts/check_architecture.py | Passed |
| .venv/Scripts/ruff.exe check . | Passed |
| .venv/Scripts/ruff.exe format --check . | 202 files already formatted |
| git diff --check | Passed with existing line-ending notices |
| Installed fourgoats-answer.exe --help and fourgoats-catalog-schema.exe --help | Both passed without services |
| Independent baseline comparison to HEAD | Exact original policy and baseline chat template match; candidate separate |
| Application/dependency provenance comparison | All src Python bytes match the prior verification manifest; pyproject.toml and uv.lock unchanged |

The prior 665 pure and 49 SDK/mock/in-memory results above are reused implementation
evidence, not freshly rerun full-suite results in this review. All application package
code remains byte-identical to that candidate. The correction changes editorial JSON,
its report and two test files; the affected checks ran freshly. Previous type,
dependency, wheel/import, BM25 reference and compatibility evidence remains applicable
to unchanged runtime contents. PostgreSQL and real-E5 remain carried only.

### Current live status and isolation

Presence was checked through each checkout's existing explicit project loader, without
printing values. Task worktree .env: absent. Original .env: present, unchanged and
still missing the required recognized configuration. Missing names:
FOURGOATS_GROQ_API_KEY, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_BASE_URL.
The validation category is missing_project_configuration; authentication was not
attempted. Local setup instructions are in managed-prompts-and-intake.md.

Zero live Groq generations, Langfuse project reads/writes or exports were made.
No remote prompt was created, no production label moved and no actual trace was
retrieved. Existing exports are in-memory test evidence only, and no trace URL is
claimed. The synthetic checks do not establish real-corpus semantic readiness.

Both standards and spec reviews have no remaining demonstrated implementation
findings after the Arabic correction. The baseline migration is exact and candidate
tuning separate; independent flags, one owned lifecycle, one selected snapshot,
security/schema/budgets, privacy linkage and authority/public boundaries remain intact.
All real sources stay blocked; no document was published or ingested.

The branch and HEAD remain codex/managed-prompts-and-corpus at
170f4b3cd29a64b4bcb648637baa6b1d34b063b0. No staging or commit was performed.
The original and architecture checkouts remain at the accepted checkpoint; their
tracked contents/indexes and protected local settings/environment files are unchanged.


## Subsequent configured live verification

The previously blocked configuration was later supplied in this worktree's local
.env. Actual Langfuse authentication, baseline v1/staging candidate v2 creation and
exact readback, three capped Groq requests, zero-call no-evidence behavior, owned
flush/cleanup and all four retrieved trace audits passed. No production label moved.
See [the observed live verification report](setup-live-verification.md) for versions,
usage, trace URLs, configuration sources and limits. Earlier blocked entries above
are historical; they are not the current live status. Normal defaults still remain
bundled/tracing-off unless explicitly configured; audit overrides did not edit .env.
Real customer sources remain unapproved and unpublished.
