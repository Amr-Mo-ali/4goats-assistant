import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from psycopg import sql

from fourgoats_assistant.modules.knowledge._adapters._codecs import _json_bytes
from fourgoats_assistant.modules.knowledge._adapters._database import Connection
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import (
    InvalidStoredChunkSet,
    PostgresChunkSetCatalog,
    UnsupportedStoredChunker,
)
from fourgoats_assistant.modules.knowledge.api import ChunkIngestionService, PublicationService
from fourgoats_assistant.modules.knowledge.contracts import (
    CatalogStorageError,
    ChunkingConfig,
    ChunkSet,
    ChunkSetConflict,
    ChunkSetIneligible,
    ChunkSetNotFound,
    DocumentMetadata,
    EligibilityReason,
    Platform,
    PublicationAuthorization,
    PublicationRecord,
    RequestContext,
    RevisionIdentity,
    SourceChanged,
    SourceNotAdmissible,
    SourceNotFound,
    SourceUnavailable,
    build_document_artifact,
    chunk_document,
)
from tests.postgres.test_storage import CommitAcknowledgementLost, CommitRejected

NOW = datetime(2026, 6, 1, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)
AUTH = PublicationAuthorization(frozenset({"publisher"}), frozenset({"withdrawer"}))
CONTEXT = RequestContext(platform=Platform.ANDROID)
CONFIG = ChunkingConfig(7, 2)


def publish(catalog: PostgresPublicationCatalog, metadata: DocumentMetadata) -> PublicationRecord:
    artifact = build_document_artifact(
        metadata, "نص عربي e\u0301🙂\r\nsynthetic\x00 more text".encode()
    )
    return PublicationService(catalog, AUTH).publish(artifact, actor="publisher", now=NOW)


def ingestion(catalog: PostgresPublicationCatalog) -> ChunkIngestionService:
    return ChunkIngestionService(PostgresChunkSetCatalog(catalog))


def counts(catalog: PostgresPublicationCatalog) -> tuple[int, int]:
    def read(connection: Connection) -> tuple[int, int]:
        result = []
        for table in ("chunk_sets", "document_chunks"):
            row = connection.execute(
                sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(catalog.schema, table))
            ).fetchone()
            assert row is not None and isinstance(row[0], int)
            result.append(row[0])
        return result[0], result[1]

    return catalog._run(read)


