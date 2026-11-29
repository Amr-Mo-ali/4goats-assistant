"""Append-only chunk sets coordinated with the existing publication row transaction."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import cast

from psycopg import sql

from fourgoats_assistant.modules.knowledge._adapters._codecs import _json_bytes, identity_bytes
from fourgoats_assistant.modules.knowledge._adapters._database import Connection, Row
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge.contracts import (
    CHUNKER_ALGORITHM,
    CHUNKER_VERSION,
    CatalogStorageError,
    ChunkingConfig,
    ChunkReadBudget,
    ChunkSet,
    ChunkSetConflict,
    ChunkSetIneligible,
    ChunkSetNotFound,
    IngestionReceipt,
    PublicationError,
    PublicationRecord,
    RequestContext,
    RevisionIdentity,
    SourceChanged,
    SourceNotFound,
    evaluate_eligibility,
    normalize_publication_time,
    require_admissible,
    require_published,
)


class InvalidStoredChunkSet(CatalogStorageError):
    message = "stored chunk set is incomplete or inconsistent with its source"


class UnsupportedStoredChunker(CatalogStorageError):
    message = "stored chunker algorithm or version is unsupported"


def _manifest(proposed: ChunkSet) -> bytes:
    source, config = proposed.source, proposed.config
    return _json_bytes(
        [
            1,
            [
                source.revision_identity.document_id,
                source.revision_identity.revision,
                source.publication_id,
                source.artifact.metadata.model_dump(mode="json"),
                source.artifact.content_sha256,
                source.published_by,
                source.published_at.isoformat(),
                source.state.value,
            ],
            [
                config.algorithm,
                config.algorithm_version,
                config.max_characters,
                config.overlap_characters,
                config.configuration_id,
            ],
            proposed.expected_chunk_count,
            proposed.chunk_ids,
        ]
    )


def _chunk_rows(proposed: ChunkSet) -> tuple[Row, ...]:
    return tuple(
        (
            chunk.ordinal,
            chunk.start_byte,
            chunk.end_byte,
            chunk.chunk_id,
            chunk.text.encode("utf-8"),
        )
        for chunk in proposed.chunks
    )


@dataclass(frozen=True, slots=True)
class _StoredSet:
    header: Row
    chunks: tuple[Row, ...]


def _decode(
    stored: _StoredSet, source: PublicationRecord, *, budget: ChunkReadBudget | None = None
) -> IngestionReceipt:
    """Validate the complete deterministic output after releasing the publication lock."""
    try:
        ingestion_id, configuration_id, manifest, at = stored.header
        if not isinstance(manifest, bytes):
            raise ValueError("invalid manifest")
        decoded: object = json.loads(manifest)
        if not isinstance(decoded, list) or len(decoded) != 5:
            raise ValueError("invalid manifest")
        configuration: object = decoded[2]
        if not isinstance(configuration, list) or len(configuration) != 5:
            raise ValueError("invalid configuration")
        if configuration[:2] != [CHUNKER_ALGORITHM, CHUNKER_VERSION]:
            raise UnsupportedStoredChunker()
        config = ChunkingConfig(cast(int, configuration[2]), cast(int, configuration[3]))
        if budget is not None:
            length = len(source.artifact.content.decode("utf-8"))
            step = config.max_characters - config.overlap_characters
            windows = 1 + (max(0, length - config.max_characters) + step - 1) // step
            budget.reserve(window_characters=windows * min(length, config.max_characters))
        expected = ChunkSet(source, config)
        if (
            ingestion_id != expected.ingestion_id
            or configuration_id != config.configuration_id
            or manifest != _manifest(expected)
            or stored.chunks != _chunk_rows(expected)
        ):
            raise ValueError("inconsistent set")
        return IngestionReceipt(expected, cast(datetime, at))
    except (ValueError, TypeError, OverflowError, RecursionError, PublicationError):
        pass
    # JSON and validation exceptions can retain raw payloads; do not chain them.
    raise InvalidStoredChunkSet()


class PostgresChunkSetCatalog:
    """Use the publication adapter's owned connections and sanitized commit boundary.

    Finalizers, guarded readers and withdrawals lock the same publication row.
    No chunking or deterministic-output reconstruction runs under that row lock.
    """

    def __init__(self, publications: PostgresPublicationCatalog) -> None:
        self.publications = publications
        self._sets = sql.Identifier(publications.schema, "chunk_sets")
        self._chunks = sql.Identifier(publications.schema, "document_chunks")

    def get_source(self, identity: RevisionIdentity) -> PublicationRecord | None:
        return self.publications.get(identity)

    def _reserve_source(
        self, connection: Connection, identity: RevisionIdentity, budget: ChunkReadBudget
    ) -> None:
        key = hashlib.sha256(identity_bytes(identity)).digest()
        row = connection.execute(
            sql.SQL(
                "SELECT octet_length(content), octet_length(identity)+octet_length(metadata)"
                "+octet_length(publication_id)+octet_length(published_by)"
                "+coalesce(octet_length(withdrawn_by),0) FROM {} "
                "WHERE revision_key=%s FOR UPDATE"
            ).format(sql.Identifier(self.publications.schema, "publications")),
            (key,),
        ).fetchone()
        if row is None:
            raise SourceNotFound()
        budget.reserve(source_bytes=cast(int, row[0]), record_bytes=cast(int, row[1]))

    def _reserve_set(
        self,
        connection: Connection,
        identity: RevisionIdentity,
        configuration_id: str,
        budget: ChunkReadBudget,
    ) -> None:
        key = hashlib.sha256(identity_bytes(identity)).digest()
        row = connection.execute(
            sql.SQL(
                "SELECT ingestion_id, octet_length(manifest) FROM {} "
                "WHERE revision_key=%s AND configuration_id=%s"
            ).format(self._sets),
            (key, configuration_id),
        ).fetchone()
        if row is None:
            return
        budget.reserve(record_bytes=cast(int, row[1]))
        sizes = connection.execute(
            sql.SQL(
                "SELECT count(*), coalesce(sum(size),0) FROM "
                "(SELECT octet_length(text) AS size FROM {} WHERE ingestion_id=%s "
                "ORDER BY ordinal LIMIT %s) AS bounded"
            ).format(self._chunks),
            (row[0], budget.max_chunks - budget.chunks + 1),
        ).fetchone()
        assert sizes is not None
        budget.reserve(chunks=cast(int, sizes[0]), text_bytes=int(cast(int, sizes[1])))

    def _load(
        self, connection: Connection, identity: RevisionIdentity, configuration_id: str
    ) -> _StoredSet | None:
        key = hashlib.sha256(identity_bytes(identity)).digest()
        row = connection.execute(
            sql.SQL(
                "SELECT ingestion_id, configuration_id, manifest, ingested_at FROM {} "
                "WHERE revision_key=%s AND configuration_id=%s"
            ).format(self._sets),
            (key, configuration_id),
        ).fetchone()
        if row is None:
            return None
        chunks = connection.execute(
            sql.SQL(
                "SELECT ordinal, start_byte, end_byte, chunk_id, text FROM {} "
                "WHERE ingestion_id=%s ORDER BY ordinal"
            ).format(self._chunks),
            (row[0],),
        ).fetchall()
        return _StoredSet(row, tuple(chunks))

    def finalize(self, proposed: ChunkSet, *, now: datetime) -> IngestionReceipt:
        instant = normalize_publication_time(now)
        # Prepare all source/configuration encodings and chunk text before acquiring locks.
        manifest, rows = _manifest(proposed), _chunk_rows(proposed)
        identity = proposed.source.revision_identity
        key = hashlib.sha256(identity_bytes(identity)).digest()

        def write(connection: Connection) -> _StoredSet:
            self.publications._check_version(connection)
            current = require_admissible(self.publications._read(connection, identity, lock=True))
            if current != proposed.source:
                raise SourceChanged()
            existing = self._load(connection, identity, proposed.config.configuration_id)
            if existing is not None:
                return existing
            connection.execute(
                sql.SQL("INSERT INTO {} VALUES (%s, %s, %s, %s, %s)").format(self._sets),
                (proposed.ingestion_id, key, proposed.config.configuration_id, manifest, instant),
            )
            with connection.cursor() as cursor:
                cursor.executemany(
                    sql.SQL("INSERT INTO {} VALUES (%s, %s, %s, %s, %s, %s)").format(self._chunks),
                    [(proposed.ingestion_id, *row) for row in rows],
                )
            return _StoredSet(
                (proposed.ingestion_id, proposed.config.configuration_id, manifest, instant), rows
            )

        stored = self.publications._run(write)
        if (
            stored.header[:3] != (proposed.ingestion_id, proposed.config.configuration_id, manifest)
            or stored.chunks != rows
        ):
            raise ChunkSetConflict()
        # Commit has completed; return the original audit time on an exact retry.
        return _decode(stored, proposed.source)

    def read_eligible_chunk_set(
        self,
        identity: RevisionIdentity,
        configuration_id: str,
        context: RequestContext,
        *,
        now: datetime,
        budget: ChunkReadBudget | None = None,
    ) -> IngestionReceipt:
        instant = normalize_publication_time(now)

        def read(connection: Connection) -> tuple[_StoredSet, PublicationRecord]:
            self.publications._check_version(connection)
            if budget is not None:
                self._reserve_source(connection, identity, budget)
            source = require_published(self.publications._read(connection, identity, lock=True))
            decision = evaluate_eligibility(source.artifact.metadata, context, now=instant)
            if not decision.eligible:
                raise ChunkSetIneligible(decision.reason)
            if budget is not None:
                self._reserve_set(connection, identity, configuration_id, budget)
            stored = self._load(connection, identity, configuration_id)
            if stored is None:
                raise ChunkSetNotFound()
            return stored, source

        stored, source = self.publications._run(read)
        return _decode(stored, source, budget=budget)
