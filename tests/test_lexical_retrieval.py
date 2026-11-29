from dataclasses import FrozenInstanceError, replace
from datetime import datetime
from math import log
from typing import cast
from unittest.mock import MagicMock

import pytest

from fourgoats_assistant.modules.knowledge._adapters._database import Connection
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    SCHEMA_VERSION,
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import PostgresChunkSetCatalog
from fourgoats_assistant.modules.knowledge.contracts import (
    CatalogStorageError,
    ChunkReadBudget,
    ChunkReadBudgetExceeded,
    IngestionReceipt,
    Platform,
    RequestContext,
    RevisionIdentity,
    SourceNotFound,
)
from fourgoats_assistant.modules.retrieval._domain.lexical import analyze, bm25_scores
from fourgoats_assistant.modules.retrieval.api import LexicalRetrieval
from fourgoats_assistant.modules.retrieval.contracts import (
    InvalidRetrievalInput,
    RetrievalLimits,
    RetrievalRequest,
    RetrievalStatus,
    RevisionScope,
)
from scripts.retrieval_evaluation import (
    AT,
    CONFIG,
    ReferenceReader,
    corpus,
    evaluate,
    revision_metrics,
)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("LATIN Case", ("latin", "case")),
        ("أَعِدْ مُحَاوَلَةَ إتـصال", ("اعد", "محاولة", "اتصال")),
        ("آ ٱ إلى على", ("ا", "ا", "الي", "علي")),
        ("مدرسة هدى ي ؤ ئ", ("مدرسة", "هدي", "ي", "ؤ", "ئ")),
        ("FG-UPLOAD-٠٤٢ E_CONN_12 １２ café", ("fg-upload-042", "e_conn_12", "12", "café")),
        ("a--b _a a_ b-", ("a", "b", "a", "a", "b")),
        ("?!🙂—", ()),
    ],
)
def test_analyzer_documented_behavior(text: str, expected: tuple[str, ...]) -> None:
    assert analyze(text) == expected
    assert analyze(" ".join(expected)) == expected


def test_bm25_hand_calculation_tf_idf_length_and_repetition() -> None:
    docs = (("a", "a"), ("a", "b"))
    scores = bm25_scores(("a",), docs)
    assert scores == pytest.approx((log(1.2) * 2 * 2.2 / 3.2, log(1.2)))
    assert bm25_scores(("a", "a"), docs) == scores
    assert bm25_scores(("b",), docs)[1] == pytest.approx(log(2))
    short, long = bm25_scores(("a",), (("a",), ("a", "b", "c", "d")))
    assert short > long
    assert bm25_scores(("missing",), docs) == (0, 0)
    assert bm25_scores((), docs) == (0, 0)
    assert bm25_scores(("a",), ((), ())) == (0, 0)
    assert bm25_scores(("a",), ()) == ()
    assert bm25_scores(("a",), ((), ("a",)))[0] == 0


def request(query: str = "FG-UPLOAD-042", top_k: int = 3) -> RetrievalRequest:
    return RetrievalRequest(
        query, RequestContext(platform=Platform.ANDROID), AT, CONFIG.configuration_id, top_k
    )


def test_retrieval_determinism_lineage_scope_and_immutability() -> None:
    records = corpus()
    scope = RevisionScope(tuple(record.revision_identity for record in records))
    reader = ReferenceReader(records)
    result = LexicalRetrieval(reader, scope).retrieve(request())
    assert result.status is RetrievalStatus.MATCHES
    assert result == LexicalRetrieval(
        reader, RevisionScope(tuple(reversed(scope.revisions)))
    ).retrieve(request())
    passage = result.passages[0]
    assert passage.chunk.document_id == "synthetic-upload"
    source = passage.publication.artifact
    assert (
        source.content[passage.chunk.start_byte : passage.chunk.end_byte].decode()
        == passage.chunk.text
    )
    assert passage.publication.revision_identity == RevisionIdentity(
        passage.chunk.document_id, passage.chunk.revision
    )
    assert passage.ingestion_id and passage.chunk.content_sha256 == source.content_sha256
    assert passage.rank == 1 and passage.score > 0
    for obj, name in [
        (result, "status"),
        (passage, "score"),
        (scope, "revisions"),
        (request(), "query"),
    ]:
        with pytest.raises(FrozenInstanceError):
            setattr(obj, name, None)
    allowed = RevisionScope((RevisionIdentity("synthetic-profile", "rev-a"),))
    assert not LexicalRetrieval(reader, allowed).retrieve(request()).passages


def test_ties_are_independent_of_scope_order() -> None:
    first = corpus()[0]
    from fourgoats_assistant.modules.knowledge.contracts import (
        DocumentMetadata,
        build_document_artifact,
    )

    metadata = DocumentMetadata.model_validate(
        first.artifact.metadata.model_dump() | {"document_id": "aaa-tie"}
    )
    other = replace(
        first,
        artifact=build_document_artifact(metadata, first.artifact.content),
        publication_id="tie",
    )
    records = first, other
    result = LexicalRetrieval(
        ReferenceReader(records), RevisionScope(tuple(r.revision_identity for r in records))
    ).retrieve(request("صورة"))
    assert [item.chunk.document_id for item in result.passages] == ["aaa-tie", "synthetic-profile"]


