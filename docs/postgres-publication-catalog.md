# Step 03C: PostgreSQL publication storage

This guide records the Step 03C schema-v1 design. Step 04B retains its publication
mapping and transaction semantics and adds schema v2 with an explicit v1 upgrade;
see [current schema and chunk-ingestion operations](chunk-ingestion.md).

`PostgresPublicationCatalog` implements the existing `PublicationCatalog` protocol.
`PublicationService`, document metadata, artifacts, eligibility, and the in-memory
adapter are unchanged. PostgreSQL coordinates storage operations; authorization,
admission, retry, conflict, and withdrawal rules remain in the service.

The implementation uses explicit SQL and Psycopg 3.3.x, locked to **3.3.9**. The
binary extra supplies libpq without requiring a compiler or a system client.
Windows also requires Psycopg's transitive tzdata dependency. No ORM, queue,
connection pool, authentication adapter, or publishing HTTP endpoint was added.

## Schema v1 and value mapping

| Domain value | Database representation |
|---|---|
| `(document_id, revision)` | Canonical ASCII-escaped JSON pair in `identity bytea` |
| Bounded index locator | `revision_key bytea`, SHA-256 of that identity encoding, primary key |
| Complete metadata | ASCII-escaped JSON in `metadata bytea`, including defaults and ordered applicability |
| Original content | `content bytea`, unchanged |
| Content digest | Lowercase hexadecimal text, checked against PostgreSQL `sha256(content)` |
| Publication identity and actors | Individually JSON-escaped strings in bytea columns |
| Audit timestamps | `timestamptz`, read in UTC and validated through `PublicationRecord` |
| Publication state | Constrained `published`/`withdrawn` text with consistent withdrawal audit fields |

This mapping addresses existing contract values, rather than tightening the domain:

- PostgreSQL text cannot hold NUL, while valid metadata, content, and audit
  identifiers can contain it. Binary storage preserves those values. Audit
  identifiers can also contain unpaired surrogate code points; ASCII JSON escapes
  preserve them. DocumentMetadata itself rejects unpaired surrogates.
- Revision identifiers have no domain length cap. Directly indexing arbitrary
  full strings would encounter PostgreSQL's B-tree entry limit. A fixed-size
  identity locator avoids imposing an artificial identifier length limit.
- The identity locator is **not record equality or a metadata integrity digest**.
  Every lookup checks the complete original identity bytes. A distinct identity
  sharing the locator fails explicitly with `CatalogIdentityCollision`, never a
  false match, revision conflict, or overwrite. This is a detected operational
  limitation requiring a schema redesign if a collision ever occurs.
- Equal canonical revision pairs necessarily share the primary key, so database
  uniqueness prevents duplicate bindings across independent writers. SQL checks
  also require that the locator matches the stored identity encoding. Writes to
  these tables belong to the trusted adapter/migration boundary; hand-written
  noncanonical identity encodings are not a supported publication interface.
- PostgreSQL field/message/resource limits still apply; this is not unlimited
  storage. They are not new product eligibility rules.

Rehydration validates metadata, calls the artifact builder with the stored digest,
and constructs a validated publication record. The builder limit is derived from
the actual stored byte length, so an artifact originally accepted with a larger
explicit authoring limit is not rejected by the default 1 MiB guardrail. No
whitespace, Unicode, content, or applicability-order normalization is introduced.
Invalid domain state or digest mismatches raise `InvalidStoredPublication`.
Driver-level decoding and SQL failures use the sanitized storage-error boundary.

## Atomic compare/exchange

Each operation uses **READ COMMITTED** and one owned connection/transaction.

1. `expected=None`: `INSERT ... ON CONFLICT (revision_key) DO NOTHING`. The
   database unique index arbitrates simultaneous insertions. A conflict is followed
   by a separate read that validates the full identity and stored record before
   returning False. READ COMMITTED gives that read a new statement snapshot.
2. Otherwise: `SELECT ... FOR UPDATE` locks the row. Rehydrate and compare the
   **complete record** with expected, including all metadata values, exact content,
   publication identity/state, and audit fields. A mismatch returns False. A match
   updates the locked row, then commits before returning True.
3. Missing rows and failed comparisons do not modify storage. A replacement whose
   identity differs from the requested identity raises the existing
   `InvalidPublicationRecord` before connecting.

The lock is held until commit/rollback. Two adapters or processes cannot both
replace the same expected snapshot after one commits a different record. There
is no Python coordination lock in this adapter and no multi-row transaction API.
Domain equality is evaluated after validation; binary metadata JSON spelling is
not substituted for the existing field-value equality semantics.

## Connections, commit failures, and error hygiene

The default factory uses libpq's standard PG* environment/service configuration
with a five-second connection timeout. Alternatively supply a callable returning
a fresh, idle Psycopg connection. The adapter owns that connection and closes it
after every read/write. It never connects during import or object construction.

