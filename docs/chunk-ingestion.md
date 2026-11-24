# Step 04B: persistent ingestion with publication fencing

The synchronous application entry points are
`ChunkIngestionService.ingest(identity, config, now=...)` and
`read_eligible_chunk_set(identity, configuration_id, context, now=...)`.
They use `PostgresChunkSetCatalog`, sharing the existing publication adapter's
connection ownership, READ COMMITTED transactions, timeouts, and sanitized errors.
`ChunkSetStorage` is the small atomic storage boundary, not a plugin framework.
There are no queues, workers, leases, authentication, HTTP operations, embeddings,
vector storage, retrieval ranking, or generation.

## Authority and immutable bindings

Ingestion accepts a revision identity and validated chunking configuration. It
obtains the source artifact from the authoritative publication catalog. Unknown,
withdrawn, internal, or unapproved sources are rejected. The operation never accepts
a caller's document body, approval flag, or source path. `source_ref` stays opaque.
Future-effective sources may be ingested; ingestion is not request eligibility.

`ChunkSet` is a frozen proposal containing the complete source publication snapshot,
configuration, and ordered immutable `DocumentChunk` tuple. The expected count and
ordered chunk IDs are exposed through `expected_chunk_count` and `chunk_ids`.
`IngestionReceipt` contains the set and its original UTC `ingested_at`. Audit time
is explicitly supplied by trusted calling code; it does not authenticate an actor.
Naive or UTC-unrepresentable times are rejected through the existing time contract.

The deterministic ingestion ID hashes this ASCII-escaped compact JSON array, using
the same unambiguous encoder as Step 04A:

```text
["fourgoats.ingestion", "1", document_id, revision, publication_id, configuration_id]
```

The persisted manifest separately records the complete metadata field values,
whole-source content digest, revision and publication identities, original
publication actor/time/state, algorithm/version, full configuration, configuration
identity, expected count, and ordered chunk IDs. This separation lets an ingestion
identity detect a conflicting binding rather than silently minting a replacement.
Finalization also compares exact source bytes, not only the content digest.

Step 04A chunk IDs and offsets are unchanged. Identical source/configuration gives
identical chunks, but chunk IDs contain no current publication authority. Even a
perfect source digest says nothing about whether publication has been withdrawn.

## Finalization, withdrawal, and retry

1. Read the authoritative publication snapshot and check public/approved admission.
2. Compute the full chunk set and SQL payloads outside the final transaction.
3. Open a transaction, check schema v2, and lock the publication with
   `SELECT ... FOR UPDATE`, the same row lock used by withdrawal compare/exchange.
4. Recheck existence, published state, public/approved metadata, and full publication
   equality with the source snapshot. Equality includes publication identity,
   metadata, exact content, digest, and original audit fields.
5. Under that lock, either find an existing set for the explicit configuration or
   insert its manifest and every ordered chunk. Commit before returning success.

For a new set, **transaction commit is the linearization point**. Publication
remains locked from the final snapshot check through that commit. If withdrawal
commits first, a waiting finalizer reads the withdrawn row and rejects. If ingestion
commits first, withdrawal may commit afterward, making the retained set unavailable.
Ingestion never writes or restores publication state. A failed insertion or rejected
commit leaves no new partial manifest/chunks. A lost commit acknowledgement is an
unknown outcome, reported as a storage failure rather than success.

An exact retry while still published performs no chunk UPDATE/DELETE/INSERT and
returns the original receipt/time. Conflicting source bindings or ordered output
for the same ingestion identity raise `ChunkSetConflict`. A later retry after lost
acknowledgement safely observes the complete persisted set, if it committed.
Retries after withdrawal are denied, including retries of already stored results:
idempotency does not bypass current publication authority.

Different configurations coexist. Reads always name a configuration ID; there is
no implicit latest configuration or overwrite path. The publication service's
immutable-per-revision binding rules remain unchanged. Trusted direct storage
mutation that bypasses those rules is detected by full source/manifest checks.

## Guarded reads and outcomes

A guarded read locks the current publication row, requires published state, and
evaluates the existing eligibility policy against **current metadata**, the supplied
request context, and an explicit timezone-aware time. This includes visibility,
approval, effective interval, platform, and exact platform-scoped release version.
It then captures the manifest and ordered rows in the same transaction. Locks are
released before deterministic chunk reconstruction and validation; the captured
source/chunk view remains immutable.

A successful guarded read linearizes at its read transaction's commit, before
reconstruction. A withdrawal committed before the operation begins prevents access.
A concurrent withdrawal can wait for the read and commit afterward; that read may
return the earlier eligible snapshot. This is not a durable authorization grant
for later caching, retrieval results, or generation. Those boundaries must recheck
current state and eligibility according to their own consistency requirements.

| Outcome | Meaning |
|---|---|
| `SourceNotFound` | No authoritative source publication |
| `SourceUnavailable` | Current publication is withdrawn |
| `SourceNotAdmissible` | Ingestion source is not public and approved |
| `SourceChanged` | Final source no longer equals the chunking snapshot |
| `ChunkSetNotFound` | Eligible published source has no set for this configuration |
| `ChunkSetIneligible` | Policy rejects the request; `reason` contains only the eligibility enum |
| `ChunkSetConflict` | Existing ingestion identity has a different manifest or output |
| `InvalidStoredChunkSet` | Stored manifest/chunks fail completeness or exact reconstruction |
| `UnsupportedStoredChunker` | Stored algorithm/version has no supported decoder |
| `CatalogStorageError` / `CatalogSchemaError` | Sanitized storage/commit or schema failure |

