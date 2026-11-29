import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.schema import initialize_schema
from fourgoats_assistant.modules.knowledge.api import PublicationService
from fourgoats_assistant.modules.knowledge.contracts import (
    CatalogSchemaError,
    CatalogStorageError,
    DocumentMetadata,
    InvalidStoredPublication,
    PublicationAuthorization,
    PublicationRecord,
    PublicationState,
    build_document_artifact,
)
from tests.postgres_support import require_owned_database


@pytest.fixture
def record(metadata: DocumentMetadata) -> PublicationRecord:
    return PublicationRecord(
        "test-publication",
        build_document_artifact(metadata, "نص اصطناعي\x00".encode()),
        "test-publisher",
        datetime(2026, 6, 1, tzinfo=UTC),
    )


def test_real_binary_round_trip_and_service_recreation(
    pg_catalog: PostgresPublicationCatalog, record: PublicationRecord
) -> None:
    assert pg_catalog.compare_exchange(record.revision_identity, None, record)
    recreated = PostgresPublicationCatalog(schema=pg_catalog.schema)
    assert recreated.get(record.revision_identity) == record
    metadata = DocumentMetadata.model_validate(
        record.artifact.metadata.model_dump()
        | {"document_id": "id\x00" + "x" * 10000, "revision": "rev\x00", "title": "عنوان\x00"}
    )
    content = b"x" * (1024 * 1024 + 1)
    unusual = replace(
        record,
        artifact=build_document_artifact(metadata, content, max_content_bytes=len(content)),
        publication_id="pub\x00\ud800",
        published_by="actor\x00\udfff",
    )
    assert recreated.compare_exchange(unusual.revision_identity, None, unusual)
    assert (
        PostgresPublicationCatalog(schema=pg_catalog.schema).get(unusual.revision_identity)
        == unusual
    )


def test_compare_exchange_checks_complete_record_not_only_id_or_digest(
    pg_catalog: PostgresPublicationCatalog, record: PublicationRecord
) -> None:
    assert pg_catalog.compare_exchange(record.revision_identity, None, record)
    wrong_audit = replace(record, published_by="other-publisher")
    wrong_metadata = DocumentMetadata.model_validate(
        record.artifact.metadata.model_dump() | {"title": "changed"}
    )
    wrong_artifact = replace(
        record, artifact=build_document_artifact(wrong_metadata, record.artifact.content)
    )
    for expected in (wrong_audit, wrong_artifact):
        assert not pg_catalog.compare_exchange(record.revision_identity, expected, record)
        assert pg_catalog.get(record.revision_identity) == record


def test_schema_initialization_is_explicit_repeatable_and_versioned(
    pg_catalog: PostgresPublicationCatalog, record: PublicationRecord
) -> None:
    initialize_schema(pg_catalog)
    assert pg_catalog.compare_exchange(record.revision_identity, None, record)
    initialize_schema(pg_catalog)
    assert pg_catalog.get(record.revision_identity) == record
    command_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "fourgoats_assistant.postgres_schema",
            "--schema",
            pg_catalog.schema,
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert command_result.returncode == 0
    assert command_result.stdout.strip() == "Publication catalog schema v2 is ready."

    def incompatible(connection: psycopg.Connection[tuple[object, ...]]) -> None:
        connection.execute(
            sql.SQL("UPDATE {} SET version=3").format(
                sql.Identifier(pg_catalog.schema, "schema_version")
            )
        )

    pg_catalog._run(incompatible)
    commands: tuple[Callable[[], object], ...] = (
        lambda: initialize_schema(pg_catalog),
        lambda: pg_catalog.get(record.revision_identity),
    )
    for command in commands:
        with pytest.raises(CatalogSchemaError) as error:
            command()
        assert error.value.__context__ is None


