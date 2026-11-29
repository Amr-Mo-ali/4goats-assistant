"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.modules.retrieval._application.semantic import (
    RANKER_VERSION as RANKER_VERSION,
)
from fourgoats_assistant.modules.retrieval._application.semantic import (
    DenseRetrieval as DenseRetrieval,
)
from fourgoats_assistant.modules.retrieval.ports import LocalEmbedder as LocalEmbedder
