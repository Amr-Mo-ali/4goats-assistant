import unicodedata
from dataclasses import FrozenInstanceError
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import cast

import pytest

from fourgoats_assistant import document_chunking
from fourgoats_assistant.document_artifact import DocumentArtifact, build_document_artifact
from fourgoats_assistant.document_chunking import ChunkingConfig, DocumentChunk, chunk_document
from fourgoats_assistant.document_metadata import DocumentMetadata

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "documents"


def assert_lineage(
    artifact: DocumentArtifact, config: ChunkingConfig, chunks: tuple[DocumentChunk, ...]
) -> None:
    assert isinstance(chunks, tuple) and chunks
    assert [chunk.ordinal for chunk in chunks] == list(range(len(chunks)))
    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)
    covered: set[int] = set()
    for chunk in chunks:
        assert chunk.document_id == artifact.metadata.document_id
        assert chunk.revision == artifact.metadata.revision
        assert chunk.source_ref == artifact.metadata.source_ref
        assert chunk.content_sha256 == artifact.content_sha256
        assert chunk.config == config
        assert chunk.config.algorithm == "character-window"
        assert chunk.config.algorithm_version == "1"
        assert 0 <= chunk.start_byte < chunk.end_byte <= len(artifact.content)
        assert artifact.content[chunk.start_byte : chunk.end_byte].decode("utf-8") == chunk.text
        assert chunk.text.strip() and 0 < len(chunk.text) <= config.max_characters
        assert len(chunk.chunk_id) == 64
        assert all(character in "0123456789abcdef" for character in chunk.chunk_id)
        covered.update(range(chunk.start_byte, chunk.end_byte))
    # Check coverage against the source independently, not against generated window positions.
    offset = 0
    for character in artifact.content.decode("utf-8"):
        end = offset + len(character.encode("utf-8"))
        if not character.isspace():
            assert all(byte in covered for byte in range(offset, end))
        offset = end
    assert [chunk.start_byte for chunk in chunks] == sorted(chunk.start_byte for chunk in chunks)


@pytest.mark.parametrize(
    "text",
    [
        "هذا نص عربي اصطناعي للاختبار فقط.",
        "نص عربي with synthetic English 42.",
        "ا\u0654 أ e\u0301 é 🙂𐍈 👩\u200d💻",
        "# Heading\n\n```text\na long line\n```\n",
        "# Heading\r\n\r\nline\r\n",
        "uninterrupted" * 20,
        " \t\r\nA" + " \u2003\u00a0" * 12 + "ب\n\t ",
        "A\x00B\ufeffC\u200bD",
    ],
)
@pytest.mark.parametrize("limits", [(1, 0), (7, 0), (7, 3), (7, 6)])
def test_source_slices_size_and_nonwhitespace_coverage(
    metadata: DocumentMetadata, text: str, limits: tuple[int, int]
) -> None:
    artifact = build_document_artifact(metadata, text.encode("utf-8"))
    config = ChunkingConfig(*limits)
    assert_lineage(artifact, config, chunk_document(artifact, config))


@pytest.mark.parametrize("name", ["product", "mobile-release", "internal-support"])
def test_existing_synthetic_fixtures_and_input_ownership(name: str) -> None:
    source = (EXAMPLES / f"{name}.md").read_bytes()
    metadata = DocumentMetadata.model_validate_json(
        (EXAMPLES / f"{name}.metadata.json").read_bytes()
    )
    metadata_before = metadata.model_dump_json()
    artifact = build_document_artifact(metadata, source)
    digest_before = artifact.content_sha256
    config = ChunkingConfig(80, 20)
    assert_lineage(artifact, config, chunk_document(artifact, config))
    assert artifact.content is source and artifact.metadata is metadata
    assert artifact.content_sha256 == digest_before
    assert metadata.model_dump_json() == metadata_before


