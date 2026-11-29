"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import (
    InvalidStoredChunkSet as InvalidStoredChunkSet,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import (
    PostgresChunkSetCatalog as PostgresChunkSetCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import (
    UnsupportedStoredChunker as UnsupportedStoredChunker,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import (
    _chunk_rows as _chunk_rows,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import _decode as _decode
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import _manifest as _manifest
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import _StoredSet as _StoredSet
