"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.modules.knowledge._domain.chunking import (
    CHUNKER_ALGORITHM as CHUNKER_ALGORITHM,
)
from fourgoats_assistant.modules.knowledge._domain.chunking import (
    CHUNKER_VERSION as CHUNKER_VERSION,
)
from fourgoats_assistant.modules.knowledge._domain.chunking import ChunkingConfig as ChunkingConfig
from fourgoats_assistant.modules.knowledge._domain.chunking import DocumentChunk as DocumentChunk
from fourgoats_assistant.modules.knowledge._domain.chunking import _identity as _identity
from fourgoats_assistant.modules.knowledge._domain.chunking import chunk_document as chunk_document
