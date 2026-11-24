"""Explicit PostgreSQL storage for the publication protocol; no business rules or import I/O."""

import hashlib
import json
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import TypeVar, cast

import psycopg
from psycopg import IsolationLevel, sql

from fourgoats_assistant.document_artifact import build_document_artifact
from fourgoats_assistant.document_metadata import DocumentMetadata
from fourgoats_assistant.publication import (
    InvalidPublicationRecord,
    PublicationError,
    PublicationRecord,
    PublicationState,
    RevisionIdentity,
)

Row = tuple[object, ...]
Connection = psycopg.Connection[Row]
ConnectionFactory = Callable[[], Connection]
T = TypeVar("T")
SCHEMA_VERSION = 1


class CatalogStorageError(Exception):
    message = "publication storage operation failed; its commit outcome may be unknown"

    def __init__(self) -> None:
        super().__init__(self.message)


class CatalogSchemaError(CatalogStorageError):
    message = "publication catalog schema is missing or incompatible; initialize it explicitly"


class InvalidStoredPublication(CatalogStorageError):
    message = "stored publication is invalid or its content digest does not match"


class CatalogIdentityCollision(CatalogStorageError):
    message = "catalog identity locator collision; no identity substitution is permitted"


def connect_from_env() -> Connection:
    """Read libpq's standard PG* environment/service configuration, never log it."""
    return cast(Connection, psycopg.connect(connect_timeout=5))


def _json_bytes(value: object) -> bytes:
    # ASCII JSON escapes preserve NUL and surrogate code points unsupported by PG text/JSONB.
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def identity_bytes(identity: RevisionIdentity) -> bytes:
    return _json_bytes([identity.document_id, identity.revision])


def _text(value: object) -> str:
    if not isinstance(value, bytes):
        raise ValueError("invalid encoded text")
    decoded: object = json.loads(value)
    if not isinstance(decoded, str):
        raise ValueError("invalid encoded text")
    return decoded


def _record_values(record: PublicationRecord) -> Row:
    return (
        _json_bytes(record.artifact.metadata.model_dump(mode="json")),
        record.artifact.content,
        record.artifact.content_sha256,
        _json_bytes(record.publication_id),
        _json_bytes(record.published_by),
        record.published_at,
        record.state.value,
        None if record.withdrawn_by is None else _json_bytes(record.withdrawn_by),
        record.withdrawn_at,
    )


def _rehydrate(row: Row, identity: RevisionIdentity) -> PublicationRecord:
    try:
        metadata_raw, content, digest, publication_id, actor, at, state, by, until = row
        if not isinstance(metadata_raw, bytes) or type(content) is not bytes:
            raise ValueError("invalid binary fields")
        if not isinstance(digest, str) or not isinstance(state, str):
            raise ValueError("invalid stored state")
        metadata = DocumentMetadata.model_validate(json.loads(metadata_raw))
        artifact = build_document_artifact(
            metadata, content, expected_sha256=digest, max_content_bytes=max(1, len(content))
        )
        record = PublicationRecord(
            _text(publication_id),
            artifact,
            _text(actor),
            cast(datetime, at),
            PublicationState(state),
            None if by is None else _text(by),
            cast(datetime | None, until),
        )
        if record.revision_identity != identity:
            raise ValueError("stored metadata identity mismatch")
        return record
    except (ValueError, TypeError, OverflowError, PublicationError):
        pass
    # Never retain a validation error with rejected content or a structured input payload.
    raise InvalidStoredPublication()


class PostgresPublicationCatalog:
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

    def _run(self, operation: Callable[[Connection], T]) -> T:
        try:
            with self._owned_connection() as connection:
                connection.autocommit = False
                connection.isolation_level = IsolationLevel.READ_COMMITTED
                connection.execute("SET LOCAL TIME ZONE 'UTC'")
                connection.execute("SET LOCAL statement_timeout = '5s'")
                connection.execute("SET LOCAL lock_timeout = '5s'")
                connection.execute("SET LOCAL idle_in_transaction_session_timeout = '5s'")
                return operation(connection)
        except psycopg.Error:
            pass
        # Exit commits before returning. Driver exceptions never escape this boundary.
        raise CatalogStorageError()

    @contextmanager
    def _owned_connection(self) -> Iterator[Connection]:
        connection = self._connect()
        committed = False
        cleanup_failed = False
        try:
            yield connection
            connection.commit()
            committed = True
        finally:
            if not committed:
                try:
                    connection.rollback()
                except psycopg.Error:
                    cleanup_failed = True
            try:
                connection.close()
            except psycopg.Error:
                cleanup_failed = True
        # A primary exception propagates after cleanup; a cleanup-only failure is also an error.
        if cleanup_failed:
            raise CatalogStorageError()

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
