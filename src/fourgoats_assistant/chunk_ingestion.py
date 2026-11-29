"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.modules.knowledge._application.ingestion import (
    ChunkIngestionService as ChunkIngestionService,
)
from fourgoats_assistant.modules.knowledge._domain.ingestion import ChunkSet as ChunkSet
from fourgoats_assistant.modules.knowledge._domain.ingestion import (
    ChunkSetConflict as ChunkSetConflict,
)
from fourgoats_assistant.modules.knowledge._domain.ingestion import (
    ChunkSetIneligible as ChunkSetIneligible,
)
from fourgoats_assistant.modules.knowledge._domain.ingestion import (
    ChunkSetNotFound as ChunkSetNotFound,
)
from fourgoats_assistant.modules.knowledge._domain.ingestion import IngestionError as IngestionError
from fourgoats_assistant.modules.knowledge._domain.ingestion import (
    IngestionReceipt as IngestionReceipt,
)
from fourgoats_assistant.modules.knowledge._domain.ingestion import SourceChanged as SourceChanged
from fourgoats_assistant.modules.knowledge._domain.ingestion import (
    SourceNotAdmissible as SourceNotAdmissible,
)
from fourgoats_assistant.modules.knowledge._domain.ingestion import SourceNotFound as SourceNotFound
from fourgoats_assistant.modules.knowledge._domain.ingestion import (
    SourceUnavailable as SourceUnavailable,
)
from fourgoats_assistant.modules.knowledge._domain.ingestion import (
    require_admissible as require_admissible,
)
from fourgoats_assistant.modules.knowledge._domain.ingestion import (
    require_published as require_published,
)
from fourgoats_assistant.modules.knowledge.ports import ChunkSetStorage as ChunkSetStorage
