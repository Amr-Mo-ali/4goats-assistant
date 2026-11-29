"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.modules.knowledge._application.publication import (
    PublicationService as PublicationService,
)
from fourgoats_assistant.modules.knowledge.ports import PublicationCatalog as PublicationCatalog
