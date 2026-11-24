import hashlib
import unicodedata
from codecs import BOM_UTF8
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
from pydantic import ValidationError

from fourgoats_assistant.document_artifact import (
    DEFAULT_MAX_CONTENT_BYTES,
    DocumentArtifact,
    build_document_artifact,
)
from fourgoats_assistant.document_eligibility import (
    EligibilityReason,
    RequestContext,
    evaluate_eligibility,
)
from fourgoats_assistant.document_metadata import (
    DocumentMetadata,
    Platform,
    SpecificReleases,
)

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "documents"
ABC_SHA256 = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


@pytest.mark.parametrize("name", ["product", "mobile-release", "internal-support"])
def test_existing_synthetic_arabic_fixtures_preserve_exact_source_and_metadata(name: str) -> None:
    metadata = DocumentMetadata.model_validate_json(
        (EXAMPLES / f"{name}.metadata.json").read_bytes()
    )
    source = (EXAMPLES / f"{name}.md").read_bytes()
    before = metadata.model_dump_json()
    artifact = build_document_artifact(metadata, source)
    assert "مثال اصطناعي" in artifact.content.decode("utf-8")
    assert artifact.content is source
    assert artifact.metadata is metadata
    assert artifact.metadata.model_dump_json() == before
    assert artifact.content_sha256 == hashlib.sha256(source).hexdigest()


@pytest.mark.parametrize("expected", [None, ABC_SHA256, ABC_SHA256.upper()])
def test_known_sha256_vector_and_optional_expected_digest(
    metadata: DocumentMetadata, expected: str | None
) -> None:
    artifact = build_document_artifact(metadata, b"abc", expected_sha256=expected)
    assert artifact.content_sha256 == ABC_SHA256


def test_line_endings_and_surrounding_whitespace_are_not_normalized(
    metadata: DocumentMetadata,
) -> None:
    sources = [b"# fixture\ntext\n", b"# fixture\r\ntext\r\n", b" # fixture\ntext\n "]
    artifacts = [build_document_artifact(metadata, source) for source in sources]
    assert [artifact.content for artifact in artifacts] == sources
    assert len({artifact.content_sha256 for artifact in artifacts}) == len(sources)


def test_equivalent_unicode_text_keeps_distinct_original_byte_representations(
    metadata: DocumentMetadata,
) -> None:
    composed = "أ"  # U+0623 versus U+0627 followed by U+0654.
    decomposed = unicodedata.normalize("NFD", composed)
    assert composed != decomposed
    assert unicodedata.normalize("NFC", decomposed) == composed
    first = build_document_artifact(metadata, composed.encode("utf-8"))
    second = build_document_artifact(metadata, decomposed.encode("utf-8"))
    assert first.content != second.content
    assert first.content_sha256 != second.content_sha256


@pytest.mark.parametrize("source", [b"", b" \t\r\n", "\u2003\u00a0".encode()])
def test_empty_or_unicode_whitespace_only_content_is_rejected(
    metadata: DocumentMetadata, source: bytes
) -> None:
    with pytest.raises(ValueError, match="empty or whitespace-only"):
        build_document_artifact(metadata, source)


def test_invalid_utf8_is_rejected(metadata: DocumentMetadata) -> None:
    with pytest.raises(ValueError, match="valid UTF-8"):
        build_document_artifact(metadata, b"synthetic text \xff")


@pytest.mark.parametrize("source", [BOM_UTF8, BOM_UTF8 + "نص اصطناعي".encode()])
def test_leading_bom_is_rejected_rather_than_stripped(
    metadata: DocumentMetadata, source: bytes
) -> None:
    with pytest.raises(ValueError, match="must not start with a UTF-8 BOM"):
        build_document_artifact(metadata, source)


def test_embedded_bom_codepoint_is_preserved_as_text(metadata: DocumentMetadata) -> None:
    source = "نص\ufeffاصطناعي".encode()
    assert build_document_artifact(metadata, source).content == source


def test_configured_byte_limit_is_inclusive_and_precedes_decoding(
    metadata: DocumentMetadata,
) -> None:
    source = "نص".encode()
    assert len(source) > len(source.decode("utf-8"))
    assert (
        build_document_artifact(metadata, source, max_content_bytes=len(source)).content == source
    )
    # Exactly one byte over; invalid UTF-8 proves the size check runs first.
    with pytest.raises(ValueError, match="exceeds the byte limit"):
        build_document_artifact(metadata, source + b"\xff", max_content_bytes=len(source))


def test_development_limit_is_enforced_by_default(metadata: DocumentMetadata) -> None:
    source = b"x" * DEFAULT_MAX_CONTENT_BYTES
    assert build_document_artifact(metadata, source).content == source
    with pytest.raises(ValueError, match="exceeds the byte limit"):
        build_document_artifact(metadata, source + b"x")


@pytest.mark.parametrize("limit", [0, -1, True, 2.5])
def test_invalid_limit_configuration_fails(metadata: DocumentMetadata, limit: object) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        build_document_artifact(metadata, b"abc", max_content_bytes=cast(int, limit))


