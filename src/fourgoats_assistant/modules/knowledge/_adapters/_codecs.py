"""Private, unchanged publication persistence encodings."""

import json
from datetime import datetime
from typing import cast

from fourgoats_assistant.modules.knowledge._adapters._database import Row
from fourgoats_assistant.modules.knowledge.contracts import (
    DocumentMetadata,
    InvalidStoredPublication,
    PublicationError,
    PublicationRecord,
    PublicationState,
    RevisionIdentity,
    build_document_artifact,
)


def _json_bytes(value: object) -> bytes:
    # ASCII JSON escapes preserve NUL and surrogate code points unsupported by PG text/JSONB.
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def identity_bytes(identity: RevisionIdentity) -> bytes:
    return _json_bytes([identity.document_id, identity.revision])


def _text(value: object) -> str:
    if not isinstance(value, bytes):
        raise ValueError("invalid encoded text")
    decoded: object = json.loads(value)
    if not isinstance(decoded, str):
        raise ValueError("invalid encoded text")
    return decoded


def _record_values(record: PublicationRecord) -> Row:
    return (
        _json_bytes(record.artifact.metadata.model_dump(mode="json")),
        record.artifact.content,
        record.artifact.content_sha256,
        _json_bytes(record.publication_id),
        _json_bytes(record.published_by),
        record.published_at,
        record.state.value,
        None if record.withdrawn_by is None else _json_bytes(record.withdrawn_by),
        record.withdrawn_at,
    )


def _rehydrate(row: Row, identity: RevisionIdentity) -> PublicationRecord:
    try:
        metadata_raw, content, digest, publication_id, actor, at, state, by, until = row
        if not isinstance(metadata_raw, bytes) or type(content) is not bytes:
            raise ValueError("invalid binary fields")
        if not isinstance(digest, str) or not isinstance(state, str):
            raise ValueError("invalid stored state")
        metadata = DocumentMetadata.model_validate(json.loads(metadata_raw))
        artifact = build_document_artifact(
            metadata, content, expected_sha256=digest, max_content_bytes=max(1, len(content))
        )
        record = PublicationRecord(
            _text(publication_id),
            artifact,
            _text(actor),
            cast(datetime, at),
            PublicationState(state),
            None if by is None else _text(by),
            cast(datetime | None, until),
        )
        if record.revision_identity != identity:
            raise ValueError("stored metadata identity mismatch")
        return record
    except (ValueError, TypeError, OverflowError, PublicationError):
        pass
    # Never retain a validation error with rejected content or a structured input payload.
    raise InvalidStoredPublication()
