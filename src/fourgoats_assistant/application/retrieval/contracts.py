"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.modules.knowledge.ports import GuardedChunkReader as GuardedChunkReader
from fourgoats_assistant.modules.retrieval.contracts import (
    InvalidRetrievalInput as InvalidRetrievalInput,
)
from fourgoats_assistant.modules.retrieval.contracts import RetrievalLimits as RetrievalLimits
from fourgoats_assistant.modules.retrieval.contracts import RetrievalRequest as RetrievalRequest
from fourgoats_assistant.modules.retrieval.contracts import RetrievalResult as RetrievalResult
from fourgoats_assistant.modules.retrieval.contracts import RetrievalStatus as RetrievalStatus
from fourgoats_assistant.modules.retrieval.contracts import RetrievedPassage as RetrievedPassage
from fourgoats_assistant.modules.retrieval.contracts import RevisionScope as RevisionScope