@pytest.mark.parametrize("length", [1, 3, 4, 5, 8, 9])
@pytest.mark.parametrize("overlap", [0, 1, 3])
def test_length_and_overlap_boundaries(
    metadata: DocumentMetadata, length: int, overlap: int
) -> None:
    source = "abcdefghijkl"[:length]
    artifact = build_document_artifact(metadata, source.encode())
    config = ChunkingConfig(4, overlap)
    chunks = chunk_document(artifact, config)
    assert_lineage(artifact, config, chunks)
    assert chunks[0].start_byte == 0 and chunks[-1].end_byte == len(artifact.content)
    if length <= config.max_characters:
        assert len(chunks) == 1 and chunks[0].text == source
    for previous, current in zip(chunks, chunks[1:], strict=False):
        assert len(previous.text) == config.max_characters
        assert previous.end_byte - current.start_byte == overlap
        if overlap:
            assert previous.text[-overlap:] == current.text[:overlap]
    if overlap == 0:
        assert "".join(chunk.text for chunk in chunks) == source
    # Stop once a window reaches EOF; do not emit redundant contained tails.
    assert all(chunk.end_byte < len(artifact.content) for chunk in chunks[:-1])


def test_whitespace_windows_are_skipped_without_shifting_or_trimming(
    metadata: DocumentMetadata,
) -> None:
    artifact = build_document_artifact(metadata, b"A        B")
    config = ChunkingConfig(3, 1)
    chunks = chunk_document(artifact, config)
    assert [(chunk.ordinal, chunk.start_byte, chunk.end_byte, chunk.text) for chunk in chunks] == [
        (0, 0, 3, "A  "),
        (1, 8, 10, " B"),
    ]
    assert_lineage(artifact, config, chunks)


def test_code_points_can_separate_combining_marks_and_crlf(metadata: DocumentMetadata) -> None:
    source = "ا\u0654🙂\r\nB"
    chunks = chunk_document(
        build_document_artifact(metadata, source.encode()), ChunkingConfig(1, 0)
    )
    # Whitespace is skipped; the combining mark stays a distinct non-whitespace source slice.
    assert [chunk.text for chunk in chunks] == ["ا", "\u0654", "🙂", "B"]
    assert [(chunk.start_byte, chunk.end_byte) for chunk in chunks] == [
        (0, 2),
        (2, 4),
        (4, 8),
        (10, 11),
    ]


def test_line_endings_and_unicode_forms_remain_distinct(metadata: DocumentMetadata) -> None:
    decomposed = "ا\u0654"
    sources = ["A\nB", "A\r\nB", decomposed, unicodedata.normalize("NFC", decomposed)]
    outputs = [
        chunk_document(build_document_artifact(metadata, source.encode()), ChunkingConfig(20, 0))
        for source in sources
    ]
    assert [chunks[0].text for chunks in outputs] == sources
    assert len({chunks[0].chunk_id for chunks in outputs}) == len(sources)


def test_determinism_across_fresh_artifact_and_config_construction(
    metadata: DocumentMetadata,
) -> None:
    content = "نص synthetic repeated text 🙂".encode()
    first = chunk_document(build_document_artifact(metadata, content), ChunkingConfig(7, 2))
    recreated_metadata = DocumentMetadata.model_validate_json(metadata.model_dump_json())
    second = chunk_document(
        build_document_artifact(recreated_metadata, content), ChunkingConfig(7, 2)
    )
    assert first == second
    assert tuple(chunk.chunk_id for chunk in first) == tuple(chunk.chunk_id for chunk in second)


