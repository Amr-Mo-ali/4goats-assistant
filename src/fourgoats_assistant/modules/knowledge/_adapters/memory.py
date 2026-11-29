"""Thread-safe, single-instance in-memory reference storage; no persistence."""

from threading import Lock

from fourgoats_assistant.modules.knowledge.contracts import (
    InvalidPublicationRecord,
    PublicationRecord,
    RevisionIdentity,
)


class InMemoryPublicationCatalog:
    def __init__(self) -> None:
        self._records: dict[RevisionIdentity, PublicationRecord] = {}
        self._lock = Lock()

    def get(self, identity: RevisionIdentity) -> PublicationRecord | None:
        with self._lock:
            return self._records.get(identity)

    def compare_exchange(
        self,
        identity: RevisionIdentity,
        expected: PublicationRecord | None,
        replacement: PublicationRecord,
    ) -> bool:
        if replacement.revision_identity != identity:
            raise InvalidPublicationRecord()
        with self._lock:
            if self._records.get(identity) != expected:
                return False
            self._records[identity] = replacement
            return True
