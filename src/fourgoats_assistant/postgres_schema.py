"""Explicit schema-v2 initialization and v1 upgrade; application operations never migrate."""

import argparse
import hashlib

import psycopg
from psycopg import sql

from fourgoats_assistant.postgres_catalog import (
    SCHEMA_VERSION,
    CatalogSchemaError,
    CatalogStorageError,
    Connection,
    PostgresPublicationCatalog,
)


def _lock_schema(connection: Connection, catalog: PostgresPublicationCatalog) -> None:
    key = int.from_bytes(hashlib.sha256(catalog.schema.encode()).digest()[:8], signed=True)
    connection.execute("SELECT pg_advisory_xact_lock(%s)", (key,))


def _create_chunk_tables(connection: Connection, catalog: PostgresPublicationCatalog) -> None:
    connection.execute(
        sql.SQL("""
        CREATE TABLE {} (
            ingestion_id text PRIMARY KEY CHECK (ingestion_id ~ '^[0-9a-f]{{64}}$'),
            revision_key bytea NOT NULL REFERENCES {} (revision_key),
            configuration_id text NOT NULL CHECK (configuration_id ~ '^[0-9a-f]{{64}}$'),
            manifest bytea NOT NULL,
            ingested_at timestamptz NOT NULL,
            UNIQUE (revision_key, configuration_id)
        )
        """).format(
            sql.Identifier(catalog.schema, "chunk_sets"),
            sql.Identifier(catalog.schema, "publications"),
        )
    )
    connection.execute(
        sql.SQL("""
        CREATE TABLE {} (
            ingestion_id text NOT NULL REFERENCES {} (ingestion_id),
            ordinal bigint NOT NULL CHECK (ordinal >= 0),
            start_byte bigint NOT NULL CHECK (start_byte >= 0),
            end_byte bigint NOT NULL CHECK (end_byte > start_byte),
            chunk_id text NOT NULL CHECK (chunk_id ~ '^[0-9a-f]{{64}}$'),
            text bytea NOT NULL,
            PRIMARY KEY (ingestion_id, ordinal)
        )
        """).format(
            sql.Identifier(catalog.schema, "document_chunks"),
            sql.Identifier(catalog.schema, "chunk_sets"),
        )
    )


def initialize_schema(catalog: PostgresPublicationCatalog) -> None:
    def initialize(connection: Connection) -> None:
        # Serialize initializers of this schema across connections/processes.
        _lock_schema(connection, catalog)
        exists = connection.execute(
            "SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = %s)", (catalog.schema,)
        ).fetchone()
        if exists == (True,):
            catalog._check_version(connection)
            return
        schema = sql.Identifier(catalog.schema)
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        connection.execute(
            sql.SQL(
                "CREATE TABLE {} (singleton boolean PRIMARY KEY CHECK (singleton), "
                "version integer NOT NULL CHECK (version > 0))"
            ).format(sql.Identifier(catalog.schema, "schema_version"))
        )
        connection.execute(
            sql.SQL("INSERT INTO {} VALUES (true, %s)").format(
                sql.Identifier(catalog.schema, "schema_version")
            ),
            (SCHEMA_VERSION,),
        )
        connection.execute(
            sql.SQL("""
            CREATE TABLE {} (
                revision_key bytea PRIMARY KEY CHECK (octet_length(revision_key) = 32),
                identity bytea NOT NULL,
                metadata bytea NOT NULL,
                content bytea NOT NULL CHECK (octet_length(content) > 0),
                content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{{64}}$'),
                publication_id bytea NOT NULL,
                published_by bytea NOT NULL,
                published_at timestamptz NOT NULL,
                state text NOT NULL CHECK (state IN ('published', 'withdrawn')),
                withdrawn_by bytea,
                withdrawn_at timestamptz,
                CHECK (revision_key = sha256(identity)),
                CHECK (content_sha256 = encode(sha256(content), 'hex')),
                CHECK (
                    (state = 'published' AND withdrawn_by IS NULL AND withdrawn_at IS NULL)
                    OR (state = 'withdrawn' AND withdrawn_by IS NOT NULL
                        AND withdrawn_at IS NOT NULL AND withdrawn_at >= published_at)
                )
            )
        """).format(sql.Identifier(catalog.schema, "publications"))
        )
        _create_chunk_tables(connection, catalog)

    catalog._run(initialize)


def upgrade_schema(catalog: PostgresPublicationCatalog) -> None:
    """Explicitly upgrade an existing v1 schema, or accept an already upgraded v2 schema."""

    def upgrade(connection: Connection) -> None:
        _lock_schema(connection, catalog)
        try:
            row = connection.execute(
                sql.SQL("SELECT version FROM {} WHERE singleton").format(
                    sql.Identifier(catalog.schema, "schema_version")
                )
            ).fetchone()
        except (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn):
            row = None
        if row == (SCHEMA_VERSION,):
            return
        if row != (1,):
            raise CatalogSchemaError()
        _create_chunk_tables(connection, catalog)
        connection.execute(
            sql.SQL("UPDATE {} SET version=%s WHERE singleton").format(
                sql.Identifier(catalog.schema, "schema_version")
            ),
            (SCHEMA_VERSION,),
        )

    catalog._run(upgrade)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Explicitly initialize or upgrade catalog schema v2."
    )
    parser.add_argument("--schema", default="fourgoats_publications")
    parser.add_argument(
        "--upgrade", action="store_true", help="Explicitly upgrade existing v1 to v2."
    )
    arguments = parser.parse_args()
    try:
        catalog = PostgresPublicationCatalog(schema=arguments.schema)
        if arguments.upgrade:
            upgrade_schema(catalog)
        else:
            initialize_schema(catalog)
    except CatalogSchemaError:
        print("Catalog schema is missing or incompatible; no migration was applied.")
        return 1
    except CatalogStorageError:
        print("Catalog schema initialization failed; inspect the database through trusted tooling.")
        return 1
    print("Publication catalog schema v2 is ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
