"""Publication commands depend on an atomic catalog port, never concrete storage."""

from dataclasses import replace
from datetime import datetime
from uuid import uuid4

from fourgoats_assistant.modules.knowledge.contracts import (
    ArtifactNotAdmissible,
    DocumentArtifact,
    InvalidPublicationRecord,
    LifecycleStatus,
    PublicationAction,
    PublicationAuthorization,
    PublicationRecord,
    PublicationState,
    RevisionConflict,
    RevisionIdentity,
    RevisionNotFound,
    Visibility,
    normalize_publication_time,
)
from fourgoats_assistant.modules.knowledge.ports import PublicationCatalog as PublicationCatalog


class PublicationService:
    def __init__(
        self, catalog: PublicationCatalog, authorization: PublicationAuthorization
    ) -> None:
        self._catalog = catalog
        self._authorization = authorization

    def get_revision(self, document_id: str, revision: str) -> PublicationRecord | None:
        """None = unknown; otherwise inspect the explicit published/withdrawn state."""
        return self._catalog.get(RevisionIdentity(document_id, revision))

    def publish(
        self, artifact: DocumentArtifact, *, actor: str, now: datetime
    ) -> PublicationRecord:
        self._authorization.require(actor, PublicationAction.PUBLISH)
        instant = normalize_publication_time(now)
        if not isinstance(artifact, DocumentArtifact):
            raise InvalidPublicationRecord()
        metadata = artifact.metadata
        identity = RevisionIdentity(metadata.document_id, metadata.revision)
        while True:
            existing = self._catalog.get(identity)
            if existing is not None:
                # Full validated field values, including ordered applicability tuples.
                if (
                    existing.artifact.metadata.model_dump() != metadata.model_dump()
                    or existing.artifact.content != artifact.content
                ):
                    raise RevisionConflict()
                # A retry is a read-only no-op, even after withdrawal; never restore.
                return existing
            if (
                metadata.visibility is not Visibility.PUBLIC
                or metadata.status is not LifecycleStatus.APPROVED
            ):
                raise ArtifactNotAdmissible()
            candidate = PublicationRecord(str(uuid4()), artifact, actor, instant)
            if self._catalog.compare_exchange(identity, None, candidate):
                return candidate

    def withdraw(
        self, document_id: str, revision: str, *, actor: str, now: datetime
    ) -> PublicationRecord:
        self._authorization.require(actor, PublicationAction.WITHDRAW)
        instant = normalize_publication_time(now)
        identity = RevisionIdentity(document_id, revision)
        while True:
            existing = self._catalog.get(identity)
            if existing is None:
                raise RevisionNotFound()
            if existing.state is PublicationState.WITHDRAWN:
                return existing
            withdrawn = replace(
                existing,
                state=PublicationState.WITHDRAWN,
                withdrawn_by=actor,
                withdrawn_at=instant,
            )
            if self._catalog.compare_exchange(identity, existing, withdrawn):
                return withdrawn
