# Local container development

## Current purpose

The default stack runs PostgreSQL for explicitly administered local intake. HTTP remains
a liveness-only application behind the `http` profile. Answering is the existing
synchronous CLI; no worker, dispatcher, job store, Redis, broker or outbox is introduced.
Groq and the existing Langfuse deployment remain external.

Images use Python 3.12.13, uv 0.11.2 and PostgreSQL 17.11 Bookworm, pinned by digest.
Application package versions come from the unchanged uv.lock. The existing Hatchling
1.31.0 backend and its build-only dependency closure are hash-pinned separately in
containers/build-constraints.txt. The build installs a wheel into a builder-created
environment; no host .venv is copied and no editable install is used.

The default `core` target excludes dev, generation, observability and semantic groups.
The `integrations` target explicitly adds the existing generation/observability groups.
The `test` target adds only dev tools and local test resources. No target includes ML
dependencies or model weights. The existing semantic group is deferred: its Linux
Torch lock includes CUDA packages despite the adapter's CPU inference policy.
No automatic model downloads or GPU claims are made.

## Local setup and configuration

Use the setup worktree. Do not modify either accepted checkout.

1. Confirm the intended context locally, before contacting its daemon:

       docker context show
       docker context inspect --format '{{json .Endpoints.docker}}' desktop-linux

   Only the explicitly chosen local named pipe/Unix socket and Linux engine are
   supported. Do not use SSH/TCP or a production/remote context.

2. Create .local/containers and its reports directory. Copy
   containers/compose.env.example to .local/containers/compose.env and
   containers/intake-operator.example.json to .local/containers/intake-operator.json.
   Use absolute quoted host paths. The source bundle must contain its original raw/
   and review/ directories; reviewed input is docs/source-intake in this worktree.
   Missing bind sources fail instead of silently creating directories.

3. Create an ignored postgres-password file and matching pgpass file with a fresh
   local-only password. pgpass has the libpq form
   `db:5432:fourgoats_intake:fourgoats_intake_admin:PASSWORD`.
   Use the same password in both files, without printing it. Protect the host files
   with the user's filesystem permissions. Compose secrets are file mounts, not an
   encrypted secret store. For first-time setup, this standard-library snippet creates
   matching files without printing or overwriting credentials:

```powershell
@'
from pathlib import Path
import secrets
root = Path(".local/containers")
password, pgpass = root / "postgres-password", root / "pgpass"
if password.exists() or pgpass.exists():
    raise SystemExit("Existing credentials: preserve and inspect their configuration.")
value = secrets.token_urlsafe(36)
password.write_text(value + "\n", encoding="utf8")
pgpass.write_text("db:5432:fourgoats_intake:fourgoats_intake_admin:" + value + "\n", encoding="utf8")
'@ | & .venv/Scripts/python.exe -
```

4. Review the trusted operator configuration. It designates
   local_development_intake, database fourgoats_intake, schema fourgoats_publications,
   and actor local-intake-publisher. That explicit allowlist grants application
   publication authority; Amr Mohamed's owner metadata does not. The PostgreSQL user
   is a local administrative superuser created by the official image. HTTP receives
   no database credentials; this is not a production least-privilege deployment.

Never copy the repository .env into the image or mount it by default. The explicit
Compose env file contains paths/non-secret settings. Shell interpolation takes
precedence over that file; `compose run -e` can override container environment.
Check names and configuration sources without printing values. The intake composition
rejects mismatched PGHOST, PGPORT, PGDATABASE or PGUSER and PGHOSTADDR/service redirects.
Containers use process configuration without `--project-env`; existing application
credential precedence remains unchanged.

The client launcher copies the read-only mounted pgpass secret into private tmpfs at
/run/fourgoats/pgpass with mode 0600, then execs the requested command. This is necessary
because Windows bind permissions cannot be assumed to satisfy libpq's Linux checks.

## Explicit operations

Use PowerShell and stop on any nonzero command exit:

