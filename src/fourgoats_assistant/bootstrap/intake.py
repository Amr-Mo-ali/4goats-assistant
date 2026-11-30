"""Explicit local intake composition; owner approval is never storage authority."""

import os
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from fourgoats_assistant.bootstrap.source_intake import bounded_read
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import PostgresChunkSetCatalog
from fourgoats_assistant.modules.knowledge.api import ChunkIngestionService, PublicationService
from fourgoats_assistant.modules.knowledge.contracts import (
    ChunkingConfig,
    ChunkSet,
    DocumentArtifact,
    Platform,
    PublicationAuthorization,
    PublicationState,
    RequestContext,
)
from fourgoats_assistant.modules.knowledge.intake_contracts import IntakeBlocked
from fourgoats_assistant.modules.knowledge.ports import GuardedChunkReader

CORPUS_CONFIG = ChunkingConfig(2048, 128)
Identifier = Annotated[str, Field(pattern=r"^[a-z_][a-z0-9_]{0,62}$")]


class IntakeOperator(BaseModel):
    """Trusted operator input, separate from document metadata and process credentials."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)
    target_category: Literal["local_development_intake", "disposable_container_verification"]
    host: Literal["db"]
    port: Literal[5432]
    database: Identifier
    user: Identifier
    schema_name: Identifier = "fourgoats_publications"
    actor: Annotated[str, Field(min_length=1, max_length=200)]
    publishers: tuple[str, ...]
    withdrawers: tuple[str, ...] = ()


def load_operator(path: Path) -> IntakeOperator:
    return IntakeOperator.model_validate_json(bounded_read(path.parent, path.name, 16_000))


def require_operator_target(operator: IntakeOperator) -> None:
    expected = {
        "PGHOST": operator.host,
        "PGPORT": str(operator.port),
        "PGDATABASE": operator.database,
        "PGUSER": operator.user,
    }
    if any(os.environ.get(name) != value for name, value in expected.items()) or any(
        os.environ.get(name) for name in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE")
    ):
        raise IntakeBlocked("operator_target_mismatch")


def compose_intake_services(
    operator: IntakeOperator,
) -> tuple[PublicationService, ChunkIngestionService]:
    require_operator_target(operator)
    catalog = PostgresPublicationCatalog(schema=operator.schema_name)
    return (
        PublicationService(
            catalog,
            PublicationAuthorization(
                frozenset(operator.publishers), frozenset(operator.withdrawers)
            ),
        ),
        ChunkIngestionService(PostgresChunkSetCatalog(catalog)),
    )


def compose_corpus_reader(operator: IntakeOperator) -> GuardedChunkReader:
    require_operator_target(operator)
    return PostgresChunkSetCatalog(PostgresPublicationCatalog(schema=operator.schema_name))


def verify_intake(
    artifacts: tuple[DocumentArtifact, ...],
    publications: PublicationService,
    ingestion: ChunkIngestionService,
    *,
    now: datetime,
) -> list[dict[str, Any]]:
    rows = []
    for artifact in artifacts:
        metadata = artifact.metadata
        record = publications.get_revision(metadata.document_id, metadata.revision)
        if (
            record is None
            or record.state is not PublicationState.PUBLISHED
            or record.artifact.content != artifact.content
            or record.artifact.metadata.model_dump() != metadata.model_dump()
        ):
            raise IntakeBlocked("persisted_publication_mismatch")
        receipt = None
        for platform in Platform:
            current = ingestion.read_eligible_chunk_set(
                record.revision_identity,
                CORPUS_CONFIG.configuration_id,
                RequestContext(platform=platform, version="future-version"),
                now=now,
            )
            if current.chunk_set != ChunkSet(record, CORPUS_CONFIG):
                raise IntakeBlocked("persisted_chunk_binding_mismatch")
            receipt = current
        assert receipt is not None
        rows.append(
            {
                "document_id": metadata.document_id,
                "revision": metadata.revision,
                "content_sha256": artifact.content_sha256,
                "publication_id": record.publication_id,
                "published_by": record.published_by,
                "published_at": record.published_at.isoformat(),
                "effective_from": metadata.effective_from.isoformat(),
                "ingestion_id": receipt.chunk_set.ingestion_id,
                "ingested_at": receipt.ingested_at.isoformat(),
                "chunk_ids": [chunk.chunk_id for chunk in receipt.chunk_set.chunks],
            }
        )
    return rows