def test_authoritative_ingestion_retry_coexistence_and_recreation(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    # Values accepted by publication storage remain accepted by chunk storage.
    metadata = DocumentMetadata.model_validate(
        metadata.model_dump()
        | {"document_id": "id\x00" + "x" * 10000, "source_ref": "synthetic:\x00opaque"}
    )
    source = publish(pg_catalog, metadata)
    source = replace(source, publication_id="synthetic\x00\ud800", published_by="actor\udfff")
    original = pg_catalog.get(source.revision_identity)
    assert pg_catalog.compare_exchange(source.revision_identity, original, source)
    service = ingestion(pg_catalog)
    first = service.ingest(source.revision_identity, CONFIG, now=NOW)
    assert first.chunk_set.source == source
    assert first.chunk_set.chunks == chunk_document(source.artifact, CONFIG)

    def versions(connection: Connection) -> tuple[object, ...]:
        return tuple(
            connection.execute(
                sql.SQL("SELECT xmin::text FROM {} ORDER BY 1").format(
                    sql.Identifier(pg_catalog.schema, table)
                )
            ).fetchall()
            for table in ("chunk_sets", "document_chunks")
        )

    before = pg_catalog._run(versions)
    recreated = ingestion(PostgresPublicationCatalog(schema=pg_catalog.schema))
    assert recreated.ingest(source.revision_identity, CONFIG, now=LATER) == first
    assert pg_catalog._run(versions) == before
    other = recreated.ingest(source.revision_identity, ChunkingConfig(12, 0), now=LATER)
    assert other.chunk_set.ingestion_id != first.chunk_set.ingestion_id
    assert counts(pg_catalog)[0] == 2
    for receipt in (first, other):
        read = recreated.read_eligible_chunk_set(
            source.revision_identity, receipt.chunk_set.config.configuration_id, CONTEXT, now=LATER
        )
        assert read == receipt
        for chunk in read.chunk_set.chunks:
            assert source.artifact.content[chunk.start_byte : chunk.end_byte].decode() == chunk.text
    assert pg_catalog.get(source.revision_identity) == source


def test_unknown_withdrawn_and_missing_sets_are_distinct(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    service = ingestion(pg_catalog)
    missing = RevisionIdentity("synthetic-missing", "rev")
    with pytest.raises(SourceNotFound):
        service.ingest(missing, CONFIG, now=NOW)
    with pytest.raises(SourceNotFound):
        service.read_eligible_chunk_set(missing, CONFIG.configuration_id, CONTEXT, now=NOW)
    source = publish(pg_catalog, metadata)
    with pytest.raises(ChunkSetNotFound):
        service.read_eligible_chunk_set(
            source.revision_identity, CONFIG.configuration_id, CONTEXT, now=NOW
        )
    service.ingest(source.revision_identity, CONFIG, now=NOW)
    before = counts(pg_catalog)
    withdrawn = PublicationService(pg_catalog, AUTH).withdraw(
        metadata.document_id, metadata.revision, actor="withdrawer", now=LATER
    )
    operations: tuple[Callable[[], object], ...] = (
        lambda: service.ingest(source.revision_identity, CONFIG, now=LATER),
        lambda: service.read_eligible_chunk_set(
            source.revision_identity, CONFIG.configuration_id, CONTEXT, now=LATER
        ),
    )
    for operation in operations:
        with pytest.raises(SourceUnavailable):
            operation()
    assert counts(pg_catalog) == before and before[1] > 0
    assert pg_catalog.get(source.revision_identity) == withdrawn


@pytest.mark.parametrize("change", [{"visibility": "internal"}, {"status": "draft"}])
def test_inadmissible_authoritative_rows_are_rejected(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata, change: dict[str, object]
) -> None:
    bad = DocumentMetadata.model_validate(metadata.model_dump() | change)
    source = PublicationRecord(
        "synthetic", build_document_artifact(bad, b"synthetic"), "publisher", NOW
    )
    # Raw catalog is trusted storage, not the public-admission service.
    assert pg_catalog.compare_exchange(source.revision_identity, None, source)
    with pytest.raises(SourceNotAdmissible):
        ingestion(pg_catalog).ingest(source.revision_identity, CONFIG, now=NOW)
    assert counts(pg_catalog) == (0, 0)


def test_future_ingestion_and_request_eligibility_boundaries(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    specific = DocumentMetadata.model_validate(
        metadata.model_dump()
        | {
            "effective_from": LATER,
            "effective_until": LATER + timedelta(hours=1),
            "applicability": {
                "kind": "specific_releases",
                "releases": [{"platform": "android", "version": "demo-1"}],
            },
        }
    )
    source = publish(pg_catalog, specific)
    service = ingestion(pg_catalog)
    first = service.ingest(source.revision_identity, CONFIG, now=NOW)
    matching = RequestContext(platform=Platform.ANDROID, version="demo-1")
    assert (
        service.read_eligible_chunk_set(
            source.revision_identity, CONFIG.configuration_id, matching, now=LATER
        )
        == first
    )
    for context, at, reason in [
        (matching, NOW, EligibilityReason.NOT_YET_EFFECTIVE),
        (matching, LATER + timedelta(hours=1), EligibilityReason.EXPIRED),
        (RequestContext(), LATER, EligibilityReason.PLATFORM_UNKNOWN),
        (
            RequestContext(platform=Platform.IOS, version="demo-1"),
            LATER,
            EligibilityReason.PLATFORM_MISMATCH,
        ),
        (CONTEXT, LATER, EligibilityReason.VERSION_UNKNOWN),
        (
            RequestContext(platform=Platform.ANDROID, version="demo-2"),
            LATER,
            EligibilityReason.VERSION_MISMATCH,
        ),
    ]:
        with pytest.raises(ChunkSetIneligible) as error:
            service.read_eligible_chunk_set(
                source.revision_identity, CONFIG.configuration_id, context, now=at
            )
        assert error.value.reason is reason


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"visibility": "internal"}, EligibilityReason.NOT_PUBLIC),
        ({"status": "draft"}, EligibilityReason.NOT_APPROVED),
    ],
)
def test_reads_check_current_metadata(
    pg_catalog: PostgresPublicationCatalog,
    metadata: DocumentMetadata,
    change: dict[str, object],
    reason: EligibilityReason,
) -> None:
    source = publish(pg_catalog, metadata)
    service = ingestion(pg_catalog)
    service.ingest(source.revision_identity, CONFIG, now=NOW)
    changed = replace(
        source,
        artifact=build_document_artifact(
            DocumentMetadata.model_validate(metadata.model_dump() | change), source.artifact.content
        ),
    )
    assert pg_catalog.compare_exchange(source.revision_identity, source, changed)
    with pytest.raises(ChunkSetIneligible) as error:
        service.read_eligible_chunk_set(
            source.revision_identity, CONFIG.configuration_id, CONTEXT, now=NOW
        )
    assert error.value.reason is reason