@pytest.mark.parametrize("query", ["", "   ", "?!🙂"])
def test_invalid_queries(query: str) -> None:
    records = corpus()
    with pytest.raises(InvalidRetrievalInput) as error:
        LexicalRetrieval(
            ReferenceReader(records), RevisionScope((records[0].revision_identity,))
        ).retrieve(request(query))
    assert error.value.__context__ is None and not vars(error.value)


@pytest.mark.parametrize("value", [True, False, 0, -1, 2.0, "2", None])
def test_top_k_rejects_invalid_numeric_types(value: object) -> None:
    with pytest.raises(InvalidRetrievalInput):
        request(top_k=cast(int, value))


@pytest.mark.parametrize("name", list(RetrievalLimits.__dataclass_fields__))
@pytest.mark.parametrize("value", [0, -1, True, 1.0])
def test_limits_reject_invalid_types(name: str, value: object) -> None:
    with pytest.raises(InvalidRetrievalInput):
        RetrievalLimits(**{name: cast(int, value)})


def test_scope_query_and_top_k_bounds_precede_storage() -> None:
    records = corpus()
    identity = records[0].revision_identity
    for revisions in [(), (identity, identity), (identity, records[1].revision_identity)]:
        with pytest.raises(InvalidRetrievalInput):
            RevisionScope(revisions, RetrievalLimits(max_revisions=1))
    scope = RevisionScope((identity,), RetrievalLimits(max_query_characters=3, max_top_k=1))

    class NoReads(ReferenceReader):
        def read_eligible_chunk_set(
            self,
            identity: RevisionIdentity,
            configuration_id: str,
            context: RequestContext,
            *,
            now: datetime,
            budget: ChunkReadBudget | None = None,
        ) -> IngestionReceipt:
            raise AssertionError("invalid request reached storage")

    for req in [request("abcd", 1), request("abc", 2)]:
        with pytest.raises(InvalidRetrievalInput):
            LexicalRetrieval(NoReads(records), scope).retrieve(req)
    with pytest.raises(InvalidRetrievalInput) as error:
        replace(request(), now=datetime(2026, 1, 1))
    assert error.value.__context__ is None
    with pytest.raises(InvalidRetrievalInput):
        replace(request(), configuration_id="not-a-digest")


def test_empty_corpus_and_no_matches_are_distinct() -> None:
    records = corpus()
    withdrawn = next(
        record
        for record in records
        if record.artifact.metadata.document_id == "synthetic-withdrawn"
    )
    result = LexicalRetrieval(
        ReferenceReader(records), RevisionScope((withdrawn.revision_identity,))
    ).retrieve(request())
    assert result.status is RetrievalStatus.NO_ELIGIBLE_CORPUS
    result = LexicalRetrieval(
        ReferenceReader(records), RevisionScope((records[0].revision_identity,))
    ).retrieve(request("absentword"))
    assert result.status is RetrievalStatus.NO_LEXICAL_MATCHES


def test_storage_errors_are_not_empty_results() -> None:
    records = corpus()

    class Broken(ReferenceReader):
        def read_eligible_chunk_set(
            self,
            identity: RevisionIdentity,
            configuration_id: str,
            context: RequestContext,
            *,
            now: datetime,
            budget: ChunkReadBudget | None = None,
        ) -> IngestionReceipt:
            raise CatalogStorageError()

    with pytest.raises(CatalogStorageError):
        LexicalRetrieval(Broken(records), RevisionScope((records[0].revision_identity,))).retrieve(
            request()
        )


def test_budget_reservation_never_silently_truncates() -> None:
    budget = ChunkReadBudget(3, 2, 4, 5, 6)
    budget.reserve(source_bytes=3, chunks=2, text_bytes=4, record_bytes=5, window_characters=6)
    for name in ["source_bytes", "chunks", "text_bytes", "record_bytes", "window_characters"]:
        with pytest.raises(ChunkReadBudgetExceeded):
            budget.reserve(**{name: 1})


def test_absent_budget_preflight_stops_before_source_loading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = MagicMock()
    connection.execute.return_value.fetchone.side_effect = [(SCHEMA_VERSION,), None]
    publications = PostgresPublicationCatalog(lambda: cast(Connection, connection))
    read = MagicMock(side_effect=AssertionError("unreserved source read after absent preflight"))
    monkeypatch.setattr(publications, "_read", read)
    budget = ChunkReadBudget(1, 1, 1, 1)
    with pytest.raises(SourceNotFound) as error:
        PostgresChunkSetCatalog(publications).read_eligible_chunk_set(
            RevisionIdentity("synthetic-missing", "rev-a"),
            CONFIG.configuration_id,
            RequestContext(platform=Platform.ANDROID),
            now=AT,
            budget=budget,
        )
    read.assert_not_called()
    assert budget.source_bytes == budget.record_bytes == 0
    assert error.value.__context__ is None
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_evaluation_metrics_deduplicate_revision_relevance_without_quality_assertions() -> None:
    a, b = RevisionIdentity("a", "r"), RevisionIdentity("b", "r")
    assert revision_metrics((a, a, a), (a, b)) == (0.5, 1)
    assert revision_metrics((b, a, a), (a,)) == (1, 0.5)
    assert revision_metrics((), (a,)) == (0, 0)
    assert revision_metrics((a,), ()) == (None, None)
    records = corpus()
    outcomes = evaluate(ReferenceReader(records), records)
    assert len(outcomes) == 18
    assert evaluate(ReferenceReader(records), records) == outcomes
