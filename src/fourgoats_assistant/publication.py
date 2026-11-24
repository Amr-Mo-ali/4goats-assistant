"""Public catalog contracts and rules; actor identities must come from trusted code."""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol
from uuid import uuid4

from fourgoats_assistant.document_artifact import DocumentArtifact
from fourgoats_assistant.document_metadata import LifecycleStatus, Visibility


class PublicationError(Exception):
    """Static errors deliberately carry no artifact, content, or rejected input."""

    message = "publication command failed"

    def __init__(self) -> None:
        super().__init__(self.message)


class PublicationDenied(PublicationError):
    message = "actor is not permitted to perform this publication action"


class ArtifactNotAdmissible(PublicationError):
    message = "public catalog requires public and approved metadata"


class RevisionConflict(PublicationError):
    message = "revision is already bound to different metadata or content"


class RevisionNotFound(PublicationError):
    message = "revision is not registered"


class InvalidPublicationTime(PublicationError):
    message = (
        "audit time must be timezone-aware and representable in UTC; "
        "withdrawal must not precede publication"
    )


class InvalidPublicationRecord(PublicationError):
    message = "invalid publication identity, artifact, state, or audit fields"


class InvalidPublicationConfiguration(PublicationError):
    message = "permitted actors must be frozensets of nonblank string identifiers"


def _identifier(value: object) -> bool:
    return type(value) is str and bool(value) and value == value.strip()


def _audit_time(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise InvalidPublicationTime()
    try:
        return value.astimezone(UTC)
    except OverflowError:
        pass
    # Raise outside the handler to avoid retaining conversion data in __context__.
    raise InvalidPublicationTime()


class PublicationAction(StrEnum):
    PUBLISH = "publish"
    WITHDRAW = "withdraw"


@dataclass(frozen=True, slots=True)
class PublicationAuthorization:
    """Small trusted configuration; this policy does not authenticate an actor."""

    publishers: frozenset[str]
    withdrawers: frozenset[str]

    def __post_init__(self) -> None:
        for actors in (self.publishers, self.withdrawers):
            if type(actors) is not frozenset or any(not _identifier(actor) for actor in actors):
                raise InvalidPublicationConfiguration()

    def require(self, actor: str, action: PublicationAction) -> None:
        if action is PublicationAction.PUBLISH:
            permitted = self.publishers
        elif action is PublicationAction.WITHDRAW:
            permitted = self.withdrawers
        else:
            raise PublicationDenied()
        if not _identifier(actor) or actor not in permitted:
            raise PublicationDenied()


@dataclass(frozen=True, slots=True)
class RevisionIdentity:
    document_id: str
    revision: str

    def __post_init__(self) -> None:
        if not _identifier(self.document_id) or not _identifier(self.revision):
            raise InvalidPublicationRecord()


class PublicationState(StrEnum):
    PUBLISHED = "published"
    WITHDRAWN = "withdrawn"


@dataclass(frozen=True, slots=True)
class PublicationRecord:
    publication_id: str
    artifact: DocumentArtifact = field(repr=False)
    published_by: str
    published_at: datetime
    state: PublicationState = PublicationState.PUBLISHED
    withdrawn_by: str | None = None
    withdrawn_at: datetime | None = None

    def __post_init__(self) -> None:
        if (
            not _identifier(self.publication_id)
            or not _identifier(self.published_by)
            or not isinstance(self.artifact, DocumentArtifact)
            or not isinstance(self.state, PublicationState)
        ):
            raise InvalidPublicationRecord()
        published_at = _audit_time(self.published_at)
        object.__setattr__(self, "published_at", published_at)
        if self.state is PublicationState.PUBLISHED:
            if self.withdrawn_by is not None or self.withdrawn_at is not None:
                raise InvalidPublicationRecord()
        else:
            if not _identifier(self.withdrawn_by) or self.withdrawn_at is None:
                raise InvalidPublicationRecord()
            withdrawn_at = _audit_time(self.withdrawn_at)
            if withdrawn_at < published_at:
                raise InvalidPublicationTime()
            object.__setattr__(self, "withdrawn_at", withdrawn_at)

    @property
    def revision_identity(self) -> RevisionIdentity:
        metadata = self.artifact.metadata
        return RevisionIdentity(metadata.document_id, metadata.revision)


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
        instant = _audit_time(now)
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
        instant = _audit_time(now)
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
