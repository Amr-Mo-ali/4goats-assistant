from dataclasses import replace
from datetime import UTC, datetime
from typing import cast
from unittest.mock import MagicMock

import psycopg
import pytest

from fourgoats_assistant.modules.knowledge._adapters._codecs import (
    _record_values,
    _rehydrate,
    identity_bytes,
)
from fourgoats_assistant.modules.knowledge._adapters._database import Connection
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge.contracts import (
    CatalogIdentityCollision,
    CatalogSchemaError,
    CatalogStorageError,
    DocumentMetadata,
    InvalidPublicationRecord,
    InvalidStoredPublication,
    PublicationRecord,
    RevisionIdentity,
    build_document_artifact,
)


@pytest.fixture
def record(metadata: DocumentMetadata) -> PublicationRecord:
    return PublicationRecord(
        "synthetic-publication",
        build_document_artifact(metadata, "نص اصطناعي\x00".encode()),
        "test-actor",
        datetime(2026, 6, 1, tzinfo=UTC),
    )


def test_complete_codec_round_trip_and_increased_size_limit(record: PublicationRecord) -> None:
    assert _rehydrate(_record_values(record), record.revision_identity) == record
    content = b"x" * (1024 * 1024 + 1)
    larger = replace(
        record,
        artifact=build_document_artifact(
            record.artifact.metadata, content, max_content_bytes=len(content)
        ),
    )
    assert _rehydrate(_record_values(larger), larger.revision_identity) == larger


def test_codec_preserves_nul_surrogates_and_long_identifiers(record: PublicationRecord) -> None:
    metadata = DocumentMetadata.model_validate(
        record.artifact.metadata.model_dump()
        | {
            "document_id": "id\x00" + "x" * 10000,
            "revision": "rev\x00",
            "title": "عنوان\x00",
        }
    )
    unusual = replace(
        record,
        artifact=build_document_artifact(metadata, record.artifact.content),
        published_by="actor\x00\ud800",
        publication_id="pub\x00",
    )
    assert _rehydrate(_record_values(unusual), unusual.revision_identity) == unusual
    assert len(identity_bytes(unusual.revision_identity)) > 10000


@pytest.mark.parametrize(
    "field,value",
    [
        (0, b'{"body":"SYNTHETIC_SECRET"}'),
        (1, b"\xffSYNTHETIC_SECRET"),
        (2, "0" * 64),
        (6, "invalid"),
        (8, datetime(2026, 1, 1)),
    ],
)
def test_corruption_errors_do_not_retain_raw_payloads(
    record: PublicationRecord, field: int, value: object
) -> None:
    values = list(_record_values(record))
    values[field] = value
    with pytest.raises(InvalidStoredPublication) as error:
        _rehydrate(tuple(values), record.revision_identity)
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert not vars(error.value) and not hasattr(error.value, "errors")
    assert "SYNTHETIC_SECRET" not in repr(error.value.args)


def test_rehydration_checks_requested_identity(record: PublicationRecord) -> None:
    with pytest.raises(InvalidStoredPublication):
        _rehydrate(_record_values(record), RevisionIdentity("other", "revision"))


def test_locator_collision_does_not_substitute_another_identity(record: PublicationRecord) -> None:
    connection = MagicMock()
    connection.execute.return_value.fetchone.return_value = (
        identity_bytes(RevisionIdentity("other", "revision")),
        *_record_values(record),
    )
    with pytest.raises(CatalogIdentityCollision) as error:
        PostgresPublicationCatalog()._read(cast(Connection, connection), record.revision_identity)
    assert error.value.__context__ is None and not vars(error.value)


def test_construction_never_connects_and_bad_schema_is_rejected() -> None:
    connect = MagicMock()
    PostgresPublicationCatalog(connect, schema="safe_schema")
    connect.assert_not_called()
    with pytest.raises(CatalogSchemaError):
        PostgresPublicationCatalog(connect, schema='unsafe"schema')


def test_identity_mismatch_is_rejected_before_connection(record: PublicationRecord) -> None:
    connect = MagicMock()
    catalog = PostgresPublicationCatalog(connect)
    with pytest.raises(InvalidPublicationRecord):
        catalog.compare_exchange(RevisionIdentity("other", "rev"), None, record)
    connect.assert_not_called()


def test_failed_commit_cannot_return_success_or_retain_driver_diagnostics(
    record: PublicationRecord,
) -> None:
    connection = MagicMock()
    connection.commit.side_effect = psycopg.OperationalError("SYNTHETIC_SECRET_DSN")
    catalog = PostgresPublicationCatalog(lambda: cast(Connection, connection))
    with pytest.raises(CatalogStorageError) as error:
        catalog._run(lambda _: True)
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert "SYNTHETIC_SECRET" not in repr(error.value.args)


def test_rollback_failure_still_closes_without_driver_logging(
    caplog: pytest.LogCaptureFixture,
) -> None:
    connection = MagicMock()
    connection.rollback.side_effect = psycopg.OperationalError("SYNTHETIC_SECRET_ROLLBACK")
    catalog = PostgresPublicationCatalog(lambda: cast(Connection, connection))

    def fail(_: Connection) -> bool:
        raise psycopg.OperationalError("SYNTHETIC_SECRET_QUERY")

    with pytest.raises(CatalogStorageError) as error:
        catalog._run(fail)
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()
    connection.__exit__.assert_not_called()
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert not caplog.records