Statement, row-lock wait, and idle-in-transaction timeouts are five seconds each.
These are per-operation safeguards, not an overall request deadline or connection
pool limit. Production deployment still needs capacity and network policy design.

Commit completes before a successful result can escape. On any unsuccessful
operation, rollback is attempted and close is independently attempted. Driver
errors are translated only after leaving their handlers, without retaining raw
diagnostics in exception context. Primary errors survive cleanup failures. An
otherwise successful operation with failed cleanup is also reported as an error.

Cleanup is explicit: Psycopg 3.3.9's connection context-manager implementation can
log raw rollback diagnostics, and a commit exception can bypass its final close.
The adapter does not use that path. It does not log DSNs, SQL parameter values,
metadata, or document bodies. External server/debug/traceback-local logging must
also be configured appropriately by operators; the adapter cannot sanitize a
separate database logging policy.

If commit succeeds but its acknowledgement is lost, the caller receives
`CatalogStorageError`; the outcome is ambiguous. There is no unbounded automatic
retry. A later service retry consults the persisted binding: an exact publication
retry returns the original ID/audit fields, and a withdrawal retry retains the
first committed withdrawal audit fields. It never restores a withdrawn revision.

## Explicit schema initialization

Configure libpq through trusted environment/service-file handling. No DSN or
password belongs in a command argument, example, or log. Initialization is an
explicit administrative action against the database configured by that operator:

```powershell
uv run --locked fourgoats-catalog-schema --schema fourgoats_publications
```

The command creates schema v1 transactionally. A transaction-scoped PostgreSQL
advisory lock serializes concurrent initializers for the same schema. Repeating
initialization accepts only the supported version; an existing schema without the
version table or with an incompatible version is rejected. Reads and ordinary
writes check the version and never create/migrate schemas. Values are bound
parameters, and schema/table names use `psycopg.sql.Identifier`; schema names have
an explicit ASCII length/character restriction to avoid identifier truncation.

Future migrations must advance the version deliberately. This is not a general
migration framework or protection against privileged administrators rewriting DDL.

## Disposable real-database verification

Default Docker command, pinned to **`postgres:17.11-bookworm`**:

```powershell
uv run --locked --no-sync python scripts/verify_postgres.py
```

If matching native PostgreSQL **17.11** binaries are installed:

```powershell
uv run --locked --no-sync python scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin'
```

The harness creates a new UUID-owned cluster/container, loopback port, generated
credentials, and a unique server ownership marker. It clears inherited libpq
configuration before connecting. Temporary passwords are passed by file/environment,
never command arguments. Tests refuse any server whose marker does not match.
Each test creates and removes only its own UUID-named schema.

Docker mode uses only newly named/labeled resources and verifies exact ownership
before removal, including recovery after an uncertain creation acknowledgement.
Native mode uses a new directory under the resolved workspace cache, starts/stops
only that data directory, and rejects a mismatching server binary version. Native
daemon command output is file-backed: inherited pipe handles on Windows must not
turn a process timeout into an unbounded EOF wait.

Readiness has a 30-second deadline; startup/restart/shutdown and the integration
subprocess have bounded timeouts. Readiness polling may wait briefly; concurrency
tests manufacture ordering with barriers/events, never sleeps. The harness runs
the shared publication suite plus real storage/concurrency checks, then restarts
the same instance with its data retained and compares complete records again.
Normal fsync, synchronous_commit, and full_page_writes must remain enabled.

The normal command runs the separate pure suite:

```powershell
uv run --locked --no-sync python scripts/run_tests.py
```

PostgreSQL tests are deliberately not collected by that pure command. The harness
invokes pytest with `--postgres`; no unavailable-database skips or fake replacement
are used. Direct PostgreSQL tests require the harness ownership marker. Missing
Docker/database access makes the explicit verification command fail clearly.

The shared contract asserts full artifact values after persistence, not Python
object identity. The original `is` assertion remains in a dedicated in-memory
test, preserving that adapter's previous coverage.

Restart tests demonstrate the tested instance retaining data across an orderly
restart. They do not establish backup, failover, power-loss, replication, upgrade,
or filesystem guarantees. Authentication, production secret management, pooling,
retrieval, embeddings, ingestion workers, and deployment remain outside Step 03C.

## Primary references consulted

- [Psycopg 3.3.9 transaction documentation](https://raw.githubusercontent.com/psycopg/psycopg/3.3.9/docs/basic/transactions.rst)
- [PostgreSQL 17 READ COMMITTED](https://www.postgresql.org/docs/17/transaction-iso.html)
- [PostgreSQL 17 character restrictions](https://www.postgresql.org/docs/17/datatype-character.html)
- [PostgreSQL 17 binary values](https://www.postgresql.org/docs/17/datatype-binary.html)
- [PostgreSQL 17 B-tree entry limits](https://www.postgresql.org/docs/17/btree.html)