@pytest.mark.parametrize("change", ["metadata", "content", "publication", "audit"])
def test_full_snapshot_fence_rejects_changed_source(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata, change: str
) -> None:
    source = publish(pg_catalog, metadata)
    proposal = ChunkSet(source, CONFIG)
    changed = replace(source, published_by="other")
    if change == "metadata":
        data = DocumentMetadata.model_validate(metadata.model_dump() | {"owner": "other"})
        changed = replace(source, artifact=build_document_artifact(data, source.artifact.content))
    elif change == "content":
        changed = replace(source, artifact=build_document_artifact(metadata, b"changed"))
    elif change == "publication":
        changed = replace(source, publication_id="other")
    assert pg_catalog.compare_exchange(source.revision_identity, source, changed)
    with pytest.raises(SourceChanged):
        PostgresChunkSetCatalog(pg_catalog).finalize(proposal, now=NOW)
    assert counts(pg_catalog) == (0, 0)
    assert pg_catalog.get(source.revision_identity) == changed


def test_conflicting_result_never_overwrites_same_ingestion_identity(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    source = publish(pg_catalog, metadata)
    service = ingestion(pg_catalog)
    receipt = service.ingest(source.revision_identity, CONFIG, now=NOW)
    changed_metadata = DocumentMetadata.model_validate(metadata.model_dump() | {"title": "other"})
    changed = replace(
        source, artifact=build_document_artifact(changed_metadata, source.artifact.content)
    )
    assert pg_catalog.compare_exchange(source.revision_identity, source, changed)
    assert ChunkSet(changed, CONFIG).ingestion_id == receipt.chunk_set.ingestion_id
    store = PostgresChunkSetCatalog(pg_catalog)
    before = pg_catalog._run(
        lambda connection: store._load(
            connection, source.revision_identity, CONFIG.configuration_id
        )
    )
    with pytest.raises(ChunkSetConflict):
        service.ingest(source.revision_identity, CONFIG, now=LATER)
    assert (
        pg_catalog._run(
            lambda connection: store._load(
                connection, source.revision_identity, CONFIG.configuration_id
            )
        )
        == before
    )
    with pytest.raises(InvalidStoredChunkSet):
        service.read_eligible_chunk_set(
            source.revision_identity, CONFIG.configuration_id, CONTEXT, now=NOW
        )


def test_failure_during_chunk_insertion_rolls_back_manifest_and_all_chunks(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    source = publish(pg_catalog, metadata)

    def reject_second(connection: Connection) -> None:
        connection.execute(
            sql.SQL("ALTER TABLE {} ADD CHECK (ordinal < 1) NOT VALID").format(
                sql.Identifier(pg_catalog.schema, "document_chunks")
            )
        )

    pg_catalog._run(reject_second)
    with pytest.raises(CatalogStorageError) as error:
        ingestion(pg_catalog).ingest(source.revision_identity, CONFIG, now=NOW)
    assert error.value.__context__ is None
    assert counts(pg_catalog) == (0, 0)
    assert pg_catalog.get(source.revision_identity) == source


@pytest.mark.parametrize("lost_ack", [False, True])
def test_ingestion_commit_failure_and_safe_retry(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata, lost_ack: bool
) -> None:
    source = publish(pg_catalog, metadata)
    connection_class = CommitAcknowledgementLost if lost_ack else CommitRejected
    connections: list[Connection] = []

    def connect() -> Connection:
        connection = connection_class.connect(connect_timeout=5)
        connections.append(connection)
        return connection

    faulty = PostgresChunkSetCatalog(PostgresPublicationCatalog(connect, schema=pg_catalog.schema))
    with pytest.raises(CatalogStorageError) as error:
        faulty.finalize(ChunkSet(source, CONFIG), now=NOW)
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert all(connection.closed for connection in connections)
    assert counts(pg_catalog)[0] == (1 if lost_ack else 0)
    receipt = ingestion(pg_catalog).ingest(source.revision_identity, CONFIG, now=LATER)
    assert receipt.ingested_at == (NOW if lost_ack else LATER)
    assert counts(pg_catalog) == (1, receipt.chunk_set.expected_chunk_count)


@pytest.mark.parametrize(
    "corruption", ["missing", "text", "offset", "id", "manifest", "version", "deep_json"]
)
def test_real_rehydration_fails_closed_on_corruption(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata, corruption: str
) -> None:
    source = publish(pg_catalog, metadata)
    service = ingestion(pg_catalog)
    receipt = service.ingest(source.revision_identity, CONFIG, now=NOW)

    def corrupt(connection: Connection) -> None:
        chunks = sql.Identifier(pg_catalog.schema, "document_chunks")
        sets = sql.Identifier(pg_catalog.schema, "chunk_sets")
        if corruption == "missing":
            connection.execute(sql.SQL("DELETE FROM {} WHERE ordinal=0").format(chunks))
        elif corruption in {"text", "offset", "id"}:
            column, value = {
                "text": ("text", b"SYNTHETIC_PRIVATE_BODY"),
                "offset": ("start_byte", 1),
                "id": ("chunk_id", "0" * 64),
            }[corruption]
            connection.execute(
                sql.SQL("UPDATE {} SET {}=%s WHERE ordinal=0").format(
                    chunks, sql.Identifier(column)
                ),
                (value,),
            )
        elif corruption == "deep_json":
            payload = b"[" * 10000 + b'"SYNTHETIC_PRIVATE_BODY"' + b"]" * 10000
            connection.execute(sql.SQL("UPDATE {} SET manifest=%s").format(sets), (payload,))
        else:
            row = connection.execute(sql.SQL("SELECT manifest FROM {}").format(sets)).fetchone()
            assert row is not None and isinstance(row[0], bytes)
            manifest = json.loads(row[0])
            if corruption == "version":
                manifest[2][1] = "unsupported"
            else:
                manifest[3] += 1
            connection.execute(
                sql.SQL("UPDATE {} SET manifest=%s").format(sets), (_json_bytes(manifest),)
            )

    pg_catalog._run(corrupt)
    expected = UnsupportedStoredChunker if corruption == "version" else InvalidStoredChunkSet
    with pytest.raises(expected) as error:
        service.read_eligible_chunk_set(
            source.revision_identity, CONFIG.configuration_id, CONTEXT, now=NOW
        )
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert "SYNTHETIC_PRIVATE_BODY" not in repr(error.value)
    assert not vars(error.value) and not hasattr(error.value, "errors")
    assert pg_catalog.get(source.revision_identity) == receipt.chunk_set.source
