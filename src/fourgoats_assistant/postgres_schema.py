"""Explicit schema-v1 initialization; normal catalog operations never migrate."""

import argparse
import hashlib

from psycopg import sql

from fourgoats_assistant.postgres_catalog import (
    SCHEMA_VERSION,
    CatalogSchemaError,
    CatalogStorageError,
    Connection,
    PostgresPublicationCatalog,
)


def initialize_schema(catalog: PostgresPublicationCatalog) -> None:
    def initialize(connection: Connection) -> None:
        # Serialize initializers of this schema across connections/processes.
        key = int.from_bytes(hashlib.sha256(catalog.schema.encode()).digest()[:8], signed=True)
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (key,))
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

    catalog._run(initialize)


def main() -> int:
    parser = argparse.ArgumentParser(description="Explicitly initialize publication schema v1.")
    parser.add_argument("--schema", default="fourgoats_publications")
    arguments = parser.parse_args()
    try:
        initialize_schema(PostgresPublicationCatalog(schema=arguments.schema))
    except CatalogSchemaError:
        print("Catalog schema is missing or incompatible; no migration was applied.")
        return 1
    except CatalogStorageError:
        print("Catalog schema initialization failed; inspect the database through trusted tooling.")
        return 1
    print("Publication catalog schema v1 is ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
