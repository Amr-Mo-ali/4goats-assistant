from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime
from threading import Event

import psycopg
import pytest
from psycopg import sql

from fourgoats_assistant.modules.knowledge._adapters._database import Connection
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import (
    InvalidStoredChunkSet,
    PostgresChunkSetCatalog,
)
from fourgoats_assistant.modules.knowledge.api import ChunkIngestionService, PublicationService
from fourgoats_assistant.modules.knowledge.contracts import (
    CatalogStorageError,
    ChunkingConfig,
    ChunkReadBudget,
    ChunkReadBudgetExceeded,
    DocumentMetadata,
    IngestionReceipt,
    PublicationRecord,
    RequestContext,
    RevisionIdentity,
    SourceNotFound,
    build_document_artifact,
)
from fourgoats_assistant.modules.retrieval.api import LexicalRetrieval
from fourgoats_assistant.modules.retrieval.contracts import (
    RetrievalLimits,
    RetrievalRequest,
    RetrievalResult,
    RetrievalStatus,
    RevisionScope,
)
from scripts.retrieval_evaluation import CONFIG, ReferenceReader, corpus, evaluate
from tests.postgres.test_ingestion import AUTH, CONTEXT, LATER, NOW


def prepare(
    catalog: PostgresPublicationCatalog,
    metadata: DocumentMetadata,
    *,
    identity: str,
    text: str,
    config: ChunkingConfig = CONFIG,
) -> IngestionReceipt:
    data = DocumentMetadata.model_validate(metadata.model_dump() | {"document_id": identity})
    published = PublicationService(catalog, AUTH).publish(
        build_document_artifact(data, text.encode()), actor="publisher", now=NOW
    )
    return ChunkIngestionService(PostgresChunkSetCatalog(catalog)).ingest(
        published.revision_identity, config, now=NOW
    )


def search(
    store: PostgresChunkSetCatalog,
    ids: tuple[RevisionIdentity, ...],
    *,
    config: ChunkingConfig = CONFIG,
    limits: RetrievalLimits | None = None,
    query: str = "needle",
    k: int = 1,
) -> RetrievalResult:
    return LexicalRetrieval(store, RevisionScope(ids, limits or RetrievalLimits())).retrieve(
        RetrievalRequest(query, CONTEXT, NOW, config.configuration_id, k)
    )


