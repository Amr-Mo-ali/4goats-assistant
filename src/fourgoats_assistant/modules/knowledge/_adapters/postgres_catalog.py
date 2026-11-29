"""Explicit PostgreSQL storage for the publication protocol; no business rules or import I/O."""

import hashlib
import re

import psycopg
from psycopg import sql

from fourgoats_assistant.modules.knowledge._adapters._codecs import _json_bytes as _json_bytes
from fourgoats_assistant.modules.knowledge._adapters._codecs import _record_values as _record_values
from fourgoats_assistant.modules.knowledge._adapters._codecs import _rehydrate as _rehydrate
from fourgoats_assistant.modules.knowledge._adapters._codecs import _text as _text
from fourgoats_assistant.modules.knowledge._adapters._codecs import identity_bytes as identity_bytes
from fourgoats_assistant.modules.knowledge._adapters._database import Connection as Connection
from fourgoats_assistant.modules.knowledge._adapters._database import (
    ConnectionFactory as ConnectionFactory,
)
from fourgoats_assistant.modules.knowledge._adapters._database import Row as Row
from fourgoats_assistant.modules.knowledge._adapters._database import T as T
from fourgoats_assistant.modules.knowledge._adapters._database import (
    connect_from_env as connect_from_env,
)
from fourgoats_assistant.modules.knowledge._adapters._transactions import PostgresTransactions
from fourgoats_assistant.modules.knowledge.contracts import (
    CatalogIdentityCollision as CatalogIdentityCollision,
)
from fourgoats_assistant.modules.knowledge.contracts import CatalogSchemaError as CatalogSchemaError
from fourgoats_assistant.modules.knowledge.contracts import (
    CatalogStorageError as CatalogStorageError,
)
from fourgoats_assistant.modules.knowledge.contracts import (
    InvalidPublicationRecord,
    PublicationRecord,
    RevisionIdentity,
)
from fourgoats_assistant.modules.knowledge.contracts import (
    InvalidStoredPublication as InvalidStoredPublication,
)

SCHEMA_VERSION = 2


class PostgresPublicationCatalog(PostgresTransactions):
    """Own one fresh connection/transaction per operation, bounded by server timeouts.

    Factories must return a new, idle connection. The adapter commits/rolls back and
    closes it, including reads. There is no pool, hidden retry, or Python write lock.
    """

    def __init__(
        self,
        connect: ConnectionFactory = connect_from_env,
        *,
        schema: str = "fourgoats_publications",
    ) -> None:
        if re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", schema) is None:
            raise CatalogSchemaError()
        self._connect = connect
        self.schema = schema
        self._table = sql.Identifier(schema, "publications")
        self._version_table = sql.Identifier(schema, "schema_version")

    def _check_version(self, connection: Connection) -> None:
        try:
            row = connection.execute(
                sql.SQL("SELECT version FROM {} WHERE singleton").format(self._version_table)
            ).fetchone()
        except (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn):
            row = None
        if row != (SCHEMA_VERSION,):
            raise CatalogSchemaError()

    def _read(
        self, connection: Connection, identity: RevisionIdentity, *, lock: bool = False
    ) -> PublicationRecord | None:
        encoded = identity_bytes(identity)
        query = sql.SQL(
            "SELECT identity, metadata, content, content_sha256, publication_id, published_by, "
            "published_at, state, withdrawn_by, withdrawn_at FROM {} WHERE revision_key = %s"
        ).format(self._table)
        if lock:
            query += sql.SQL(" FOR UPDATE")
        row = connection.execute(query, (hashlib.sha256(encoded).digest(),)).fetchone()
        if row is None:
            return None
        if row[0] != encoded:
            raise CatalogIdentityCollision()
        return _rehydrate(row[1:], identity)

    def get(self, identity: RevisionIdentity) -> PublicationRecord | None:
        def read(connection: Connection) -> PublicationRecord | None:
            self._check_version(connection)
            return self._read(connection, identity)

        return self._run(read)

    def compare_exchange(
        self,
        identity: RevisionIdentity,
        expected: PublicationRecord | None,
        replacement: PublicationRecord,
    ) -> bool:
        if replacement.revision_identity != identity:
            raise InvalidPublicationRecord()

        def exchange(connection: Connection) -> bool:
            self._check_version(connection)
            encoded = identity_bytes(identity)
            key = hashlib.sha256(encoded).digest()
            values = _record_values(replacement)
            if expected is None:
                inserted = connection.execute(
                    sql.SQL(
                        "INSERT INTO {} (revision_key, identity, metadata, content, "
                        "content_sha256, publication_id, published_by, published_at, "
                        "state, withdrawn_by, withdrawn_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (revision_key) DO NOTHING RETURNING revision_key"
                    ).format(self._table),
                    (key, encoded, *values),
                ).fetchone()
                if inserted is not None:
                    return True
                # Separate READ COMMITTED statement sees a concurrent insert's committed row.
                self._read(connection, identity)
                return False
            stored = self._read(connection, identity, lock=True)
            if stored != expected:
                return False
            connection.execute(
                sql.SQL(
                    "UPDATE {} SET metadata=%s, content=%s, content_sha256=%s, publication_id=%s, "
                    "published_by=%s, published_at=%s, state=%s, withdrawn_by=%s, withdrawn_at=%s "
                    "WHERE revision_key=%s"
                ).format(self._table),
                (*values, key),
            )
            return True

        return self._run(exchange)
