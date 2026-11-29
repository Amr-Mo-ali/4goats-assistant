import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier, Event

import psycopg
import pytest

from fourgoats_assistant.modules.knowledge._adapters._database import Connection
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import (
    PostgresChunkSetCatalog,
    _StoredSet,
)
from fourgoats_assistant.modules.knowledge.api import ChunkIngestionService, PublicationService
from fourgoats_assistant.modules.knowledge.contracts import (
    ChunkSet,
    DocumentMetadata,
    IngestionReceipt,
    PublicationRecord,
    PublicationState,
    RevisionIdentity,
    SourceUnavailable,
)
from tests.postgres.test_ingestion import (
    AUTH,
    CONFIG,
    CONTEXT,
    LATER,
    NOW,
    counts,
    ingestion,
    publish,
)


def named_catalog(schema: str, name: str) -> PostgresPublicationCatalog:
    return PostgresPublicationCatalog(
        lambda: psycopg.connect(connect_timeout=5, application_name=name), schema=schema
    )


def assert_blocked(catalog: PostgresPublicationCatalog, application_name: str) -> None:
    # Observe an actual lock waiter, not elapsed time. Ordering is controlled by events.
    deadline = time.monotonic() + 4

    def waiting(connection: Connection) -> bool:
        return connection.execute(
            "SELECT EXISTS (SELECT 1 FROM pg_stat_activity WHERE application_name=%s "
            "AND cardinality(pg_blocking_pids(pid)) > 0)",
            (application_name,),
        ).fetchone() == (True,)

    while time.monotonic() < deadline:
        if catalog._run(waiting):
            return
    pytest.fail("independent PostgreSQL operation did not wait on the held publication lock")


