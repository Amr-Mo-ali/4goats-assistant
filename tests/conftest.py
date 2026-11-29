"""Trusted, synthetic repository fixtures; never resolve source_ref as a path."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest

from fourgoats_assistant.modules.knowledge._adapters.memory import InMemoryPublicationCatalog
from fourgoats_assistant.modules.knowledge.contracts import DocumentMetadata
from fourgoats_assistant.modules.knowledge.ports import PublicationCatalog

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "documents"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--observability-tests",
        action="store_true",
        help="Require real optional tracing SDK tests.",
    )
    parser.addoption(
        "--generation-tests", action="store_true", help="Require optional SDK mock-transport tests."
    )
    parser.addoption(
        "--postgres", action="store_true", help="Require the task-owned real PostgreSQL instance."
    )


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool:
    # The normal pure suite is separate; the explicit DB command fails instead of skipping.
    return (
        (collection_path.name == "postgres" and not config.getoption("--postgres"))
        or (collection_path.name == "generation" and not config.getoption("--generation-tests"))
        or (
            collection_path.name == "observability"
            and not config.getoption("--observability-tests")
        )
    )


@pytest.fixture
def publication_catalog(request: pytest.FixtureRequest) -> Iterator[PublicationCatalog]:
    if request.config.getoption("--postgres"):
        from tests.postgres_support import isolated_catalog

        with isolated_catalog() as catalog:
            yield catalog
    else:
        yield InMemoryPublicationCatalog()


@pytest.fixture
def metadata_payload() -> dict[str, object]:
    return cast(
        dict[str, object],
        json.loads((EXAMPLES / "product.metadata.json").read_text(encoding="utf-8")),
    )


@pytest.fixture
def metadata(metadata_payload: dict[str, object]) -> DocumentMetadata:
    return DocumentMetadata.model_validate(metadata_payload)