@pytest.mark.parametrize("expected", ["", "0" * 63, "0" * 65, "g" * 64, ABC_SHA256 + "\n"])
def test_malformed_expected_digest_is_rejected(metadata: DocumentMetadata, expected: str) -> None:
    with pytest.raises(ValueError, match="exactly 64 hexadecimal characters"):
        build_document_artifact(metadata, b"abc", expected_sha256=expected)


def test_well_formed_but_wrong_digest_is_rejected(metadata: DocumentMetadata) -> None:
    with pytest.raises(ValueError, match="does not match"):
        build_document_artifact(metadata, b"abc", expected_sha256="0" * 64)


@pytest.mark.parametrize("source", ["text", bytearray(b"text"), memoryview(b"text")])
def test_only_immutable_bytes_are_accepted(metadata: DocumentMetadata, source: object) -> None:
    with pytest.raises(TypeError, match="content must be bytes"):
        build_document_artifact(metadata, cast(bytes, source))


def test_metadata_must_already_be_a_validated_instance() -> None:
    with pytest.raises(TypeError, match="validated DocumentMetadata"):
        build_document_artifact(cast(DocumentMetadata, {}), b"abc")


def test_internal_draft_metadata_is_preserved_without_authorizing_use(
    metadata_payload: dict[str, object],
) -> None:
    metadata = DocumentMetadata.model_validate(
        metadata_payload | {"visibility": "internal", "status": "draft"}
    )
    artifact = build_document_artifact(metadata, "نص اصطناعي داخلي".encode())
    assert artifact.metadata is metadata
    assert artifact.metadata.visibility == "internal"
    assert artifact.metadata.status == "draft"
    assert (
        evaluate_eligibility(
            artifact.metadata,
            RequestContext(platform=Platform.ANDROID),
            now=datetime(2026, 6, 1, tzinfo=UTC),
        ).reason
        is EligibilityReason.NOT_PUBLIC
    )


def test_artifact_and_nested_release_metadata_are_immutable(
    metadata_payload: dict[str, object],
) -> None:
    metadata_payload["applicability"] = {
        "kind": "specific_releases",
        "releases": [{"platform": "android", "version": "demo-1.0"}],
    }
    artifact = build_document_artifact(DocumentMetadata.model_validate(metadata_payload), b"abc")
    for field, value in [("content", b"changed"), ("content_sha256", "0" * 64), ("metadata", None)]:
        with pytest.raises(FrozenInstanceError):
            setattr(artifact, field, value)
    applicability = artifact.metadata.applicability
    assert isinstance(applicability, SpecificReleases)
    assert isinstance(applicability.releases, tuple)
    for target, field in [
        (artifact.metadata, "visibility"),
        (applicability, "releases"),
        (applicability.releases[0], "version"),
    ]:
        with pytest.raises(ValidationError, match="frozen"):
            setattr(target, field, "changed")


def test_direct_artifact_construction_cannot_bypass_content_validation(
    metadata: DocumentMetadata,
) -> None:
    assert DocumentArtifact(metadata, b"abc").content_sha256 == ABC_SHA256
    with pytest.raises(ValueError, match="empty or whitespace-only"):
        DocumentArtifact(metadata, b"")
    with pytest.raises(ValueError, match="does not match"):
        DocumentArtifact(metadata, b"abc", expected_sha256="0" * 64)


def test_errors_and_artifact_repr_do_not_expose_content(
    metadata: DocumentMetadata, caplog: pytest.LogCaptureFixture
) -> None:
    source = b"SYNTHETIC_PRIVATE_BODY"
    cases = [
        (source + b"\xff", None, DEFAULT_MAX_CONTENT_BYTES),
        (source, "not-a-digest", DEFAULT_MAX_CONTENT_BYTES),
        (source, "0" * 64, DEFAULT_MAX_CONTENT_BYTES),
        (source, None, 1),
        (BOM_UTF8 + source, None, DEFAULT_MAX_CONTENT_BYTES),
    ]
    for content, expected, limit in cases:
        with pytest.raises(ValueError) as error:
            build_document_artifact(
                metadata, content, expected_sha256=expected, max_content_bytes=limit
            )
        assert "SYNTHETIC_PRIVATE_BODY" not in str(error.value)
        assert "SYNTHETIC_PRIVATE_BODY" not in repr(error.value)
        assert error.value.__context__ is None
        assert error.value.__cause__ is None
        assert not hasattr(error.value, "errors")
    assert "SYNTHETIC_PRIVATE_BODY" not in repr(build_document_artifact(metadata, source))
    assert not caplog.records


def test_digest_is_content_identity_not_document_or_metadata_identity(
    metadata_payload: dict[str, object],
) -> None:
    first = build_document_artifact(DocumentMetadata.model_validate(metadata_payload), b"abc")
    other_identity = DocumentMetadata.model_validate(
        metadata_payload | {"document_id": "synthetic-other-document", "revision": "different"}
    )
    changed_metadata = DocumentMetadata.model_validate(
        metadata_payload | {"visibility": "internal", "status": "draft"}
    )
    for metadata in [other_identity, changed_metadata]:
        assert build_document_artifact(metadata, b"abc").content_sha256 == first.content_sha256
        assert metadata != first.metadata
    conflicting_revision = build_document_artifact(first.metadata, b"different text")
    assert conflicting_revision.metadata is first.metadata
    assert conflicting_revision.content_sha256 != first.content_sha256