def test_reads_do_not_create_missing_schema(record: PublicationRecord) -> None:
    require_owned_database()
    catalog = PostgresPublicationCatalog(schema="fg03c_absent_" + uuid4().hex)
    with pytest.raises(CatalogSchemaError):
        catalog.get(record.revision_identity)

    def absent(connection: psycopg.Connection[tuple[object, ...]]) -> bool:
        return connection.execute(
            "SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname=%s)", (catalog.schema,)
        ).fetchone() == (False,)

    assert catalog._run(absent)


@pytest.mark.parametrize(
    "column,payload", [("metadata", b'{"body":"SYNTHETIC_SECRET"}'), ("published_by", b'""')]
)
def test_invalid_stored_data_has_sanitized_error(
    pg_catalog: PostgresPublicationCatalog, record: PublicationRecord, column: str, payload: bytes
) -> None:
    assert pg_catalog.compare_exchange(record.revision_identity, None, record)

    def corrupt(connection: psycopg.Connection[tuple[object, ...]]) -> None:
        connection.execute(
            sql.SQL("UPDATE {} SET {}=%s").format(
                sql.Identifier(pg_catalog.schema, "publications"), sql.Identifier(column)
            ),
            (payload,),
        )

    pg_catalog._run(corrupt)
    with pytest.raises(InvalidStoredPublication) as error:
        pg_catalog.get(record.revision_identity)
    assert error.value.__context__ is None and not vars(error.value)
    assert "SYNTHETIC_SECRET" not in repr(error.value.args)


def test_digest_corruption_is_rejected_even_if_database_constraint_was_removed(
    pg_catalog: PostgresPublicationCatalog, record: PublicationRecord
) -> None:
    assert pg_catalog.compare_exchange(record.revision_identity, None, record)

    def corrupt(connection: psycopg.Connection[tuple[object, ...]]) -> None:
        # Test-owned table only: discover the digest constraint, never change product schema.
        rows = connection.execute(
            "SELECT conname FROM pg_constraint WHERE conrelid=%s::regclass "
            "AND pg_get_constraintdef(oid) LIKE '%%sha256(content)%%'",
            (sql.Identifier(pg_catalog.schema, "publications").as_string(connection),),
        ).fetchall()
        assert len(rows) == 1
        name = rows[0][0]
        assert isinstance(name, str)
        connection.execute(
            sql.SQL("ALTER TABLE {} DROP CONSTRAINT {}").format(
                sql.Identifier(pg_catalog.schema, "publications"), sql.Identifier(name)
            )
        )
        connection.execute(
            sql.SQL("UPDATE {} SET content_sha256=%s").format(
                sql.Identifier(pg_catalog.schema, "publications")
            ),
            ("0" * 64,),
        )

    pg_catalog._run(corrupt)
    with pytest.raises(InvalidStoredPublication):
        pg_catalog.get(record.revision_identity)


class CommitRejected(psycopg.Connection[tuple[object, ...]]):
    def commit(self) -> None:
        raise psycopg.OperationalError("SYNTHETIC_DRIVER_DIAGNOSTIC")


class CommitAcknowledgementLost(psycopg.Connection[tuple[object, ...]]):
    def commit(self) -> None:
        super().commit()
        raise psycopg.OperationalError("SYNTHETIC_DRIVER_DIAGNOSTIC")


@pytest.mark.parametrize(
    "connection_class,committed", [(CommitRejected, False), (CommitAcknowledgementLost, True)]
)
def test_commit_failure_and_lost_ack_never_report_success(
    pg_catalog: PostgresPublicationCatalog,
    record: PublicationRecord,
    connection_class: type[psycopg.Connection[tuple[object, ...]]],
    committed: bool,
) -> None:
    connections: list[psycopg.Connection[tuple[object, ...]]] = []

    def connect() -> psycopg.Connection[tuple[object, ...]]:
        connection = connection_class.connect(connect_timeout=5)
        connections.append(connection)
        return connection

    faulty = PostgresPublicationCatalog(connect, schema=pg_catalog.schema)
    with pytest.raises(CatalogStorageError) as error:
        faulty.compare_exchange(record.revision_identity, None, record)
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert "SYNTHETIC_DRIVER_DIAGNOSTIC" not in repr(error.value.args)
    assert all(connection.closed for connection in connections)
    assert pg_catalog.get(record.revision_identity) == (record if committed else None)
    if committed:
        assert not pg_catalog.compare_exchange(record.revision_identity, None, record)


