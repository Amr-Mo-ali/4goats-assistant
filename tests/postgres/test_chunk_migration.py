import hashlib
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from psycopg import sql

from fourgoats_assistant.modules.knowledge._adapters._codecs import _record_values, identity_bytes
from fourgoats_assistant.modules.knowledge._adapters._database import Connection
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.schema import initialize_schema, upgrade_schema
from fourgoats_assistant.modules.knowledge.contracts import (
    CatalogSchemaError,
    CatalogStorageError,
    DocumentMetadata,
    PublicationRecord,
    PublicationState,
    build_document_artifact,
)
from tests.postgres.test_ingestion import CONFIG, CONTEXT, LATER, NOW, counts, ingestion
from tests.postgres_support import require_owned_database


@pytest.fixture
def legacy_catalog() -> Iterator[PostgresPublicationCatalog]:
    require_owned_database()
    catalog = PostgresPublicationCatalog(schema="fg04b_v1_" + uuid4().hex)
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "postgres_schema_v1.sql"

    def create(connection: Connection) -> None:
        connection.execute(
            sql.SQL(fixture.read_text(encoding="utf-8")).format(
                schema=sql.Identifier(catalog.schema),
                version_table=sql.Identifier(catalog.schema, "schema_version"),
                publications=sql.Identifier(catalog.schema, "publications"),
            )
        )

    catalog._run(create)
    try:
        yield catalog
    finally:
        catalog._run(
            lambda connection: connection.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(catalog.schema))
            )
        )


def populate(
    catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> tuple[PublicationRecord, ...]:
    published = PublicationRecord(
        "synthetic-pub\x00\ud800",
        build_document_artifact(metadata, "نص\x00synthetic".encode()),
        "actor\udfff",
        NOW,
    )
    other_metadata = DocumentMetadata.model_validate(
        metadata.model_dump() | {"revision": "withdrawn"}
    )
    withdrawn = replace(
        published,
        artifact=build_document_artifact(other_metadata, b"withdrawn"),
        state=PublicationState.WITHDRAWN,
        withdrawn_by="withdrawer",
        withdrawn_at=LATER,
    )
    records = published, withdrawn

    def insert(connection: Connection) -> None:
        for record in records:
            encoded = identity_bytes(record.revision_identity)
            connection.execute(
                sql.SQL("INSERT INTO {} VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)").format(
                    sql.Identifier(catalog.schema, "publications")
                ),
                (hashlib.sha256(encoded).digest(), encoded, *_record_values(record)),
            )

    catalog._run(insert)
    return records


def test_explicit_upgrade_preserves_populated_v1_and_is_repeatable(
    legacy_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    records = populate(legacy_catalog, metadata)
    for operation in (
        lambda: initialize_schema(legacy_catalog),
        lambda: legacy_catalog.get(records[0].revision_identity),
        lambda: ingestion(legacy_catalog).ingest(records[0].revision_identity, CONFIG, now=NOW),
    ):
        with pytest.raises(CatalogSchemaError):
            operation()

    def version(connection: Connection) -> object:
        return connection.execute(
            sql.SQL("SELECT version FROM {}").format(
                sql.Identifier(legacy_catalog.schema, "schema_version")
            )
        ).fetchone()

    assert legacy_catalog._run(version) == (1,)
    upgrade_schema(legacy_catalog)
    upgrade_schema(legacy_catalog)
    initialize_schema(legacy_catalog)
    assert legacy_catalog._run(version) == (2,)
    recreated = PostgresPublicationCatalog(schema=legacy_catalog.schema)
    assert tuple(recreated.get(record.revision_identity) for record in records) == records
    service = ingestion(recreated)
    receipt = service.ingest(records[0].revision_identity, CONFIG, now=NOW)
    assert (
        service.read_eligible_chunk_set(
            records[0].revision_identity, CONFIG.configuration_id, CONTEXT, now=NOW
        )
        == receipt
    )


def test_concurrent_upgrades_and_cli_repeat_without_replacing_records(
    legacy_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    records = populate(legacy_catalog, metadata)
    barrier = Barrier(2)

    def upgrade() -> None:
        barrier.wait(timeout=10)
        upgrade_schema(PostgresPublicationCatalog(schema=legacy_catalog.schema))

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(upgrade) for _ in range(2)]
        for future in results:
            future.result(timeout=10)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "fourgoats_assistant.postgres_schema",
            "--schema",
            legacy_catalog.schema,
            "--upgrade",
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "Publication catalog schema v2 is ready."
    assert tuple(legacy_catalog.get(record.revision_identity) for record in records) == records
    assert counts(legacy_catalog) == (0, 0)


@pytest.mark.parametrize("version", [3, 999])
def test_unsupported_upgrade_is_rejected_without_relabeling(
    legacy_catalog: PostgresPublicationCatalog, version: int
) -> None:
    legacy_catalog._run(
        lambda connection: connection.execute(
            sql.SQL("UPDATE {} SET version=%s").format(
                sql.Identifier(legacy_catalog.schema, "schema_version")
            ),
            (version,),
        )
    )
    for operation in (initialize_schema, upgrade_schema):
        with pytest.raises(CatalogSchemaError) as error:
            operation(legacy_catalog)
        assert error.value.__context__ is None


def test_failed_upgrade_rolls_back_ddl_and_version(
    legacy_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    records = populate(legacy_catalog, metadata)
    legacy_catalog._run(
        lambda connection: connection.execute(
            sql.SQL("CREATE TABLE {} (occupied boolean)").format(
                sql.Identifier(legacy_catalog.schema, "document_chunks")
            )
        )
    )
    with pytest.raises(CatalogStorageError):
        upgrade_schema(legacy_catalog)

    def inspect(connection: Connection) -> None:
        assert connection.execute(
            sql.SQL("SELECT version FROM {}").format(
                sql.Identifier(legacy_catalog.schema, "schema_version")
            )
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT EXISTS(SELECT 1 FROM pg_tables WHERE schemaname=%s AND tablename='chunk_sets')",
            (legacy_catalog.schema,),
        ).fetchone() == (False,)
        connection.execute(
            sql.SQL("DROP TABLE {}").format(
                sql.Identifier(legacy_catalog.schema, "document_chunks")
            )
        )

    legacy_catalog._run(inspect)
    upgrade_schema(legacy_catalog)
    assert tuple(legacy_catalog.get(record.revision_identity) for record in records) == records
