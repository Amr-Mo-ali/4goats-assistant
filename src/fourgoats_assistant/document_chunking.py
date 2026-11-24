"""Pure, versioned character windows over exact UTF-8 sources; no publication authority."""

import hashlib
import json
from dataclasses import InitVar, dataclass, field

from fourgoats_assistant.document_artifact import DocumentArtifact

CHUNKER_ALGORITHM = "character-window"
CHUNKER_VERSION = "1"


def _identity(parts: list[object]) -> str:
    # Domain-tagged, ordered JSON arrays avoid ambiguous delimiter concatenation.
    encoded = json.dumps(parts, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class ChunkingConfig:
    """Validated code-point limits; defaults are development choices, not quality claims.

    Algorithm/version are fixed by this implementation and captured on construction.
    A future behavior change must advance the version, even if limits stay the same.
    """

    max_characters: int = 1000
    overlap_characters: int = 200
    algorithm: str = field(init=False)
    algorithm_version: str = field(init=False)
    configuration_id: str = field(init=False)

    def __post_init__(self) -> None:
        if type(self.max_characters) is not int or self.max_characters <= 0:
            raise ValueError("max_characters must be a positive integer")
        if (
            type(self.overlap_characters) is not int
            or self.overlap_characters < 0
            or self.overlap_characters >= self.max_characters
        ):
            raise ValueError("overlap_characters must be an integer in [0, max_characters)")
        object.__setattr__(self, "algorithm", CHUNKER_ALGORITHM)
        object.__setattr__(self, "algorithm_version", CHUNKER_VERSION)
        object.__setattr__(
            self,
            "configuration_id",
            _identity(
                [
                    "fourgoats.chunking-config",
                    self.algorithm,
                    self.algorithm_version,
                    self.max_characters,
                    self.overlap_characters,
                ]
            ),
        )


@dataclass(frozen=True, slots=True)
class DocumentChunk:
    """Immutable source slice, validated through the same path even on direct construction.

    Offsets are the half-open original-byte interval [start_byte, end_byte).
    The artifact is a construction input, not retained as an output field.
    Ordinals are zero-based; chunk_document assigns contiguous emitted ordinals.
    Lineage and IDs are evidence of a transformation, not approval or availability.
    """

    artifact: InitVar[DocumentArtifact]
    config: ChunkingConfig
    ordinal: int
    start_byte: int
    end_byte: int
    document_id: str = field(init=False)
    revision: str = field(init=False)
    source_ref: str = field(init=False)
    content_sha256: str = field(init=False)
    text: str = field(init=False, repr=False)
    chunk_id: str = field(init=False)

    def __post_init__(self, artifact: DocumentArtifact) -> None:
        if not isinstance(artifact, DocumentArtifact):
            raise TypeError("artifact must be a validated DocumentArtifact instance")
        if not isinstance(self.config, ChunkingConfig):
            raise TypeError("config must be a validated ChunkingConfig instance")
        if type(self.ordinal) is not int or self.ordinal < 0:
            raise ValueError("ordinal must be a nonnegative integer")
        if (
            type(self.start_byte) is not int
            or type(self.end_byte) is not int
            or not 0 <= self.start_byte < self.end_byte <= len(artifact.content)
        ):
            raise ValueError("chunk offsets must define a nonempty interval within the source")
        text: str | None
        try:
            text = artifact.content[self.start_byte : self.end_byte].decode("utf-8")
        except UnicodeDecodeError:
            text = None
        # Decoder exceptions retain the source; raise only after leaving the handler.
        if text is None:
            raise ValueError("chunk offsets must lie on UTF-8 code-point boundaries")
        if not text.strip():
            raise ValueError("chunk text must not be empty or whitespace-only")
        if len(text) > self.config.max_characters:
            raise ValueError("chunk text exceeds max_characters")
        object.__setattr__(self, "document_id", artifact.metadata.document_id)
        object.__setattr__(self, "revision", artifact.metadata.revision)
        object.__setattr__(self, "source_ref", artifact.metadata.source_ref)
        object.__setattr__(self, "content_sha256", artifact.content_sha256)
        object.__setattr__(self, "text", text)
        object.__setattr__(
            self,
            "chunk_id",
            _identity(
                [
                    "fourgoats.document-chunk",
                    self.document_id,
                    self.revision,
                    self.source_ref,
                    self.content_sha256,
                    self.config.configuration_id,
                    self.ordinal,
                    self.start_byte,
                    self.end_byte,
                ]
            ),
        )


def chunk_document(artifact: DocumentArtifact, config: ChunkingConfig) -> tuple[DocumentChunk, ...]:
    """Return deterministic source windows without I/O, normalization, or eligibility checks.

    Advance by max_characters - overlap_characters until a window reaches EOF.
    Skip whitespace-only windows without trimming or shifting other windows.
    Unicode code points are not graphemes or model tokens; Markdown is plain text.
    """
    if not isinstance(artifact, DocumentArtifact):
        raise TypeError("artifact must be a validated DocumentArtifact instance")
    if not isinstance(config, ChunkingConfig):
        raise TypeError("config must be a validated ChunkingConfig instance")
    text = artifact.content.decode("utf-8")
    # Validated UTF-8: every non-continuation byte starts exactly one code point.
    # Build this index once, rather than repeatedly encoding document prefixes.
    byte_offsets = [i for i, byte in enumerate(artifact.content) if byte & 0xC0 != 0x80]
    byte_offsets.append(len(artifact.content))
    chunks: list[DocumentChunk] = []
    step = config.max_characters - config.overlap_characters
    for start in range(0, len(text), step):
        end = min(start + config.max_characters, len(text))
        if text[start:end].strip():
            chunks.append(
                DocumentChunk(artifact, config, len(chunks), byte_offsets[start], byte_offsets[end])
            )
        if end == len(text):
            break
    return tuple(chunks)