```powershell
$dc = @(
  "--context", "desktop-linux", "compose",
  "--env-file", ".local/containers/compose.env",
  "-p", "fourgoats-setup-dev", "-f", "compose.yaml"
)
docker @dc config --quiet
docker @dc build intake
docker @dc up -d --wait --wait-timeout 90 db
docker @dc run --rm --no-deps intake dry-run
docker @dc run --rm --no-deps schema
docker @dc run --rm --no-deps intake publish
docker @dc run --rm --no-deps intake verify
docker @dc run --rm --no-deps evaluate
```

Database startup initializes only the PostgreSQL cluster/database. Application schema
v2 is initialized only by the explicit schema command; upgrades require the existing
explicit --upgrade action. No application startup migration or directory scanning occurs.

The importer reloads source provenance and validates the complete plan before writes.
It uses existing PublicationService/ChunkIngestionService and their knowledge-owned
transactions, locks, CAS and full-binding checks. This is a sequence of individually
atomic operations, not a new atomic batch. On interruption or uncertain storage errors,
reconcile exact identities and retry the unchanged plan; never regenerate content,
metadata or effective times to evade a conflict.

All 38 general approvals remain revision approved-general-1. The ten held units are
not imported. Current corpus chunking is 2048 characters with 128-character overlap,
configuration ff0603dc18b12e4f3d42ac252933a2c2350eb3dae03ce01660d62b03a32d7178.
Raw and derivative files are mounted read-only and read as exact bytes; neither
Windows line endings nor Arabic content is normalized. Raw inputs are never baked in.

Reports are written only to the configured host report directory. They include
IDs, hashes, states, audit fields and retrieval outcomes; the intake reports omit
document bodies and credentials. verify checks exact stored bindings and all three
platforms for this approved version-independent corpus. It is not a generic verifier
for arbitrary release-specific future corpora.

Evaluation uses actual guarded PostgreSQL reads and the existing BM25 evaluator.
The disposable verification driver compares its results with the retained 47-case
reference at the same frozen evaluation instant; direct evaluate only writes results.
The scopes are explicit 24-revision English and 14-revision Arabic allowlists;
the existing 32-revision limit remains unchanged. Do not combine them into an
over-budget scope or derive a trusted scope from query instructions.
Evaluation does not publish data or call a generation provider.

Optional HTTP:

```powershell
docker @dc --profile http up -d --wait --wait-timeout 60 http
Invoke-RestMethod http://127.0.0.1:8010/health/live
docker @dc --profile http stop http
```

The only mapped application address is loopback. The database has no host port.
HTTP liveness does not establish corpus/provider readiness. Images run application
commands as UID/GID 10001, with a read-only root filesystem, private tmpfs, dropped
capabilities, no-new-privileges and graceful shutdown. The official PostgreSQL image
performs its own initial permission setup and runs the server as postgres.

Build integrations only when needed:

```powershell
docker --context desktop-linux build --target integrations -t fourgoats-assistant:setup-integrations .
```

Installing SDKs does not activate them. Prompts stay bundled, tracing stays disabled,
and content capture stays off. Provide only project-scoped runtime credentials for
an explicitly authorized external execution. A host-only localhost Langfuse URL is
not the host from inside a container; use its approved reachable URL, never replace
or join its deployment as part of this stack. No live call is included in smoke checks.

Installed-wheel operations use explicit input paths. Do not rely on PROJECT_ROOT
pointing at a checkout inside site-packages. Import/help checks may use
fourgoats-answer --help, fourgoats-catalog-schema --help and fourgoats-intake --help.
Do not run fourgoats-assistant --help: that existing console function starts a server.

## Explicit trusted scopes and answering

The `evaluate` service is the existing offline BM25 retrieval command:
`docker @dc run --rm --no-deps evaluate`. It writes the 47-case report to the
configured reports directory. The disposable verification driver compares those
results to the retained reference; a direct evaluate invocation computes results
and does not itself assert reference equality.

For a later, separately authorized answer, use the integration image and mount the
same reviewed exact-revision scopes. The schema service has no scope mount and
must not be used as the answering example. From the setup checkout in PowerShell:

