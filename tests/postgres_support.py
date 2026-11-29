"""Only connect to a harness-marked disposable instance; own every test schema."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import uuid4

from psycopg import sql

from fourgoats_assistant.modules.knowledge._adapters._database import Connection
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.schema import initialize_schema


def require_owned_database() -> None:
    run_id = os.environ.get("FOURGOATS_PG_TEST_RUN", "")
    if len(run_id) != 32 or any(character not in "0123456789abcdef" for character in run_id):
        raise RuntimeError("PostgreSQL tests require the disposable-instance harness")
    # Run through the adapter's sanitized connection boundary.
    catalog = PostgresPublicationCatalog()

    def verify(connection: Connection) -> None:
        row = connection.execute("SELECT current_setting('fourgoats.test_run', true)").fetchone()
        if row != (run_id,):
            raise RuntimeError("refusing PostgreSQL tests against an unowned server")

    catalog._run(verify)


@contextmanager
def isolated_catalog() -> Iterator[PostgresPublicationCatalog]:
    require_owned_database()
    schema = "fg03c_" + uuid4().hex
    catalog = PostgresPublicationCatalog(schema=schema)
    created = False
    try:
        initialize_schema(catalog)
        created = True
        yield catalog
    finally:
        if created:
            # Exact newly created schema, never enumerate/drop development schemas.
            def cleanup(connection: Connection) -> None:
                connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

            catalog._run(cleanup)
