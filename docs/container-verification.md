# Container verification - 2026-11-30

This report records the implementation run. Subsequent bounded tooling/query fixes
and fresh acceptance checks are documented in [checkpoint acceptance](container-acceptance.md).
The 693/128 results below are retained evidence, not rerun acceptance counts.

## Observed outcome

The approved container slice is implemented in the setup worktree, unstaged and
uncommitted. The default Compose startup is database-only. HTTP remains an optional
liveness-only profile. No durable worker/dispatcher/job store/outbox was added.

The 38 owner-approved general documents at approved-general-1 were actually published
and ingested into the explicitly designated local_development_intake target:

- Context: desktop-linux, local Docker Desktop Linux named pipe.
- Compose project: fourgoats-setup-dev.
- Database/schema: fourgoats_intake / fourgoats_publications.
- Persistent named volume: fourgoats-setup-dev_pgdata.
- Owner: Amr Mohamed; trusted application publishing actor: local-intake-publisher.
- Running service: db only; no database host port and no answering server.
- Source/intake mounts read-only; raw originals and frozen metadata/content unchanged.

This supersedes the earlier persistent-target blocker recorded by the native curation
slice. These records are persistently available only in this development target.
No accepted original checkout, production runtime, or trusted answering scope was
automatically activated. The ten held units remain excluded.
The exact IDs/revisions, content hashes, publication/ingestion IDs and original audit
fields are retained in source-intake/container-publication-results.json.

## Fresh verification and provenance

| Check | Actual result |
| --- | --- |
| Local context inspection, then daemon query | Local named pipe, Linux/amd64; Engine/CLI 29.4.0, Compose 5.1.1 |
| Core, integration and test image builds | Passed from pinned images and unchanged uv.lock |
| Runtime package audit | Python 3.12.13, UID 10001; all 16 core / 39 integration distributions match lock versions |
| Core imports and genuine CLI help | Passed; imports resolve under /opt/venv, optional SDKs/ML absent |
| Integration imports | Passed with network disabled; no clients constructed |
| Linux container pure suite | 693 passed in 16.14s; one existing Starlette deprecation |
| Container PostgreSQL/shared contracts | 128 passed in 58.93s |
| Normal startup plus optional HTTP before schema initialization | Liveness passed; application schema remained uninitialized |
| Explicit schema initialization and retry | Passed |
| Raw/source dry run | 38 ready, ten held, zero writes |
| Actual publication/ingestion and retry | Passed in disposable and development targets |
| Guarded corpus verification | Exact metadata/content/chunk bindings; Android/iOS/web general applicability |
| Persisted BM25 evaluation | All 47 cases match retained reference before/after recreation |
| Database container recreation | Exact publication/ingestion identities and audit fields preserved |
| Disposable resource cleanup | Passed, including the earlier failed run; development data preserved |
| Ruff lint / format | Passed; final check reported 218 files already formatted |
| mypy src | Passed, 121 source files |
| Architecture checker and tracked whitespace check | Passed |

The pure-suite duration above is read from the successful final disposable run, not
added to earlier native results. Detailed command/stage metadata and image identities
are retained in container-verification.json. Host-side preliminary focused checks
passed 12 tests with two Linux-only permission checks skipped; those permission checks
then ran successfully in the Linux pure suite.

The first container PostgreSQL run passed 127 tests and failed one existing offline
evaluation because /opt/project/.cache did not exist on the read-only test filesystem.
The correction adds a writable test-only tmpfs at that exact cache directory.
No product behavior, existing assertion, frozen label or domain/SQL implementation was
changed to pass it. The subsequent complete run passed all 128 checks and cleanup.
The Dockerfile frontend was also pinned to the same digest already observed in the
first build; runtime dependency versions did not change.

Full container tests were performed against the implemented Python/SQL/configuration
candidate at that implementation stage. Later acceptance corrections are recorded
separately in container-acceptance.md. Images were rebuilt
after the README status update so installed wheel metadata also includes that text.
Final core/integration audits prove exact byte agreement for all application Python
files with the candidate, matching locked versions and the same pinned base images.
The final core is also checked by another persisted readback below; full suites are
not reported as rerun after documentation-only edits. The final-image persisted
readback exactly matched the original identities and audit fields.
No native test result is presented as a fresh Docker result. Earlier native PostgreSQL
restart/durability evidence remains historical evidence; this slice freshly verifies
actual corpus persistence across Docker container recreation, not host power loss.

## Retrieval limits

The retained evaluation instant, expected-source labels and scopes are unchanged:
24 English and 14 Arabic exact revisions, within the existing 32-revision limit.
Supported mean recall@3 is 1.0. Four unsupported questions still return lexical matches;
those failures are retained rather than relabeled. Held/mobile/unknown-revision cases
remain unavailable. This is retrieval/identity verification, not semantic answer quality,
fresh real-E5 parity, real-corpus generation quality or production capacity.

No live Groq request, Langfuse export, prompt mutation or model download occurred.
SDK presence does not enable tracing or managed prompts: normal defaults remain
bundled/tracing-off/content-capture-off. The previous synthetic live verification is
carried historical evidence, not rerun or extended to this corpus.

## Operations and retained resources

See container-development.md for explicit commands and configuration. Actual commands
used the equivalent of:
- docker --context desktop-linux compose --env-file .local/containers/compose.env -p fourgoats-setup-dev -f compose.yaml build intake
- .venv/Scripts/python.exe scripts/verify_containers.py --bundle E:/4goats-assistant-inputs/4goats-setup-handoff --context desktop-linux
- Explicit development up --wait; intake dry-run; schema; intake publish/verify; evaluate.
- Exact publication retry, up --force-recreate for db only, then verify/evaluate again.
- .venv/Scripts/ruff.exe check . and format --check .
- .venv/Scripts/mypy.exe src
- .venv/Scripts/python.exe scripts/check_architecture.py
- git diff --check

Actual runtime configuration is isolated under ignored .local/containers; no ambient
Compose interpolation variables overrode that file during this execution. Database
passwords were generated locally and never printed or baked into images. The original
project .env files were not changed or used for these offline operations.

Disposable projects use unique run IDs, separate volumes and server ownership markers.
Their containers, networks and volumes were removed only after ownership checks.
Build images/cache and ignored numbered logs remain for reproducibility. Development
volume and credentials remain intentionally. Never prune globally or remove development
volumes as test cleanup. A normal development compose down preserves its named volume.

The local database user is an administrative superuser, intentionally scoped to this
non-public development database. Production deployment/roles, backups, host disaster
recovery, external provider delivery, persistent answering activation and ML images
remain separate work. Editing first-boot password files does not rotate an existing
database password; do not delete the development volume to work around authentication.

Original main and the architecture checkout retain their accepted HEAD and tracked/index
state; original .vscode/settings.json remains unrelated/untracked. Protected settings
and original raw-source hashes remain unchanged. No staging, commit, merge, push or
deployment occurred.
