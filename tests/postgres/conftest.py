from collections.abc import Iterator

import pytest

from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from tests.postgres_support import isolated_catalog


@pytest.fixture
def pg_catalog() -> Iterator[PostgresPublicationCatalog]:
    with isolated_catalog() as catalog:
        yield catalog
