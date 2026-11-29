"""Compatibility re-exports of publication domain and application objects."""

from fourgoats_assistant.modules.knowledge.api import PublicationService as PublicationService
from fourgoats_assistant.modules.knowledge.contracts import (
    ArtifactNotAdmissible as ArtifactNotAdmissible,
)
from fourgoats_assistant.modules.knowledge.contracts import (
    InvalidPublicationConfiguration as InvalidPublicationConfiguration,
)
from fourgoats_assistant.modules.knowledge.contracts import (
    InvalidPublicationRecord as InvalidPublicationRecord,
)
from fourgoats_assistant.modules.knowledge.contracts import (
    InvalidPublicationTime as InvalidPublicationTime,
)
from fourgoats_assistant.modules.knowledge.contracts import PublicationAction as PublicationAction
from fourgoats_assistant.modules.knowledge.contracts import (
    PublicationAuthorization as PublicationAuthorization,
)
from fourgoats_assistant.modules.knowledge.contracts import PublicationDenied as PublicationDenied
from fourgoats_assistant.modules.knowledge.contracts import PublicationError as PublicationError
from fourgoats_assistant.modules.knowledge.contracts import PublicationRecord as PublicationRecord
from fourgoats_assistant.modules.knowledge.contracts import PublicationState as PublicationState
from fourgoats_assistant.modules.knowledge.contracts import RevisionConflict as RevisionConflict
from fourgoats_assistant.modules.knowledge.contracts import RevisionIdentity as RevisionIdentity
from fourgoats_assistant.modules.knowledge.contracts import RevisionNotFound as RevisionNotFound
from fourgoats_assistant.modules.knowledge.contracts import normalize_publication_time
from fourgoats_assistant.modules.knowledge.ports import PublicationCatalog as PublicationCatalog

# Compatibility for the known former cross-feature audit-time import.
_audit_time = normalize_publication_time
