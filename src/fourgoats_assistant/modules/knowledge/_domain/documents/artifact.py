"""Bind validated metadata to exact UTF-8 source bytes; no I/O or publishing authority."""

import hashlib
import re
from codecs import BOM_UTF8
from dataclasses import InitVar, dataclass, field

from fourgoats_assistant.modules.knowledge._domain.documents.metadata import DocumentMetadata

# Development guardrail, not an approved product content-size policy.
DEFAULT_MAX_CONTENT_BYTES = 1024 * 1024


@dataclass(frozen=True, slots=True)
class DocumentArtifact:
    """An immutable in-memory artifact, not a trusted publication record.

    Construction validates content and computes the digest even when called directly.
    Metadata must already be validated; it is retained without reconstruction.
    """

    metadata: DocumentMetadata
    content: bytes = field(repr=False)
    content_sha256: str = field(init=False)
    expected_sha256: InitVar[str | None] = None
    max_content_bytes: InitVar[int] = DEFAULT_MAX_CONTENT_BYTES

    def __post_init__(self, expected_sha256: str | None, max_content_bytes: int) -> None:
        if not isinstance(self.metadata, DocumentMetadata):
            raise TypeError("metadata must be a validated DocumentMetadata instance")
        # Reject mutable buffers and implicit encoding/copying of caller input.
        if type(self.content) is not bytes:
            raise TypeError("content must be bytes")
        if type(max_content_bytes) is not int or max_content_bytes <= 0:
            raise ValueError("max_content_bytes must be a positive integer")
        if len(self.content) > max_content_bytes:
            raise ValueError("content exceeds the byte limit")
        if self.content.startswith(BOM_UTF8):
            raise ValueError("content must not start with a UTF-8 BOM")
        text: str | None
        try:
            text = self.content.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            text = None
        # Raise outside the handler: suppressed decoder errors still retain source bytes.
        if text is None:
            raise ValueError("content must be valid UTF-8")
        if not text.strip():
            raise ValueError("content must not be empty or whitespace-only")
        if expected_sha256 is not None and (
            not isinstance(expected_sha256, str)
            or re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256) is None
        ):
            raise ValueError("expected_sha256 must contain exactly 64 hexadecimal characters")

        digest = hashlib.sha256(self.content).hexdigest()
        if expected_sha256 is not None and digest != expected_sha256.lower():
            raise ValueError("content SHA-256 does not match the expected digest")
        object.__setattr__(self, "content_sha256", digest)


def build_document_artifact(
    metadata: DocumentMetadata,
    content: bytes,
    *,
    expected_sha256: str | None = None,
    max_content_bytes: int = DEFAULT_MAX_CONTENT_BYTES,
) -> DocumentArtifact:
    """Validate UTF-8 text and hash the original bytes without normalizing them.

    Reject a leading UTF-8 BOM. Check byte size before decoding. Expected digests
    accept either hex case; the computed digest is lowercase. No content is logged.
    """
    return DocumentArtifact(
        metadata=metadata,
        content=content,
        expected_sha256=expected_sha256,
        max_content_bytes=max_content_bytes,
    )
