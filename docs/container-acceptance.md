# Container and persistent-corpus checkpoint acceptance - 2026-11-30

## Verdict and scope

Accepted after bounded verification/documentation corrections. This checkpoint combines
the pending approved corpus curation and containerized development implementation
since f05c303 on codex/managed-prompts-and-corpus. It adds no worker, dispatcher, queue,
model image, production deployment or new answering HTTP capability.

Standards review found no documented modular-monolith violation or actionable
smell-based finding. Spec review found the following corrected defects:
- The disposable verifier could run a stale setup-core tag because it built only
  test/integrations. It now explicitly builds intake/core before runtime checks.
  A hermetic Docker-command-boundary regression proves a failed core build stops
  execution before any runtime container/up operation.
- The runbook lacked a usable integration-image answer invocation with the dev
  network, pgpass and exact scope mounts. The corrected offline help invocation
  and mounted 24/14 revision scopes were actually checked, without generation.
- Direct evaluate computes a report but does not assert reference agreement; docs
  now locate that comparison in the disposable verifier.
- national-vision-ar contained literal question marks and no Arabic letters.
  Its question is repaired to real UTF-8 Arabic, with the expected document ID and
  every other expected-source label unchanged. A focused regression checks the
  exact question and Arabic-character presence.

- Git autocrlf=true would check out containers/install.sh with CRLF, making its
  Linux shell reject set -eu before installation. A narrowly scoped .gitattributes
  rule keeps only containers/*.sh as LF. Git checkout filtering and the actual
  Linux shell prefix failed before and passed after; no source/fixture normalization.

Both new Python regressions failed before their corrections and passed afterward.
No secret/configuration/lifecycle application code changed during acceptance.
The writable evaluation cache remains only a 64 MiB private tmpfs for the test
service at /opt/project/.cache, separate from application services, source mounts,
secrets and the persistent database volume.

## Verification provenance

Reused evidence, after reviewing unchanged implementation/configuration:
- 693 Linux pure tests, 128 Docker PostgreSQL/shared-contract checks.
- Explicit schema initialization, exact publication/retry and retained-volume
  container-recreation checks from the implementation slice.
- Existing SDK/mock evidence for unchanged credentials, prompt, telemetry and answer
  application code. SDK imports are not claimed as fresh provider/export delivery.
- Pinned base images, hash-constrained build tools, locked runtime versions and final
  installed application byte/version audits in container-verification.json.

Fresh acceptance checks:
- 26 affected offline tests (curated intake, intake CLI and verifier build ordering).
- Ruff lint/format, mypy (121 source files), architecture rules and staged whitespace.
- Read-only guarded verification of all 38 exact approved-general-1 revisions,
  complete metadata/content/chunk bindings, identities and original audit fields.
- Read-only catalog count: exactly 38 total and 38 published records. Together with
  exact reads of the complete approved set, this excludes all held/internal extras.
- All 47 BM25 cases match between fresh reference and actual PostgreSQL guarded reads.
  Supported mean recall@3 remains 1.0; all four unsupported lexical matches remain.
- Actual documented offline integration-image CLI help and scope-file validation.
- Git checkout filtering plus Linux shell execution for the LF installer rule.
- Filtered image/container/volume checks; no environment/configuration dump.
- Protected configuration/raw hashes and both accepted checkouts unchanged.

The historical retrieval-reference.json and native retrieval-postgres.json remain
unchanged. Automatic approval review rejected overwriting historical reference evidence;
separate container-acceptance-reference.json and container-acceptance-evaluation.json
retain the repaired-query results. Only national-vision-ar has changed ranked results.
The reusable verifier explicitly selects this new reference. No frozen expected-source
label or original synthetic evaluation label was weakened or relabeled.

The 693/128 suites were not rerun after these bounded tooling/test/query corrections.
Affected tests and fresh persisted evaluation cover those changes; application
publication/ingestion, SQL and SDK implementations remain unchanged.
Container-recreation evidence is retained, not rerun during acceptance. No persistent
republication, withdrawal, schema initialization, recreation or data deletion was used
for this acceptance.

## Persistent target and operations

Target: local_development_intake; project fourgoats-setup-dev; database fourgoats_intake;
schema fourgoats_publications; volume fourgoats-setup-dev_pgdata.
All 38 records remain published/readable at approved-general-1.
Owner is Amr Mohamed; application publishing actor is local-intake-publisher.
Owner metadata does not grant publishing permission.

The same owned PostgreSQL container remains healthy, with no host database port.
Only db runs. No customer answering service is activated. The ten held units remain
held; no draft customer publication or provider request was added.

Use container-development.md for the existing Compose command prefix, offline
evaluate, explicit intake verification, and integration-image answer invocation.
Answering requires an explicit trusted scope, configuration ID, platform and --live;
it was not executed during acceptance. Do not use fourgoats-assistant --help because
that existing native console command starts a server.

Persistence across container recreation does not establish backups, failover,
host-loss recovery, production capacity or production least privilege.
The development database account remains an explicitly documented administrative
superuser. Development volume/credentials and existing unrelated resources are retained.

Real-corpus semantic answer quality and fresh real-E5 parity remain unverified.
Live Groq/Langfuse delivery was not repeated. Any later durable worker needs a real
asynchronous-work requirement plus persisted job identity/state, claims/leases,
bounded retries, reconciliation and shutdown contracts; no placeholder was added.

This acceptance authorizes the single local checkpoint commit named
feat(runtime): containerize development and persist approved corpus.
No earlier commit is amended, and main/architecture are not merged or modified.
