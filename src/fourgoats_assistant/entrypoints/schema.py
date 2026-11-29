"""Explicit schema-v2 initialization and v1 upgrade; application operations never migrate."""

import argparse

from fourgoats_assistant.bootstrap.knowledge import configure_publication_schema
from fourgoats_assistant.modules.knowledge.contracts import CatalogSchemaError, CatalogStorageError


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
        configure_publication_schema(arguments.schema, upgrade=arguments.upgrade)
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
