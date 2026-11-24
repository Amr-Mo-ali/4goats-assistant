import json
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone
from typing import cast
from unittest.mock import MagicMock

import pytest

from fourgoats_assistant.chunk_ingestion import (
    ChunkIngestionService,
    ChunkSet,
    ChunkSetStorage,
    IngestionReceipt,
    SourceNotAdmissible,
    SourceNotFound,
    SourceUnavailable,
)
from fourgoats_assistant.document_artifact import build_document_artifact
from fourgoats_assistant.document_chunking import ChunkingConfig, chunk_document
from fourgoats_assistant.document_metadata import DocumentMetadata
from fourgoats_assistant.postgres_chunks import (
    InvalidStoredChunkSet,
    UnsupportedStoredChunker,
    _chunk_rows,
    _decode,
    _manifest,
    _StoredSet,
)
from fourgoats_assistant.publication import (
    InvalidPublicationTime,
    PublicationRecord,
    PublicationState,
    RevisionIdentity,
)

NOW = datetime(2026, 6, 1, tzinfo=UTC)


@pytest.fixture
def proposal(metadata: DocumentMetadata) -> ChunkSet:
    source = PublicationRecord(
        "synthetic-publication\x00\ud800",
        build_document_artifact(metadata, "نص e\u0301🙂\r\nsynthetic\x00 text".encode()),
        "synthetic-publisher",
        NOW,
    )
    return ChunkSet(source, ChunkingConfig(7, 2))


def stored(proposal: ChunkSet) -> _StoredSet:
    return _StoredSet(
        (proposal.ingestion_id, proposal.config.configuration_id, _manifest(proposal), NOW),
        _chunk_rows(proposal),
    )


def test_authoritative_input_precedes_chunking_and_finalization(proposal: ChunkSet) -> None:
    storage = MagicMock(spec=ChunkSetStorage)
    storage.get_source.return_value = proposal.source
    receipt = IngestionReceipt(proposal, NOW)
    storage.finalize.return_value = receipt
    service = ChunkIngestionService(cast(ChunkSetStorage, storage))
    identity = proposal.source.revision_identity
    assert service.ingest(identity, proposal.config, now=NOW) == receipt
    storage.get_source.assert_called_once_with(identity)
    storage.finalize.assert_called_once_with(proposal, now=NOW)
    assert proposal.chunks == chunk_document(proposal.source.artifact, proposal.config)


@pytest.mark.parametrize("kind", ["unknown", "withdrawn", "internal", "draft"])
def test_rejected_sources_never_finalize(proposal: ChunkSet, kind: str) -> None:
    source: PublicationRecord | None = proposal.source
    error: type[Exception]
    if kind == "unknown":
        source, error = None, SourceNotFound
    elif kind == "withdrawn":
        source = replace(
            proposal.source, state=PublicationState.WITHDRAWN, withdrawn_by="test", withdrawn_at=NOW
        )
        error = SourceUnavailable
    else:
        values = {"visibility": "internal"} if kind == "internal" else {"status": "draft"}
        metadata = DocumentMetadata.model_validate(
            proposal.source.artifact.metadata.model_dump() | values
        )
        source = replace(proposal.source, artifact=build_document_artifact(metadata, b"synthetic"))
        error = SourceNotAdmissible
    storage = MagicMock(spec=ChunkSetStorage)
    storage.get_source.return_value = source
    with pytest.raises(error):
        ChunkIngestionService(storage).ingest(
            proposal.source.revision_identity, proposal.config, now=NOW
        )
    storage.finalize.assert_not_called()


