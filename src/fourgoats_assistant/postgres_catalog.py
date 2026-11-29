"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.modules.knowledge._adapters._codecs import _json_bytes as _json_bytes
from fourgoats_assistant.modules.knowledge._adapters._codecs import _record_values as _record_values
from fourgoats_assistant.modules.knowledge._adapters._codecs import _rehydrate as _rehydrate
from fourgoats_assistant.modules.knowledge._adapters._codecs import _text as _text
from fourgoats_assistant.modules.knowledge._adapters._codecs import identity_bytes as identity_bytes
from fourgoats_assistant.modules.knowledge._adapters._database import Connection as Connection
from fourgoats_assistant.modules.knowledge._adapters._database import (
    ConnectionFactory as ConnectionFactory,
)
from fourgoats_assistant.modules.knowledge._adapters._database import Row as Row
from fourgoats_assistant.modules.knowledge._adapters._database import T as T
from fourgoats_assistant.modules.knowledge._adapters._database import (
    connect_from_env as connect_from_env,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    SCHEMA_VERSION as SCHEMA_VERSION,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog as PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge.errors import (
    CatalogIdentityCollision as CatalogIdentityCollision,
)
from fourgoats_assistant.modules.knowledge.errors import CatalogSchemaError as CatalogSchemaError
from fourgoats_assistant.modules.knowledge.errors import CatalogStorageError as CatalogStorageError
from fourgoats_assistant.modules.knowledge.errors import (
    InvalidStoredPublication as InvalidStoredPublication,
)