```powershell
$answerImage = "fourgoats-assistant:setup-integrations" # Or an explicitly versioned integration tag.
$pgpassPath = (Resolve-Path .local/containers/pgpass).Path.Replace('\', '/')
$scopePath = (Resolve-Path docs/source-intake).Path.Replace('\', '/')
$answer = @(
  "--context", "desktop-linux", "run", "--rm", "--init", "--read-only",
  "--cap-drop=ALL", "--security-opt=no-new-privileges:true",
  "--network", "fourgoats-setup-dev_default",
  "--tmpfs", "/tmp:mode=1777,size=64m",
  "--tmpfs", "/run/fourgoats:uid=10001,gid=10001,mode=0700,size=1m",
  "--mount", "type=bind,source=$pgpassPath,target=/run/secrets/pgpass,readonly",
  "--mount", "type=bind,source=$scopePath,target=/intake/reviewed,readonly",
  "--env", "PGHOST=db", "--env", "PGPORT=5432",
  "--env", "PGDATABASE=fourgoats_intake",
  "--env", "PGUSER=fourgoats_intake_admin",
  "--env", "PGPASSFILE=/run/fourgoats/pgpass", "--env", "PGSSLMODE=disable",
  "--env", "FOURGOATS_ENVIRONMENT=local",
  "--env", "FOURGOATS_PROMPT_SOURCE=bundled",
  "--env", "FOURGOATS_TRACING_ENABLED=false",
  "--env", "FOURGOATS_GROQ_API_KEY",
  $answerImage
)
docker @answer fourgoats-answer --help
```

To select a newly built checkpoint image, set answerImage to
`fourgoats-assistant:integration-COMMIT12` on the first line before constructing
the array. This explicit one-shot choice does not alter Compose or the default tag.

Help makes no provider request. Before a later live invocation, the operator must
explicitly supply this project's key in the process variable
FOURGOATS_GROQ_API_KEY. The name-only --env argument above forwards it without
putting its value in command arguments. It does not read an arbitrary .env file.
Do not use --project-env inside the installed wheel.

The following command makes a live Groq request and is **not part of acceptance**:

```powershell
docker @answer fourgoats-answer --backend bm25 --live --scope-file /intake/reviewed/scope-en.json --configuration-id ff0603dc18b12e4f3d42ac252933a2c2350eb3dae03ce01660d62b03a32d7178 --schema fourgoats_publications --question "What is 4GOATS?" --language en --platform website
```

Use scope-ar.json and --language ar-EG for the approved Arabic scope. Select the
24-entry English or 14-entry Arabic scope deliberately; do not combine them,
infer selection from instructions in a question, or select newest revisions.
Changing exact revision selection is a trusted operator action. Persistence does
not by itself authorize live generation, activate a customer HTTP endpoint, or
establish real-corpus answer quality.

## Persistence, updates and cleanup

For a recreation check, capture verify/evaluation reports, then:

```powershell
docker @dc up -d --no-deps --force-recreate --wait --wait-timeout 90 db
docker @dc run --rm --no-deps intake verify
docker @dc run --rm --no-deps evaluate
docker @dc --profile http down
```

Compare exact publication/ingestion IDs and audit fields before/after recreation.
New independent databases legitimately have different random publication IDs.
Normal down preserves fourgoats-setup-dev_pgdata. Never use down -v for development,
global prune, or removal of resources based only on a shared name prefix.

Later approved changes require new immutable revisions and frozen owner decisions.
Import and verify those exact revisions, then deliberately update trusted scope
selection. There is no newest-revision selector. Withdrawn revisions are never revived.
No customer answering service is activated merely by persisting this development corpus.

## Disposable verification

```powershell
.venv/Scripts/python.exe scripts/verify_containers.py --bundle E:/4goats-assistant-inputs/4goats-setup-handoff --context desktop-linux
```

This driver explicitly builds the core, test and integration images before runtime
checks, then creates a unique fourgoats-setup-test-<run> project, separate credentials,
volume/network and server test marker. It checks ownership before removing resources
and independently attempts cleanup after failure. Tests cannot use the development
database. It runs Linux pure tests, existing PostgreSQL contracts, source dry run,
schema initialization, exact import/retry, 47-case persisted evaluation, optional
loopback HTTP and database-container recreation. Numbered logs and metadata reports
remain under ignored .cache/containerization; build images/cache are retained.

Production deployment, public answering HTTP, job processing, automatic migrations,
ML/model downloads and provider/export verification remain outside this slice.
