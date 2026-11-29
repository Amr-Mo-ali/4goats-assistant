"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.entrypoints.schema import main as main
from fourgoats_assistant.modules.knowledge._adapters.schema import (
    _create_chunk_tables as _create_chunk_tables,
)
from fourgoats_assistant.modules.knowledge._adapters.schema import _lock_schema as _lock_schema
from fourgoats_assistant.modules.knowledge._adapters.schema import (
    initialize_schema as initialize_schema,
)
from fourgoats_assistant.modules.knowledge._adapters.schema import upgrade_schema as upgrade_schema

if __name__ == "__main__":
    raise SystemExit(main())
