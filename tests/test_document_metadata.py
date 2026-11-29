from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from fourgoats_assistant.modules.knowledge.contracts import DocumentMetadata

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "documents"


@pytest.mark.parametrize("name", ["product", "mobile-release", "internal-support"])
def test_synthetic_examples_round_trip(name: str) -> None:
    metadata = DocumentMetadata.model_validate_json(
        (EXAMPLES / f"{name}.metadata.json").read_text(encoding="utf-8")
    )
    assert DocumentMetadata.model_validate_json(metadata.model_dump_json()) == metadata
    assert DocumentMetadata.model_validate(metadata.model_dump()) == metadata
    assert metadata.document_id.startswith("synthetic-")


@pytest.mark.parametrize("field", ["schema_version", "document_id", "applicability", "source_ref"])
def test_missing_contract_identity_or_scope_is_invalid(
    metadata_payload: dict[str, object], field: str
) -> None:
    del metadata_payload[field]
    with pytest.raises(ValidationError):
        DocumentMetadata.model_validate(metadata_payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", "2"),
        ("schema_version", 1),
        ("schema_version", True),
        ("document_id", ""),
        ("title", " \t\n"),
        ("owner", " "),
        ("department", ""),
        ("source_ref", ""),
        ("revision", " "),
        ("document_id", 12),
        ("document_id", b"document"),
        ("revision", 1.2),
        ("revision", True),
        ("revision", " rev-a"),
        ("visibility", "private"),
        ("status", "published"),
        ("language", ""),
        ("language", "Arabic"),
        ("unexpected", "value"),
        ("effective_from", "2026-01-01T00:00:00"),
        ("effective_from", datetime(2026, 1, 1)),
        ("effective_from", 1767225600),
        ("effective_from", "1767225600"),
        ("effective_until", "2027-01-01T00:00:00"),
        ("effective_until", "2026-01-01T00:00:00Z"),
        ("effective_until", "2026-01-01T02:00:00+02:00"),
        ("effective_until", "2025-12-31T23:59:59Z"),
    ],
)
def test_invalid_values_fail_without_identifier_coercion(
    metadata_payload: dict[str, object], field: str, value: object
) -> None:
    metadata_payload[field] = value
    with pytest.raises(ValidationError):
        DocumentMetadata.model_validate(metadata_payload)


@pytest.mark.parametrize(
    "applicability",
    [
        None,
        {},
        {"kind": "all_versions", "platforms": ["android"]},
        {"kind": "version_independent", "platforms": []},
        {"kind": "version_independent", "platforms": ["desktop"]},
        {"kind": "version_independent", "platforms": ["ios", "ios"]},
        {"kind": "version_independent", "platforms": ["ios"], "releases": []},
        {"kind": "specific_releases", "releases": []},
        {"kind": "specific_releases", "releases": [{"version": "1.0"}]},
        {"kind": "specific_releases", "releases": [{"platform": "android"}]},
        {"kind": "specific_releases", "releases": [{"platform": "desktop", "version": "1"}]},
        {"kind": "specific_releases", "releases": [{"platform": "ios", "version": 1.0}]},
        {"kind": "specific_releases", "releases": [{"platform": "ios", "version": ""}]},
        {"kind": "specific_releases", "releases": [{"platform": "ios", "version": " 1"}]},
        {
            "kind": "specific_releases",
            "releases": [{"platform": "ios", "version": "1", "latest": True}],
        },
        {
            "kind": "specific_releases",
            "releases": [{"platform": "ios", "version": "1"}] * 2,
        },
        {
            "kind": "specific_releases",
            "platforms": ["android"],
            "releases": [{"platform": "ios", "version": "1"}],
        },
    ],
)
def test_ambiguous_duplicate_or_contradictory_applicability_is_invalid(
    metadata_payload: dict[str, object], applicability: object
) -> None:
    metadata_payload["applicability"] = applicability
    with pytest.raises(ValidationError):
        DocumentMetadata.model_validate(metadata_payload)


def test_version_and_revision_identifiers_are_preserved(
    metadata_payload: dict[str, object],
) -> None:
    metadata_payload["revision"] = "0002-review-Z"
    metadata_payload["applicability"] = {
        "kind": "specific_releases",
        "releases": [{"platform": "ios", "version": "01.0-BETA"}],
    }
    serialized = DocumentMetadata.model_validate(metadata_payload).model_dump(mode="json")
    assert serialized["revision"] == "0002-review-Z"
    assert serialized["applicability"]["releases"][0]["version"] == "01.0-BETA"


def test_source_reference_is_an_opaque_identifier(metadata_payload: dict[str, object]) -> None:
    metadata_payload["source_ref"] = "https://example.invalid/not-fetched"
    assert (
        DocumentMetadata.model_validate(metadata_payload).source_ref
        == metadata_payload["source_ref"]
    )


def test_validated_metadata_and_nested_applicability_are_frozen(metadata: DocumentMetadata) -> None:
    for target, field in [(metadata, "visibility"), (metadata.applicability, "kind")]:
        with pytest.raises(ValidationError, match="frozen"):
            setattr(target, field, "changed")


def test_aware_datetime_input_is_valid(metadata_payload: dict[str, object]) -> None:
    metadata_payload["effective_from"] = datetime(2026, 1, 1, tzinfo=UTC)
    assert DocumentMetadata.model_validate(metadata_payload).effective_from.tzinfo is UTC


def test_timestamp_offsets_preserve_the_instant_and_serialize_as_utc(
    metadata_payload: dict[str, object],
) -> None:
    metadata_payload["effective_from"] = "2026-01-01T02:00:00+02:00"
    metadata = DocumentMetadata.model_validate(metadata_payload)
    assert metadata.effective_from == datetime(2026, 1, 1, tzinfo=UTC)
    assert metadata.model_dump(mode="json")["effective_from"] == "2026-01-01T00:00:00Z"


def test_authoring_template_requires_explicit_values() -> None:
    with pytest.raises(ValidationError):
        DocumentMetadata.model_validate_json(
            (EXAMPLES / "authoring.template.json").read_text(encoding="utf-8")
        )