@pytest.mark.parametrize(
    "changes",
    [
        {"document_id": "synthetic-other"},
        {"revision": "rev-b"},
        {"source_ref": "synthetic:other-source"},
    ],
)
def test_lineage_identity_changes_with_document_revision_and_source(
    metadata: DocumentMetadata, changes: dict[str, object]
) -> None:
    config = ChunkingConfig(4, 1)
    other = DocumentMetadata.model_validate(metadata.model_dump() | changes)
    first = chunk_document(build_document_artifact(metadata, b"abcdefgh"), config)
    second = chunk_document(build_document_artifact(other, b"abcdefgh"), config)
    assert {chunk.chunk_id for chunk in first}.isdisjoint(chunk.chunk_id for chunk in second)


def test_changed_source_changes_even_unchanged_passage_ids(metadata: DocumentMetadata) -> None:
    config = ChunkingConfig(4, 0)
    first = chunk_document(build_document_artifact(metadata, b"abcdEFGH"), config)
    second = chunk_document(build_document_artifact(metadata, b"abcdWXYZ"), config)
    assert first[0].text == second[0].text
    assert first[0].chunk_id != second[0].chunk_id


def test_configuration_changes_identity_even_when_intervals_are_equal(
    metadata: DocumentMetadata,
) -> None:
    artifact = build_document_artifact(metadata, b"abc")
    configs = [ChunkingConfig(4, 0), ChunkingConfig(5, 0), ChunkingConfig(4, 1)]
    outputs = [chunk_document(artifact, config)[0] for config in configs]
    assert all(chunk.text == "abc" and chunk.start_byte == 0 for chunk in outputs)
    assert len({chunk.config.configuration_id for chunk in outputs}) == len(configs)
    assert len({chunk.chunk_id for chunk in outputs}) == len(configs)


@pytest.mark.parametrize("constant", ["CHUNKER_ALGORITHM", "CHUNKER_VERSION"])
def test_algorithm_version_is_captured_in_config_and_changes_identity(
    metadata: DocumentMetadata, monkeypatch: pytest.MonkeyPatch, constant: str
) -> None:
    artifact = build_document_artifact(metadata, b"abc")
    original = ChunkingConfig(4, 0)
    first = chunk_document(artifact, original)[0]
    # Simulate a future implementation release without exposing a selectable fake algorithm.
    monkeypatch.setattr(document_chunking, constant, "future-version")
    future = ChunkingConfig(4, 0)
    second = chunk_document(artifact, future)[0]
    assert first.text == second.text
    assert original.algorithm == "character-window" and original.algorithm_version == "1"
    assert original.configuration_id != future.configuration_id
    assert first.chunk_id != second.chunk_id


def test_identity_encoding_distinguishes_ambiguous_delimiter_pairs(
    metadata: DocumentMetadata,
) -> None:
    config = ChunkingConfig(4, 0)
    pairs = [("left|middle", "right"), ("left", "middle|right")]
    chunks = [
        chunk_document(
            build_document_artifact(
                DocumentMetadata.model_validate(
                    metadata.model_dump() | {"document_id": document, "revision": revision}
                ),
                b"abc",
            ),
            config,
        )[0]
        for document, revision in pairs
    ]
    assert "|".join(pairs[0]) == "|".join(pairs[1])
    assert chunks[0].chunk_id != chunks[1].chunk_id


def test_identical_passages_at_different_intervals_have_distinct_ids(
    metadata: DocumentMetadata,
) -> None:
    artifact = build_document_artifact(metadata, b"abcabc")
    config = ChunkingConfig(3, 0)
    chunks = chunk_document(artifact, config)
    assert chunks[0].text == chunks[1].text
    assert chunks[0].chunk_id != chunks[1].chunk_id
    # Isolate the interval from the ordinal: both are part of the identity contract.
    same_ordinal = DocumentChunk(artifact, config, chunks[0].ordinal, 3, 6)
    assert chunks[0].chunk_id != same_ordinal.chunk_id