def test_lost_ack_retries_preserve_original_service_audit_fields(
    pg_catalog: PostgresPublicationCatalog, record: PublicationRecord
) -> None:
    authorization = PublicationAuthorization(
        frozenset({"first", "retry"}), frozenset({"first", "retry"})
    )
    normal = PublicationService(pg_catalog, authorization)

    def fail_write_ack_service() -> PublicationService:
        count = 0

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            nonlocal count
            count += 1
            if count == 1:
                return psycopg.connect(connect_timeout=5)
            return CommitAcknowledgementLost.connect(connect_timeout=5)

        return PublicationService(
            PostgresPublicationCatalog(connect, schema=pg_catalog.schema), authorization
        )

    with pytest.raises(CatalogStorageError):
        fail_write_ack_service().publish(record.artifact, actor="first", now=record.published_at)
    persisted = normal.get_revision(
        record.revision_identity.document_id, record.revision_identity.revision
    )
    assert persisted is not None
    assert (
        normal.publish(record.artifact, actor="retry", now=record.published_at + timedelta(hours=1))
        == persisted
    )
    assert persisted.published_by == "first" and persisted.published_at == record.published_at
    withdrawal_time = record.published_at + timedelta(hours=2)
    with pytest.raises(CatalogStorageError):
        fail_write_ack_service().withdraw(
            record.revision_identity.document_id,
            record.revision_identity.revision,
            actor="first",
            now=withdrawal_time,
        )
    withdrawn = normal.withdraw(
        record.revision_identity.document_id,
        record.revision_identity.revision,
        actor="retry",
        now=withdrawal_time + timedelta(hours=1),
    )
    assert withdrawn.withdrawn_by == "first" and withdrawn.withdrawn_at == withdrawal_time
    assert withdrawn.publication_id == persisted.publication_id


def test_failed_sql_rolls_back_without_partial_publication(
    pg_catalog: PostgresPublicationCatalog, record: PublicationRecord
) -> None:
    def inject(connection: psycopg.Connection[tuple[object, ...]]) -> None:
        connection.execute(
            sql.SQL("ALTER TABLE {} ADD CONSTRAINT test_reject CHECK (false) NOT VALID").format(
                sql.Identifier(pg_catalog.schema, "publications")
            )
        )

    pg_catalog._run(inject)
    with pytest.raises(CatalogStorageError):
        pg_catalog.compare_exchange(record.revision_identity, None, record)
    assert pg_catalog.get(record.revision_identity) is None


def test_connection_closed_after_success_and_rollback(
    pg_catalog: PostgresPublicationCatalog, record: PublicationRecord
) -> None:
    connections: list[psycopg.Connection[tuple[object, ...]]] = []

    def connect() -> psycopg.Connection[tuple[object, ...]]:
        connection: psycopg.Connection[tuple[object, ...]] = psycopg.connect(connect_timeout=5)
        connections.append(connection)
        return connection

    catalog = PostgresPublicationCatalog(connect, schema=pg_catalog.schema)
    assert catalog.compare_exchange(record.revision_identity, None, record)
    assert catalog.get(record.revision_identity) == record
    assert all(connection.closed for connection in connections)
    withdrawn = replace(
        record,
        state=PublicationState.WITHDRAWN,
        withdrawn_by="test-withdrawer",
        withdrawn_at=record.published_at,
    )
    assert catalog.compare_exchange(record.revision_identity, record, withdrawn)
    assert all(connection.closed for connection in connections)