Physical retention is separate from availability. Withdrawal leaves chunk rows
intact for this milestone. All application chunk reads use the guarded operation;
the adapter's private raw-row helpers are trusted storage/test implementation details,
not an alternate public read API. Production role design remains outside scope.

## Schema v2 and explicit migration

The existing publication table and its accepted domain values are unchanged.
Schema v2 adds:

- `chunk_sets`: deterministic ingestion ID, publication revision locator foreign
  key, explicit configuration ID, binary manifest, and original ingestion time.
  `(revision_key, configuration_id)` is unique.
- `document_chunks`: ingestion foreign key, ordinal, original byte offsets,
  unchanged chunk ID, and exact UTF-8 text stored as bytea. The primary key is
  `(ingestion_id, ordinal)`.

Manifest JSON uses ASCII escaping and bytea, retaining accepted NUL, long identifiers,
and surrogate audit identifiers without new PostgreSQL text/B-tree restrictions.
Chunk offsets/counts fit the existing PostgreSQL field/resource limits; configuration
integers stay in JSON and are not narrowed to an SQL integer type.

Fresh initialization, against an explicitly configured database:

```powershell
uv run --locked fourgoats-catalog-schema --schema fourgoats_publications
```

Explicit existing-v1 upgrade:

```powershell
uv run --locked fourgoats-catalog-schema --schema fourgoats_publications --upgrade
```

`initialize_schema` accepts fresh or supported v2 schemas, and refuses v1 rather
than migrating it implicitly. `upgrade_schema` accepts v1, creates both tables and
advances the version atomically, or accepts already upgraded v2 without rewriting
data. Both paths use the same transaction-scoped advisory lock. Unsupported or
missing version data is rejected. A failed DDL step rolls back tables and version.
Ordinary imports, reads, ingestion, and publication commands never migrate.
Existing v1 deployments need the explicit upgrade before using the updated adapters.
This task ran migrations only against disposable task-owned test clusters/schemas.

On rehydration, the adapter parses and validates the stored configuration, rejects
unsupported algorithm/version without relabeling, reconstructs canonical chunks
through Step 04A, and compares the entire manifest and every ordered row. It checks
count, IDs, offsets, source text, and ordering, detecting missing/extra/inconsistent
rows. Reconstruction runs after commit, outside publication locks. Malformed JSON
or validation errors are replaced outside their handlers with fixed typed errors;
raw inputs and driver exception contexts are not returned or logged.

## Synthetic application walkthrough

After explicit initialization and publication of the existing synthetic fixture:

```python
from datetime import UTC, datetime

from fourgoats_assistant.chunk_ingestion import ChunkIngestionService
from fourgoats_assistant.document_chunking import ChunkingConfig
from fourgoats_assistant.document_eligibility import RequestContext
from fourgoats_assistant.document_metadata import Platform
from fourgoats_assistant.postgres_catalog import PostgresPublicationCatalog
from fourgoats_assistant.postgres_chunks import PostgresChunkSetCatalog
from fourgoats_assistant.publication import RevisionIdentity

service = ChunkIngestionService(PostgresChunkSetCatalog(PostgresPublicationCatalog()))
identity = RevisionIdentity("synthetic-product-overview", "rev-a")
config = ChunkingConfig(80, 20)
at = datetime(2026, 6, 1, tzinfo=UTC)
receipt = service.ingest(identity, config, now=at)
assert service.ingest(identity, config, now=at) == receipt
visible = service.read_eligible_chunk_set(
    identity, config.configuration_id, RequestContext(platform=Platform.ANDROID), now=at
)
assert visible == receipt
```

No source body is supplied to ingestion. Each returned chunk still satisfies the
Step 04A original-byte slice invariant. After an authorized withdrawal, both a new
guarded read and an ingestion retry raise `SourceUnavailable`, even if SQL inspection
shows the old rows still exist. Run the repository's disposable native/Docker harness
for a complete synthetic database lifecycle; see the [verification report](verification-step04b.md).

The baseline still counts code points, not tokens, and can split graphemes and
Markdown structures. It materializes source indexes, chunks, SQL parameters, and
rehydrated output; high overlap costs memory/CPU and may lengthen transactions.
Guarded reads currently serialize on the publication row. Per-operation connection
and statement safeguards are not a global deadline, pool, or capacity guarantee.
Before retrieval/generation, define cache revocation/use-time checks, role and
authentication policy, tokenizer limits, ranking evaluation, retention/deletion,
capacity/backpressure, and operational recovery. No such guarantees are implied here.

PostgreSQL lock semantics were checked with Context7 against the primary
[PostgreSQL 17 isolation documentation](https://www.postgresql.org/docs/17/transaction-iso.html)
and [row-lock documentation](https://www.postgresql.org/docs/17/explicit-locking.html).
