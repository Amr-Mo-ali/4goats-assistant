from __future__ import annotations

import multiprocessing
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from multiprocessing.queues import Queue
from multiprocessing.synchronize import Barrier as ProcessBarrier
from pathlib import Path
from threading import Barrier, Event

import pytest

from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge.api import PublicationService
from fourgoats_assistant.modules.knowledge.contracts import (
    DocumentArtifact,
    DocumentMetadata,
    PublicationAuthorization,
    PublicationRecord,
    PublicationState,
    RevisionConflict,
    RevisionIdentity,
    build_document_artifact,
)
from tests.postgres_support import require_owned_database

NOW = datetime(2026, 6, 1, tzinfo=UTC)
AUTH = PublicationAuthorization(
    frozenset({"publisher"}),
    frozenset({"withdrawer-0", "withdrawer-1", "withdrawer-2", "withdrawer-3"}),
)


def fixture_artifact() -> DocumentArtifact:
    fixtures = Path(__file__).resolve().parents[2] / "examples" / "documents"
    metadata = DocumentMetadata.model_validate_json(
        (fixtures / "product.metadata.json").read_bytes()
    )
    return build_document_artifact(metadata, (fixtures / "product.md").read_bytes())


class SimultaneousCatalog(PostgresPublicationCatalog):
    def __init__(self, schema: str, barrier: Barrier, *, withdrawing: bool = False) -> None:
        super().__init__(schema=schema)
        self._barrier = barrier
        self._withdrawing = withdrawing

    def get(self, identity: RevisionIdentity) -> PublicationRecord | None:
        record = super().get(identity)
        if record is None or (self._withdrawing and record.state is PublicationState.PUBLISHED):
            self._barrier.wait(timeout=10)
        return record


@pytest.mark.parametrize("conflicting", [False, True])
def test_independent_adapters_contend_without_overwriting(
    pg_catalog: PostgresPublicationCatalog, conflicting: bool
) -> None:
    artifact = fixture_artifact()
    barrier = Barrier(4)

    def publish(index: int) -> PublicationRecord | RevisionConflict:
        service = PublicationService(SimultaneousCatalog(pg_catalog.schema, barrier), AUTH)
        candidate = (
            build_document_artifact(artifact.metadata, f"SYNTHETIC contender {index}".encode())
            if conflicting
            else artifact
        )
        try:
            return service.publish(candidate, actor="publisher", now=NOW + timedelta(seconds=index))
        except RevisionConflict as error:
            return error

    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(publish, range(4)))
    records = [item for item in outcomes if isinstance(item, PublicationRecord)]
    if conflicting:
        assert len(records) == 1
        assert sum(isinstance(item, RevisionConflict) for item in outcomes) == 3
    else:
        assert len(records) == 4 and all(record == records[0] for record in records)
    assert pg_catalog.get(records[0].revision_identity) == records[0]


def test_competing_withdrawals_keep_first_committed_audit(
    pg_catalog: PostgresPublicationCatalog,
) -> None:
    artifact = fixture_artifact()
    first = PublicationService(pg_catalog, AUTH).publish(artifact, actor="publisher", now=NOW)
    barrier = Barrier(4)

    def withdraw(index: int) -> PublicationRecord:
        service = PublicationService(
            SimultaneousCatalog(pg_catalog.schema, barrier, withdrawing=True), AUTH
        )
        return service.withdraw(
            first.revision_identity.document_id,
            first.revision_identity.revision,
            actor=f"withdrawer-{index}",
            now=NOW + timedelta(hours=index + 1),
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(withdraw, range(4)))
    assert all(record == outcomes[0] for record in outcomes)
    assert outcomes[0].state is PublicationState.WITHDRAWN
    assert outcomes[0].published_at == first.published_at
    winner = int(str(outcomes[0].withdrawn_by).rsplit("-", 1)[1])
    assert outcomes[0].withdrawn_at == NOW + timedelta(hours=winner + 1)
    assert (
        PostgresPublicationCatalog(schema=pg_catalog.schema).get(first.revision_identity)
        == outcomes[0]
    )


def test_delayed_first_insert_cannot_resurrect_withdrawn_row(
    pg_catalog: PostgresPublicationCatalog,
) -> None:
    entered, resume = Event(), Event()
    artifact = fixture_artifact()

    class PausedInsert(PostgresPublicationCatalog):
        def compare_exchange(
            self,
            identity: RevisionIdentity,
            expected: PublicationRecord | None,
            replacement: PublicationRecord,
        ) -> bool:
            if expected is None:
                entered.set()
                assert resume.wait(timeout=10)
            return super().compare_exchange(identity, expected, replacement)

    delayed = PublicationService(PausedInsert(schema=pg_catalog.schema), AUTH)
    other = PublicationService(PostgresPublicationCatalog(schema=pg_catalog.schema), AUTH)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(delayed.publish, artifact, actor="publisher", now=NOW)
        try:
            assert entered.wait(timeout=10)
            first = other.publish(artifact, actor="publisher", now=NOW + timedelta(seconds=1))
            withdrawn = other.withdraw(
                first.revision_identity.document_id,
                first.revision_identity.revision,
                actor="withdrawer-0",
                now=NOW + timedelta(hours=1),
            )
        finally:
            resume.set()
        assert future.result(timeout=10) == withdrawn
    assert pg_catalog.get(withdrawn.revision_identity) == withdrawn


def process_publish(schema: str, barrier: ProcessBarrier, output: Queue[tuple[int, str]]) -> None:
    require_owned_database()
    artifact = fixture_artifact()

    class ProcessCatalog(PostgresPublicationCatalog):
        def get(self, identity: RevisionIdentity) -> PublicationRecord | None:
            record = super().get(identity)
            if record is None:
                barrier.wait(timeout=15)
            return record

    service = PublicationService(ProcessCatalog(schema=schema), AUTH)
    record = service.publish(artifact, actor="publisher", now=NOW)
    output.put((os.getpid(), record.publication_id))


def test_cross_process_identical_publications_have_one_binding(
    pg_catalog: PostgresPublicationCatalog,
) -> None:
    context = multiprocessing.get_context("spawn")
    barrier = context.Barrier(4)
    output: Queue[tuple[int, str]] = context.Queue()
    processes = [
        context.Process(target=process_publish, args=(pg_catalog.schema, barrier, output))
        for _ in range(4)
    ]
    try:
        for process in processes:
            process.start()
        outcomes = [output.get(timeout=25) for _ in processes]
        for process in processes:
            process.join(timeout=10)
            assert process.exitcode == 0
        assert len({pid for pid, _ in outcomes}) == 4
        assert os.getpid() not in {pid for pid, _ in outcomes}
        assert len({publication_id for _, publication_id in outcomes}) == 1
        artifact = fixture_artifact()
        record = pg_catalog.get(
            RevisionIdentity(artifact.metadata.document_id, artifact.metadata.revision)
        )
        assert record is not None and record.publication_id == outcomes[0][1]
    finally:
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
        output.close()
        output.join_thread()
