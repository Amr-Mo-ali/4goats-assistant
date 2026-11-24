"""Trusted, synthetic repository fixtures; never resolve source_ref as a path."""

import json
from pathlib import Path
from typing import cast

import pytest

from fourgoats_assistant.document_metadata import DocumentMetadata

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "documents"


@pytest.fixture
def metadata_payload() -> dict[str, object]:
    return cast(
        dict[str, object],
        json.loads((EXAMPLES / "product.metadata.json").read_text(encoding="utf-8")),
    )


@pytest.fixture
def metadata(metadata_payload: dict[str, object]) -> DocumentMetadata:
    return DocumentMetadata.model_validate(metadata_payload)
