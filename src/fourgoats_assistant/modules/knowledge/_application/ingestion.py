"""Synchronous authoritative ingestion contracts; chunk computation performs no storage I/O."""

from datetime import datetime

from fourgoats_assistant.modules.knowledge.contracts import (
    ChunkingConfig,
    RequestContext,
    RevisionIdentity,
    normalize_publication_time,
)
from fourgoats_assistant.modules.knowledge.contracts import ChunkSet as ChunkSet
from fourgoats_assistant.modules.knowledge.contracts import ChunkSetConflict as ChunkSetConflict
from fourgoats_assistant.modules.knowledge.contracts import ChunkSetIneligible as ChunkSetIneligible
from fourgoats_assistant.modules.knowledge.contracts import ChunkSetNotFound as ChunkSetNotFound
from fourgoats_assistant.modules.knowledge.contracts import IngestionError as IngestionError
from fourgoats_assistant.modules.knowledge.contracts import IngestionReceipt as IngestionReceipt
from fourgoats_assistant.modules.knowledge.contracts import SourceChanged as SourceChanged
from fourgoats_assistant.modules.knowledge.contracts import (
    SourceNotAdmissible as SourceNotAdmissible,
)
from fourgoats_assistant.modules.knowledge.contracts import SourceNotFound as SourceNotFound
from fourgoats_assistant.modules.knowledge.contracts import SourceUnavailable as SourceUnavailable
from fourgoats_assistant.modules.knowledge.contracts import require_admissible as require_admissible
from fourgoats_assistant.modules.knowledge.contracts import require_published as require_published
from fourgoats_assistant.modules.knowledge.ports import ChunkSetStorage as ChunkSetStorage


class ChunkIngestionService:
    def __init__(self, storage: ChunkSetStorage) -> None:
        self._storage = storage

    def ingest(
        self, identity: RevisionIdentity, config: ChunkingConfig, *, now: datetime
    ) -> IngestionReceipt:
        instant = normalize_publication_time(now)
        source = require_admissible(self._storage.get_source(identity))
        # All window computation finishes before storage takes any publication lock.
        proposed = ChunkSet(source, config)
        return self._storage.finalize(proposed, now=instant)

    def read_eligible_chunk_set(
        self,
        identity: RevisionIdentity,
        configuration_id: str,
        context: RequestContext,
        *,
        now: datetime,
    ) -> IngestionReceipt:
        return self._storage.read_eligible_chunk_set(
            identity, configuration_id, context, now=normalize_publication_time(now)
        )