def test_persisted_retrieval_filters_ineligible_before_statistics(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    good = prepare(pg_catalog, metadata, identity="good", text="needle synthetic eligible passage")
    bad_metadata = DocumentMetadata.model_validate(
        metadata.model_dump()
        | {"applicability": {"kind": "version_independent", "platforms": ["ios"]}}
    )
    bad = prepare(pg_catalog, bad_metadata, identity="bad", text="needle " * 20)
    store = PostgresChunkSetCatalog(PostgresPublicationCatalog(schema=pg_catalog.schema))
    good_id, bad_id = (
        good.chunk_set.source.revision_identity,
        bad.chunk_set.source.revision_identity,
    )
    both = search(store, (bad_id, good_id), k=3)
    only = search(store, (good_id,), k=3)
    assert both == only and len(both.passages) == 1
    passage = both.passages[0]
    assert passage.ingestion_id == good.chunk_set.ingestion_id
    assert passage.publication == good.chunk_set.source
    assert passage.chunk.text == "needle synthetic eligible passage"
    assert (
        passage.publication.artifact.content[
            passage.chunk.start_byte : passage.chunk.end_byte
        ].decode()
        == passage.chunk.text
    )


def test_configuration_is_exact_and_unavailable_does_not_fill_slots(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    first = prepare(
        pg_catalog, metadata, identity="first", text="needle long synthetic passage " * 4
    )
    identity = first.chunk_set.source.revision_identity
    other_config = ChunkingConfig(20, 0)
    other = ChunkIngestionService(PostgresChunkSetCatalog(pg_catalog)).ingest(
        identity, other_config, now=NOW
    )
    store = PostgresChunkSetCatalog(pg_catalog)
    selected = search(store, (identity,), config=other_config, k=3)
    assert selected.passages and all(
        item.ingestion_id == other.chunk_set.ingestion_id for item in selected.passages
    )
    absent = search(store, (identity,), config=ChunkingConfig(21, 0))
    assert absent.status is RetrievalStatus.NO_ELIGIBLE_CORPUS
    PublicationService(pg_catalog, AUTH).withdraw(
        identity.document_id, identity.revision, actor="withdrawer", now=LATER
    )
    assert search(store, (identity,)).status is RetrievalStatus.NO_ELIGIBLE_CORPUS


def test_withdrawal_between_loading_and_final_validation_refills_top_k(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    first = prepare(pg_catalog, metadata, identity="a-first", text="needle")
    second = prepare(
        pg_catalog, metadata, identity="b-second", text="needle synthetic fallback extra words"
    )
    ready, resume = Event(), Event()
    identity = first.chunk_set.source.revision_identity

    class PauseRecheck(PostgresChunkSetCatalog):
        calls = 0

        def read_eligible_chunk_set(
            self,
            key: RevisionIdentity,
            configuration_id: str,
            context: RequestContext,
            *,
            now: datetime,
            budget: ChunkReadBudget | None = None,
        ) -> IngestionReceipt:
            if key == identity:
                self.calls += 1
                if self.calls == 2:
                    ready.set()
                    assert resume.wait(timeout=10)
            return super().read_eligible_chunk_set(
                key, configuration_id, context, now=now, budget=budget
            )

    reader = PauseRecheck(PostgresPublicationCatalog(schema=pg_catalog.schema))
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(search, reader, (identity, second.chunk_set.source.revision_identity))
        try:
            assert ready.wait(timeout=10)
            withdrawn = PublicationService(
                PostgresPublicationCatalog(schema=pg_catalog.schema), AUTH
            ).withdraw(identity.document_id, identity.revision, actor="withdrawer", now=LATER)
        finally:
            resume.set()
        result = future.result(timeout=10)
    assert len(result.passages) == 1
    assert result.passages[0].chunk.document_id == "b-second"
    assert pg_catalog.get(identity) == withdrawn
    assert reader.calls == 2


@pytest.mark.parametrize(
    "field",
    [
        "max_source_bytes",
        "max_chunks",
        "max_text_bytes",
        "max_record_bytes",
        "max_window_characters",
    ],
)
def test_budget_exhaustion_never_returns_a_truncated_corpus(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata, field: str
) -> None:
    receipt = prepare(
        pg_catalog, metadata, identity="budget", text="needle " * 30, config=ChunkingConfig(20, 10)
    )
    limits = replace(RetrievalLimits(), **{field: 1})
    with pytest.raises(ChunkReadBudgetExceeded) as error:
        search(
            PostgresChunkSetCatalog(pg_catalog),
            (receipt.chunk_set.source.revision_identity,),
            limits=limits,
            config=ChunkingConfig(20, 10),
        )
    assert error.value.__context__ is None and not vars(error.value)


def test_cumulative_budget_includes_final_recheck(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    receipt = prepare(pg_catalog, metadata, identity="budget", text="needle")
    limits = replace(RetrievalLimits(), max_source_bytes=6)
    with pytest.raises(ChunkReadBudgetExceeded):
        search(
            PostgresChunkSetCatalog(pg_catalog),
            (receipt.chunk_set.source.revision_identity,),
            limits=limits,
        )


def test_concurrent_publication_after_absent_preflight_cannot_bypass_budget(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    ready, resume = Event(), Event()
    identity = RevisionIdentity("concurrent-publication", metadata.revision)
    budget = ChunkReadBudget(1, 2000, 4 * 1024 * 1024, 4 * 1024 * 1024)

    class PauseAbsentPreflight(PostgresChunkSetCatalog):
        def _reserve_source(
            self, connection: Connection, key: RevisionIdentity, allowance: ChunkReadBudget
        ) -> None:
            try:
                super()._reserve_source(connection, key, allowance)
            finally:
                # Release the independent publisher even when absence is correctly rejected.
                ready.set()
                assert resume.wait(timeout=10)

    reader = PauseAbsentPreflight(PostgresPublicationCatalog(schema=pg_catalog.schema))
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(
            reader.read_eligible_chunk_set,
            identity,
            CONFIG.configuration_id,
            CONTEXT,
            now=NOW,
            budget=budget,
        )
        try:
            assert ready.wait(timeout=10)
            receipt = prepare(
                PostgresPublicationCatalog(schema=pg_catalog.schema),
                metadata,
                identity=identity.document_id,
                text="needle synthetic source larger than one byte",
            )
        finally:
            resume.set()
        with pytest.raises(SourceNotFound) as error:
            future.result(timeout=10)
    assert error.value.__context__ is None
    assert budget.source_bytes == budget.record_bytes == budget.chunks == 0
    assert pg_catalog.get(identity) == receipt.chunk_set.source
    # A subsequent operation sees the publication, then enforces the source-size limit.
    with pytest.raises(ChunkReadBudgetExceeded):
        PostgresChunkSetCatalog(pg_catalog).read_eligible_chunk_set(
            identity,
            CONFIG.configuration_id,
            CONTEXT,
            now=NOW,
            budget=ChunkReadBudget(1, 2000, 4 * 1024 * 1024, 4 * 1024 * 1024),
        )


def test_oversized_source_is_rejected_before_rehydration(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    receipt = prepare(pg_catalog, metadata, identity="budget", text="needle")

    class NoRehydrate(PostgresPublicationCatalog):
        def _read(
            self, connection: Connection, identity: RevisionIdentity, *, lock: bool = False
        ) -> PublicationRecord | None:
            raise AssertionError("oversized source reached rehydration")

    with pytest.raises(ChunkReadBudgetExceeded):
        search(
            PostgresChunkSetCatalog(NoRehydrate(schema=pg_catalog.schema)),
            (receipt.chunk_set.source.revision_identity,),
            limits=replace(RetrievalLimits(), max_source_bytes=1),
        )


@pytest.mark.parametrize("failure", ["corrupt", "driver"])
def test_storage_failure_or_corruption_is_not_no_matches(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata, failure: str
) -> None:
    receipt = prepare(pg_catalog, metadata, identity="failure", text="needle")
    catalog = pg_catalog
    if failure == "corrupt":

        def corrupt(connection: Connection) -> None:
            connection.execute(
                sql.SQL("UPDATE {} SET text=%s").format(
                    sql.Identifier(pg_catalog.schema, "document_chunks")
                ),
                (b"SYNTHETIC_PRIVATE_BODY",),
            )

        pg_catalog._run(corrupt)
    else:

        def broken() -> Connection:
            raise psycopg.OperationalError("SYNTHETIC_PRIVATE_DSN")

        catalog = PostgresPublicationCatalog(broken, schema=pg_catalog.schema)
    expected = InvalidStoredChunkSet if failure == "corrupt" else CatalogStorageError
    with pytest.raises(expected) as error:
        search(
            PostgresChunkSetCatalog(catalog),
            (receipt.chunk_set.source.revision_identity,),
            query="nonmatching",
        )
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert "SYNTHETIC_PRIVATE" not in repr(error.value)


def test_persisted_evaluation_reproduces_reference_outcomes(
    pg_catalog: PostgresPublicationCatalog,
) -> None:
    from dataclasses import replace

    from fourgoats_assistant.modules.knowledge.contracts import PublicationState

    records = corpus()
    for record in records:
        published = replace(
            record, state=PublicationState.PUBLISHED, withdrawn_by=None, withdrawn_at=None
        )
        assert pg_catalog.compare_exchange(record.revision_identity, None, published)
        ChunkIngestionService(PostgresChunkSetCatalog(pg_catalog)).ingest(
            record.revision_identity, CONFIG, now=NOW
        )
        if record.state is PublicationState.WITHDRAWN:
            assert pg_catalog.compare_exchange(record.revision_identity, published, record)
    assert evaluate(PostgresChunkSetCatalog(pg_catalog), records) == evaluate(
        ReferenceReader(records), records
    )
