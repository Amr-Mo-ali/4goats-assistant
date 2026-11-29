"""Explicit construction for trusted knowledge schema maintenance."""

from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.schema import initialize_schema, upgrade_schema


def configure_publication_schema(schema: str, *, upgrade: bool = False) -> None:
    catalog = PostgresPublicationCatalog(schema=schema)
    if upgrade:
        upgrade_schema(catalog)
    else:
        initialize_schema(catalog)
