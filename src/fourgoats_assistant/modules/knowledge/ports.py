"""Knowledge read and storage ports, separate from orchestration."""

from datetime import datetime
from typing import Protocol

from fourgoats_assistant.modules.knowledge._domain.documents.eligibility import RequestContext
from fourgoats_assistant.modules.knowledge._domain.ingestion import ChunkSet, IngestionReceipt
from fourgoats_assistant.modules.knowledge._domain.publication import (
    PublicationRecord,
    RevisionIdentity,
)
from fourgoats_assistant.modules.knowledge._domain.read_budget import ChunkReadBudget


class PublicationCatalog(Protocol):
    """Per-revision atomic compare/exchange, shared by service instances.

    compare_exchange compares the full expected record (None means absent), writes
    only on equality, and leaves storage untouched on failure or exceptions. get is
    an atomic snapshot read. These are storage operations for trusted service code.
    """

    def get(self, identity: RevisionIdentity) -> PublicationRecord | None: ...

    def compare_exchange(
        self,
        identity: RevisionIdentity,
        expected: PublicationRecord | None,
        replacement: PublicationRecord,
    ) -> bool: ...


class GuardedChunkReader(Protocol):
    def read_eligible_chunk_set(
        self,
        identity: RevisionIdentity,
        configuration_id: str,
        context: RequestContext,
        *,
        now: datetime,
        budget: ChunkReadBudget | None = None,
    ) -> IngestionReceipt: ...


class ChunkSetStorage(Protocol):
    """Authority and atomicity boundary; finalization must fence against withdrawal."""

    def get_source(self, identity: RevisionIdentity) -> PublicationRecord | None: ...

    def finalize(self, proposed: ChunkSet, *, now: datetime) -> IngestionReceipt: ...

    def read_eligible_chunk_set(
        self,
        identity: RevisionIdentity,
        configuration_id: str,
        context: RequestContext,
        *,
        now: datetime,
    ) -> IngestionReceipt: ...