def test_manifest_binding_and_immutable_receipt(proposal: ChunkSet) -> None:
    receipt = _decode(stored(proposal), proposal.source)
    assert receipt == IngestionReceipt(proposal, NOW)
    assert receipt.chunk_set.expected_chunk_count == len(proposal.chunks)
    assert receipt.chunk_set.chunk_ids == tuple(chunk.chunk_id for chunk in proposal.chunks)
    assert _manifest(proposal) == _manifest(ChunkSet(proposal.source, proposal.config))
    changed = replace(proposal.source, published_by="other")
    assert ChunkSet(changed, proposal.config).ingestion_id == proposal.ingestion_id
    assert _manifest(ChunkSet(changed, proposal.config)) != _manifest(proposal)
    for target, name in [
        (receipt, "ingested_at"),
        (proposal, "chunks"),
        (proposal.config, "algorithm"),
    ]:
        with pytest.raises(FrozenInstanceError):
            setattr(target, name, None)


@pytest.mark.parametrize("change", ["publication", "revision", "config"])
def test_ingestion_identity_scopes_publication_revision_and_configuration(
    proposal: ChunkSet, change: str
) -> None:
    source, config = proposal.source, proposal.config
    if change == "publication":
        source = replace(source, publication_id="other")
    elif change == "revision":
        metadata = DocumentMetadata.model_validate(
            source.artifact.metadata.model_dump() | {"revision": "other"}
        )
        source = replace(
            source, artifact=build_document_artifact(metadata, source.artifact.content)
        )
    else:
        config = ChunkingConfig(8, 2)
    assert ChunkSet(source, config).ingestion_id != proposal.ingestion_id


@pytest.mark.parametrize(
    "corruption",
    [
        "missing",
        "extra",
        "text",
        "offset",
        "id",
        "ordering",
        "json",
        "deep_json",
        "count",
        "config",
        "audit",
    ],
)
def test_rehydration_detects_corruption_without_retaining_raw_errors(
    proposal: ChunkSet, corruption: str
) -> None:
    original = stored(proposal)
    header, rows = list(original.header), list(original.chunks)
    if corruption == "missing":
        rows.pop()
    elif corruption == "extra":
        rows.append(rows[-1])
    elif corruption in {"text", "offset", "id"}:
        row = list(rows[0])
        index, value = {
            "text": (4, b"SYNTHETIC_PRIVATE_BODY"),
            "offset": (1, 1),
            "id": (3, "0" * 64),
        }[corruption]
        row[index] = value
        rows[0] = tuple(row)
    elif corruption == "ordering":
        rows.reverse()
    elif corruption == "json":
        header[2] = b'{"SYNTHETIC_PRIVATE_BODY"'
    elif corruption == "deep_json":
        header[2] = b"[" * 10000 + b'"SYNTHETIC_PRIVATE_BODY"' + b"]" * 10000
    elif corruption == "audit":
        header[3] = datetime(2026, 1, 1)
    else:
        manifest = json.loads(_manifest(proposal))
        if corruption == "count":
            manifest[3] += 1
        else:
            manifest[2][2] = True
        header[2] = json.dumps(manifest).encode()
    with pytest.raises(InvalidStoredChunkSet) as error:
        _decode(_StoredSet(tuple(header), tuple(rows)), proposal.source)
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert "SYNTHETIC_PRIVATE_BODY" not in repr(error.value)
    assert not vars(error.value)
    assert not hasattr(error.value, "errors")


@pytest.mark.parametrize("field", [0, 1])
def test_unsupported_algorithm_is_not_relabelled(proposal: ChunkSet, field: int) -> None:
    original = stored(proposal)
    manifest = json.loads(_manifest(proposal))
    manifest[2][field] = "unsupported"
    header = (*original.header[:2], json.dumps(manifest).encode(), NOW)
    with pytest.raises(UnsupportedStoredChunker) as error:
        _decode(_StoredSet(header, original.chunks), proposal.source)
    assert error.value.__context__ is None and error.value.__cause__ is None


@pytest.mark.parametrize(
    "instant", [datetime(2026, 1, 1), datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=1)))]
)
def test_invalid_audit_time_precedes_storage(instant: datetime) -> None:
    storage = MagicMock(spec=ChunkSetStorage)
    with pytest.raises(InvalidPublicationTime):
        ChunkIngestionService(storage).ingest(
            RevisionIdentity("test", "rev"), ChunkingConfig(), now=instant
        )
    storage.get_source.assert_not_called()
