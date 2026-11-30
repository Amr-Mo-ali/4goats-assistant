# Owner-approved corpus verification - 2026-11-30

Current status: the subsequent [container slice](../container-verification.md) configured
a task-owned development target and persisted the 38 approved general documents.
The native/disposable results and blockers below describe the earlier curation stage.
Frozen corpus content/metadata and the ten holds are unchanged.

## Outcome and target

Content owner/approver is Amr Mohamed, as explicitly instructed. Clear supported
general material is approved across Android, iOS and web with version-independent
scope. Ownership metadata is separate from the existing trusted publishing actor.

Prepared: 38 frozen approved general derivatives (24 English, 14 Arabic), plus
10 explicitly held units. The historical nine-draft snapshot remains intact; it was
not approved wholesale. owner-decisions.json records each original draft's disposition
and remaining source-section decisions.

All 38 approved IDs at revision approved-general-1 were actually published and ingested
only into a task-owned disposable loopback PostgreSQL 17.11 cluster and isolated schema.
The trusted test publishing actor was publisher; the content owner was Amr Mohamed.
Complete IDs/revisions/ingestion IDs and exact schema category are in
disposable-publication-results.json. The target cluster/schema was cleaned afterward.
These documents are NOT persistently available in the application's database.

No explicit local development/intake target or existing application publisher
configuration was supplied. No PG target variables were present for the existing
libpq-based adapter. No default/unknown/production database was contacted or initialized.
Persistent application publication remains blocked on that specific configuration;
unrelated unresolved source sections did not prevent ready preparation and verification.

## Fresh checks

| Check | Result |
| --- | --- |
| Four raw hashes and recorded sizes/line counts | Match supplied inventory; originals unchanged |
| Approved-plan source dry run | 38 ready, 10 held, zero writes |
| Focused legacy/new intake tests | 27 passed |
| Full pure suite | 678 passed in 27.46s; existing Starlette deprecation warning |
| Final curated-plan focused tests after adding provenance/retry coverage | 12 passed |
| Existing owned native harness including four new real-corpus/import tests | 128 passed in 394.71s |
| Native restart persistence/durability probe | Passed; published/withdrawn records, chunk sets and original audit fields retained |
| Owned native cleanup | Passed, no new owned directories remain |
| Architecture checker | Passed |
| Ruff lint and format | Passed; 210 files already formatted |
| mypy src | Passed; 119 source files |

The full pure run preceded one added approved-plan provenance regression and the final
canonical-file immutability assertion. The affected curated tests then passed freshly;
no combined full-suite count is invented. Final source code is unchanged by those
test-only additions. Historical frozen evaluation labels and fixtures are unchanged.

The new native checks exercised actual publication/ingestion retry idempotency,
complete metadata/audit preservation, owner-versus-publisher authority, all three
platforms, source/blocker exclusion, same-revision conflicts, withdrawal protection,
a separate new revision, and explicit specific-release platform/version rejection.

The native restart probe uses the harness's established synthetic published/withdrawn
fixtures. It does not claim a restart of the curated schema, which the test fixture
drops after verifying the actual corpus. All writes were disposable.

## Actual-corpus retrieval

The separate curated-questions.json has 47 cases. BM25 uses the existing ranker and
an explicit 24-revision English scope or 14-revision Arabic scope. The existing
32-revision default budget was not increased. No selection derives from query
instructions; no newest-revision selector was added.

Reference evaluation and actual PostgreSQL evaluation match exactly:
- Expected supported sources: mean recall@3 = 1.0.
- Four unsupported questions still produce lexical matches; all are retained.
- Held mobile/web/version and unknown-revision scopes return no eligible corpus.
- General version-independent material remains eligible for web/iOS and arbitrary
  client version strings as explicitly approved.
- A separate approved synthetic release fixture verifies that a real specific-release
  gate rejects the wrong platform/version; the held Flutter material was not published.

Unsupported lexical matches remain a limitation. Retrieval and citation/quote identity
do not certify semantic answer correctness. Expected-source labels were authored for
this slice and remain subject to human usefulness/semantic review. No real E5 model
was loaded, no weights downloaded, and no provider/export request was made.

## Canonical decisions and future use

publication-plan.json stores the exact owner approvals, full draft digests,
DocumentMetadata and initial effective times. Existing metadata was not regenerated
when later topics were added. Retries reuse the same bytes and metadata. A later
approved content/metadata change needs a new immutable revision and explicit trusted
scope update; withdrawn revisions are never revived and newest is not selected
automatically.

The original four raw sources remain outside deployable application resources.
Source filename/digest/line mappings and transformation notes remain in the intake
sidecar. Internal Backend commands, Flutter engineering/design/scenario material,
raw prompts and editorial instructions stay excluded.

Specific holds remain: mobile role/navigation deployment mapping and enforceable role
context; chat conflicts; commercial terms/prices/refunds; minor/guardian/privacy policies;
support contacts/SLAs; current account/settings flows; metric definitions/scales and
release availability; planned feature/entitlement details; and unconfirmed launch/
store/affiliation/verification claims. See curation-and-publication.md for exact IDs
and missing facts. Owner approval did not turn those statements into current facts.

The public importer calls only the existing PublicationService and ChunkIngestionService.
It validates the whole plan before writes, preserves existing authority/CAS/transaction
semantics and skips ingestion for withdrawn retries. No direct SQL or source_ref
reopening was introduced. SQL, chunk algorithm, hashes/profiles, budgets and runtime
prompt/tracing defaults are unchanged.

Future publication requires an explicitly designated local development/intake target
and trusted application actor/services, a source-verified dry run, exact-plan import,
guarded eligible-read verification and deliberate exact-revision scope selection.
The detailed update/activation workflow is documented in curation-and-publication.md.

## Isolation

Base HEAD remains f05c303a16a5b783e0cddae4d3e74984c49714c7 on
codex/managed-prompts-and-corpus. This work is unstaged/uncommitted. No merge, push,
deployment or production prompt promotion occurred. Protected configuration and both
accepted checkouts remain unchanged; no live provider/export calls were made.
The normal assistant still uses its existing defaults and no persistent corpus
activation is claimed.