def test_independent_identical_ingestions_keep_one_set_and_first_audit(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    source = publish(pg_catalog, metadata)
    barrier = Barrier(4)

    class Simultaneous(PostgresChunkSetCatalog):
        def get_source(self, identity: RevisionIdentity) -> PublicationRecord | None:
            snapshot = super().get_source(identity)
            barrier.wait(timeout=10)
            return snapshot

    def ingest(index: int) -> IngestionReceipt:
        store = Simultaneous(PostgresPublicationCatalog(schema=pg_catalog.schema))
        return ChunkIngestionService(store).ingest(
            source.revision_identity, CONFIG, now=NOW + timedelta(seconds=index)
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(ingest, range(4)))
    assert all(receipt == receipts[0] for receipt in receipts)
    assert counts(pg_catalog) == (1, receipts[0].chunk_set.expected_chunk_count)
    assert pg_catalog.get(source.revision_identity) == source


@pytest.mark.parametrize("already_stored", [False, True])
def test_delayed_computed_work_cannot_finalize_after_withdrawal(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata, already_stored: bool
) -> None:
    source = publish(pg_catalog, metadata)
    if already_stored:
        ingestion(pg_catalog).ingest(source.revision_identity, CONFIG, now=NOW)
    before = counts(pg_catalog)
    ready, resume = Event(), Event()

    class Paused(PostgresChunkSetCatalog):
        def finalize(self, proposed: ChunkSet, *, now: datetime) -> IngestionReceipt:
            ready.set()
            assert resume.wait(timeout=10)
            return super().finalize(proposed, now=now)

    service = ChunkIngestionService(Paused(PostgresPublicationCatalog(schema=pg_catalog.schema)))
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(service.ingest, source.revision_identity, CONFIG, now=LATER)
        try:
            assert ready.wait(timeout=10)
            withdrawn = PublicationService(
                PostgresPublicationCatalog(schema=pg_catalog.schema), AUTH
            ).withdraw(metadata.document_id, metadata.revision, actor="withdrawer", now=LATER)
        finally:
            resume.set()
        with pytest.raises(SourceUnavailable):
            future.result(timeout=10)
    assert counts(pg_catalog) == before
    assert pg_catalog.get(source.revision_identity) == withdrawn
    with pytest.raises(SourceUnavailable):
        ingestion(pg_catalog).read_eligible_chunk_set(
            source.revision_identity, CONFIG.configuration_id, CONTEXT, now=LATER
        )


@pytest.mark.parametrize("withdraw_first", [False, True])
def test_withdrawal_and_finalization_coordinate_on_the_same_row(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata, withdraw_first: bool
) -> None:
    source = publish(pg_catalog, metadata)
    locked, resume = Event(), Event()

    class HoldLock(PostgresPublicationCatalog):
        def _read(
            self, connection: Connection, identity: RevisionIdentity, *, lock: bool = False
        ) -> PublicationRecord | None:
            record = super()._read(connection, identity, lock=lock)
            if lock:
                locked.set()
                assert resume.wait(timeout=10)
            return record

    holder = HoldLock(schema=pg_catalog.schema)
    waiter_name = pg_catalog.schema + "_waiter"
    waiter = named_catalog(pg_catalog.schema, waiter_name)

    def withdraw(catalog: PostgresPublicationCatalog) -> PublicationRecord:
        return PublicationService(catalog, AUTH).withdraw(
            metadata.document_id, metadata.revision, actor="withdrawer", now=LATER
        )

    def ingest(catalog: PostgresPublicationCatalog) -> IngestionReceipt:
        return ingestion(catalog).ingest(source.revision_identity, CONFIG, now=NOW)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(withdraw if withdraw_first else ingest, holder)
        try:
            assert locked.wait(timeout=10)
            second = pool.submit(ingest if withdraw_first else withdraw, waiter)
            assert_blocked(pg_catalog, waiter_name)
        finally:
            resume.set()
        if withdraw_first:
            first_result = first.result(timeout=10)
            assert isinstance(first_result, PublicationRecord)
            assert first_result.state is PublicationState.WITHDRAWN
            with pytest.raises(SourceUnavailable):
                second.result(timeout=10)
            assert counts(pg_catalog) == (0, 0)
        else:
            receipt = first.result(timeout=10)
            assert isinstance(receipt, IngestionReceipt)
            withdrawn = second.result(timeout=10)
            assert isinstance(withdrawn, PublicationRecord)
            assert withdrawn.state is PublicationState.WITHDRAWN
            assert counts(pg_catalog) == (1, receipt.chunk_set.expected_chunk_count)
    current = pg_catalog.get(source.revision_identity)
    assert current is not None and current.state is PublicationState.WITHDRAWN
    with pytest.raises(SourceUnavailable):
        ingestion(pg_catalog).read_eligible_chunk_set(
            source.revision_identity, CONFIG.configuration_id, CONTEXT, now=LATER
        )


def test_guarded_read_may_linearize_before_concurrent_withdrawal(
    pg_catalog: PostgresPublicationCatalog, metadata: DocumentMetadata
) -> None:
    source = publish(pg_catalog, metadata)
    receipt = ingestion(pg_catalog).ingest(source.revision_identity, CONFIG, now=NOW)
    loaded, resume = Event(), Event()

    class HoldRead(PostgresChunkSetCatalog):
        def _load(
            self, connection: Connection, identity: RevisionIdentity, configuration_id: str
        ) -> _StoredSet | None:
            value = super()._load(connection, identity, configuration_id)
            loaded.set()
            assert resume.wait(timeout=10)
            return value

    reader = ChunkIngestionService(HoldRead(PostgresPublicationCatalog(schema=pg_catalog.schema)))
    waiter_name = pg_catalog.schema + "_withdraw"
    with ThreadPoolExecutor(max_workers=2) as pool:
        read = pool.submit(
            reader.read_eligible_chunk_set,
            source.revision_identity,
            CONFIG.configuration_id,
            CONTEXT,
            now=NOW,
        )
        try:
            assert loaded.wait(timeout=10)
            withdraw = pool.submit(
                PublicationService(named_catalog(pg_catalog.schema, waiter_name), AUTH).withdraw,
                metadata.document_id,
                metadata.revision,
                actor="withdrawer",
                now=LATER,
            )
            assert_blocked(pg_catalog, waiter_name)
        finally:
            resume.set()
        assert read.result(timeout=10) == receipt
        assert withdraw.result(timeout=10).state is PublicationState.WITHDRAWN
    with pytest.raises(SourceUnavailable):
        ingestion(pg_catalog).read_eligible_chunk_set(
            source.revision_identity, CONFIG.configuration_id, CONTEXT, now=LATER
        )
