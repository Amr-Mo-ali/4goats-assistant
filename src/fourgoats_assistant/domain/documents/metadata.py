"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
    ApplicationRelease as ApplicationRelease,
)
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
    DocumentMetadata as DocumentMetadata,
)
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
    LifecycleStatus as LifecycleStatus,
)
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
    NonblankText as NonblankText,
)
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import Platform as Platform
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
    SpecificReleases as SpecificReleases,
)
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import Timestamp as Timestamp
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
    VersionIndependent as VersionIndependent,
)
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
    Visibility as Visibility,
)
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import _as_utc as _as_utc
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
    _MetadataModel as _MetadataModel,
)
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
    _parse_timestamp as _parse_timestamp,
)
from fourgoats_assistant.modules.knowledge._domain.documents.metadata import (
    _require_nonblank_text as _require_nonblank_text,
)