def test_outputs_and_nested_configuration_are_immutable(metadata: DocumentMetadata) -> None:
    artifact = build_document_artifact(metadata, b"abc")
    chunks = chunk_document(artifact, ChunkingConfig(4, 0))
    for target, attribute, value in [
        (chunks[0], "text", "changed"),
        (chunks[0], "chunk_id", "changed"),
        (chunks[0], "start_byte", 1),
        (chunks[0], "config", ChunkingConfig(5, 0)),
        (chunks[0].config, "max_characters", 5),
        (chunks[0].config, "algorithm_version", "changed"),
        (chunks[0].config, "configuration_id", "changed"),
    ]:
        with pytest.raises(FrozenInstanceError):
            setattr(target, attribute, value)
    with pytest.raises(TypeError):
        chunks[0] = chunks[0]  # type: ignore[index]


@pytest.mark.parametrize("maximum", [0, -1, True, False, 4.0, "4", None, Decimal(4), Fraction(4)])
def test_invalid_maximum_is_rejected(maximum: object) -> None:
    with pytest.raises(ValueError, match="max_characters must be a positive integer"):
        ChunkingConfig(cast(int, maximum), 0)


@pytest.mark.parametrize(
    "overlap", [-1, 4, 5, True, False, 0.0, "0", None, Decimal(0), Fraction(0)]
)
def test_invalid_overlap_is_rejected(overlap: object) -> None:
    with pytest.raises(ValueError, match="overlap_characters must be an integer"):
        ChunkingConfig(4, cast(int, overlap))


def test_requires_explicit_validated_inputs(metadata: DocumentMetadata) -> None:
    artifact = build_document_artifact(metadata, b"abc")
    with pytest.raises(TypeError, match="validated DocumentArtifact"):
        chunk_document(cast(DocumentArtifact, b"abc"), ChunkingConfig())
    with pytest.raises(TypeError, match="validated ChunkingConfig"):
        chunk_document(artifact, cast(ChunkingConfig, {"max_characters": 4}))
    with pytest.raises(TypeError):
        chunk_document(artifact)  # type: ignore[call-arg]


@pytest.mark.parametrize("offsets", [(-1, 2), (0, 0), (2, 1), (0, 100), (True, 2), (0, 1.5)])
def test_direct_chunk_construction_rejects_invalid_offsets(
    metadata: DocumentMetadata, offsets: tuple[object, object]
) -> None:
    artifact = build_document_artifact(metadata, b"abc")
    with pytest.raises(ValueError, match="chunk offsets"):
        DocumentChunk(artifact, ChunkingConfig(), 0, cast(int, offsets[0]), cast(int, offsets[1]))


@pytest.mark.parametrize("ordinal", [-1, True, 0.0])
def test_direct_chunk_construction_rejects_invalid_ordinal(
    metadata: DocumentMetadata, ordinal: object
) -> None:
    with pytest.raises(ValueError, match="ordinal"):
        DocumentChunk(
            build_document_artifact(metadata, b"abc"), ChunkingConfig(), cast(int, ordinal), 0, 3
        )


def test_direct_chunk_construction_validates_source_without_exposing_body(
    metadata: DocumentMetadata, caplog: pytest.LogCaptureFixture
) -> None:
    artifact = build_document_artifact(metadata, "🙂SYNTHETIC_PRIVATE_BODY  ".encode())
    for config, start, end, message in [
        (ChunkingConfig(), 1, 5, "UTF-8 code-point boundaries"),
        (ChunkingConfig(), len(artifact.content) - 2, len(artifact.content), "whitespace-only"),
        (ChunkingConfig(1, 0), 0, len(artifact.content), "exceeds max_characters"),
    ]:
        with pytest.raises(ValueError, match=message) as error:
            DocumentChunk(artifact, config, 0, start, end)
        assert error.value.__context__ is None and error.value.__cause__ is None
        assert "SYNTHETIC_PRIVATE_BODY" not in repr(error.value)
    chunk = chunk_document(artifact, ChunkingConfig())[0]
    assert "SYNTHETIC_PRIVATE_BODY" not in repr(chunk)
    assert not caplog.records
