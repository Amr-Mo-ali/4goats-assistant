"""Reproducible synthetic evaluation; reference mode or harness-owned real PostgreSQL."""

import argparse
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, cast

from fourgoats_assistant.chunk_ingestion import (
    ChunkSet,
    ChunkSetIneligible,
    IngestionReceipt,
    require_published,
)
from fourgoats_assistant.chunk_read_budget import ChunkReadBudget
from fourgoats_assistant.document_artifact import build_document_artifact
from fourgoats_assistant.document_chunking import ChunkingConfig
from fourgoats_assistant.document_eligibility import RequestContext, evaluate_eligibility
from fourgoats_assistant.document_metadata import DocumentMetadata, Platform
from fourgoats_assistant.lexical_retrieval import (
    GuardedChunkReader,
    LexicalRetrieval,
    RetrievalRequest,
    RetrievalResult,
    RevisionScope,
)
from fourgoats_assistant.publication import PublicationRecord, PublicationState, RevisionIdentity
from fourgoats_assistant.search_analysis import ANALYZER_VERSION, RANKER_VERSION

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples" / "retrieval"
CONFIG = ChunkingConfig(160, 40)
AT = datetime(2026, 6, 1, tzinfo=UTC)


def corpus() -> tuple[PublicationRecord, ...]:
    payload = json.loads((DATA / "corpus.json").read_bytes())
    base = DocumentMetadata.model_validate_json(
        (ROOT / "examples/documents/product.metadata.json").read_bytes()
    )
    records = []
    for item in payload["documents"]:
        if "fixture" in item:
            directory = ROOT / "examples/documents"
            metadata = DocumentMetadata.model_validate_json(
                (directory / (item["fixture"] + ".metadata.json")).read_bytes()
            )
            content = (directory / (item["fixture"] + ".md")).read_bytes()
        else:
            applicability = (
                {
                    "kind": "version_independent",
                    "platforms": [item.get("platform", "android"), "ios", "website"],
                }
                if "platform" not in item
                else {"kind": "version_independent", "platforms": [item["platform"]]}
            )
            if "version" in item:
                applicability = {
                    "kind": "specific_releases",
                    "releases": [{"platform": item["platform"], "version": item["version"]}],
                }
            metadata = DocumentMetadata.model_validate(
                base.model_dump()
                | {
                    "document_id": item["id"],
                    "revision": "rev-a",
                    "source_ref": "synthetic:retrieval:" + item["id"],
                    "applicability": applicability,
                    "effective_from": item.get("effective_from", "2026-01-01T00:00:00Z"),
                    "effective_until": item.get("effective_until"),
                }
            )
            content = item["text"].encode("utf-8")
        withdrawn = item.get("withdrawn", False)
        records.append(
            PublicationRecord(
                "synthetic-eval:" + metadata.document_id,
                build_document_artifact(metadata, content),
                "synthetic-eval-publisher",
                datetime(2026, 1, 1, tzinfo=UTC),
                PublicationState.WITHDRAWN if withdrawn else PublicationState.PUBLISHED,
                "synthetic-eval-withdrawer" if withdrawn else None,
                AT if withdrawn else None,
            )
        )
    return tuple(records)


class ReferenceReader:
    """Explicit evaluation double, never a claim of PostgreSQL verification."""

    def __init__(self, records: tuple[PublicationRecord, ...]) -> None:
        self.records = {record.revision_identity: record for record in records}

    def read_eligible_chunk_set(
        self,
        identity: RevisionIdentity,
        configuration_id: str,
        context: RequestContext,
        *,
        now: datetime,
        budget: ChunkReadBudget | None = None,
    ) -> IngestionReceipt:
        from fourgoats_assistant.chunk_ingestion import ChunkSetNotFound

        source = require_published(self.records.get(identity))
        decision = evaluate_eligibility(source.artifact.metadata, context, now=now)
        if not decision.eligible:
            raise ChunkSetIneligible(decision.reason)
        if configuration_id != CONFIG.configuration_id:
            raise ChunkSetNotFound()
        return IngestionReceipt(ChunkSet(source, CONFIG), AT)


@dataclass(frozen=True, slots=True)
class CaseResult:
    name: str
    query: str
    relevant: tuple[RevisionIdentity, ...]
    ranked: tuple[RevisionIdentity, ...]
    status: str
    recall: float | None
    reciprocal_rank: float | None
    citations: tuple[str, ...]


def revision_metrics(
    ranked: tuple[RevisionIdentity, ...], relevant: tuple[RevisionIdentity, ...]
) -> tuple[float | None, float | None]:
    if not relevant:
        return None, None
    hits = set(ranked) & set(relevant)
    reciprocal = next(
        (1 / rank for rank, identity in enumerate(ranked, 1) if identity in relevant), 0.0
    )
    return len(hits) / len(set(relevant)), reciprocal


class RetrievalOperation(Protocol):
    def retrieve(self, request: RetrievalRequest) -> RetrievalResult: ...


def evaluate(
    reader: GuardedChunkReader,
    records: tuple[PublicationRecord, ...],
    *,
    k: int = 3,
    retriever_factory: Callable[
        [GuardedChunkReader, RevisionScope], RetrievalOperation
    ] = LexicalRetrieval,
) -> tuple[CaseResult, ...]:
    labels = json.loads((DATA / "questions.json").read_bytes())
    by_id = {record.artifact.metadata.document_id: record for record in records}
    results = []
    for case in labels["cases"]:
        relevant = tuple(
            RevisionIdentity(label["id"], label["revision"]) for label in case["relevant"]
        )
        for label in case["relevant"]:
            source = by_id[label["id"]]
            assert source.revision_identity == RevisionIdentity(label["id"], label["revision"])
            assert label["support"] in source.artifact.content.decode("utf-8")
        revisions = tuple(
            record.revision_identity
            for record in records
            if "scope" not in case or record.artifact.metadata.document_id in case["scope"]
        )
        context = RequestContext(
            platform=Platform(case.get("platform", "android")), version=case.get("version")
        )
        result = retriever_factory(reader, RevisionScope(revisions)).retrieve(
            RetrievalRequest(
                case["query"],
                context,
                datetime.fromisoformat(labels["now"]),
                CONFIG.configuration_id,
                k,
            )
        )
        ranked = tuple(passage.publication.revision_identity for passage in result.passages)
        recall, reciprocal = revision_metrics(ranked, relevant)
        citations = tuple(
            f"{passage.chunk.document_id}/{passage.chunk.revision} "
            f"[{passage.chunk.start_byte},{passage.chunk.end_byte}) {passage.chunk.chunk_id}"
            for passage in result.passages
        )
        results.append(
            CaseResult(
                case["id"],
                case["query"],
                relevant,
                ranked,
                result.status.value,
                recall,
                reciprocal,
                citations,
            )
        )
    return tuple(results)


def report(
    results: tuple[CaseResult, ...], records: tuple[PublicationRecord, ...], *, mode: str
) -> str:
    from fourgoats_assistant.document_chunking import _identity

    corpus_id = _identity(
        [
            [
                record.artifact.metadata.model_dump(mode="json"),
                record.artifact.content_sha256,
                record.state.value,
            ]
            for record in records
        ]
    )
    label_id = hashlib.sha256((DATA / "questions.json").read_bytes()).hexdigest()
    answerable = [result for result in results if result.recall is not None]
    unanswerable = [result for result in results if result.recall is None]
    recall = sum(cast(float, result.recall) for result in answerable) / len(answerable)
    mrr = sum(cast(float, result.reciprocal_rank) for result in answerable) / len(answerable)
    false_positive = sum(bool(result.ranked) for result in unanswerable)
    lines = [
        "# Synthetic retrieval evaluation — Step 05A",
        "",
        f"Execution: **{mode}**. No real product facts or real-corpus quality claim.",
        "",
        f"Corpus identity: `{corpus_id}`",
        f"Label file SHA-256: `{label_id}`",
        f"Analyzer: `{ANALYZER_VERSION}`; ranker: `{RANKER_VERSION}`",
        f"Chunk config: `{CONFIG.configuration_id}` (160 code points, overlap 40).",
        "",
        f"At k=3: macro document-revision Recall@3 **{recall:.4f}**, "
        f"MRR@3 **{mrr:.4f}** over {len(answerable)} answerable cases.",
        f"No-relevant-document cases: {len(unanswerable)}; "
        f"cases returning false positives: **{false_positive}**. "
        "Excluded from Recall/MRR denominators.",
        "",
        "Metrics use top-three passage ranks. Revision hits are deduplicated for recall; "
        "repeated overlapping passages never add relevance. "
        "MRR uses the first relevant passage rank.",
        "",
        "| Case | Query | Relevant revisions | Ranked revisions | Recall@3 | RR@3 | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for result in results:
        relevant = (
            ", ".join(
                identity.document_id + "/" + identity.revision for identity in result.relevant
            )
            or "none"
        )
        ranked = (
            ", ".join(identity.document_id + "/" + identity.revision for identity in result.ranked)
            or "none"
        )
        recall_value = result.recall if result.recall is not None else "n/a"
        reciprocal_value = result.reciprocal_rank if result.reciprocal_rank is not None else "n/a"
        lines.append(
            f"| {result.name} | {result.query} | {relevant} | {ranked} | "
            f"{recall_value} | {reciprocal_value} | {result.status} |"
        )
    lines += ["", "## Misses and false positives", ""]
    for result in results:
        if (result.recall is not None and result.recall < 1) or (
            result.recall is None and result.ranked
        ):
            lines.append(
                f"- {result.name}: query `{result.query}`; relevant={len(result.relevant)}, "
                f"returned={len(result.ranked)}. "
                "Lexical evidence is insufficient to judge answerability."
            )
    lines += ["", "## Source-lineage example", ""]
    example = next(result for result in results if result.name == "mixed-code")
    lines += [
        f"Query: `{example.query}`",
        *[f"- {citation}" for citation in example.citations],
        "",
        "Labels were authored independently of scores, with supporting quotations checked "
        "against source bytes. Paraphrase misses and unsupported-question lexical false "
        "positives are retained. Synthetic results require validation on approved real "
        "documents and held-out user questions.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        help="Write the English report; otherwise print UTF-8 JSON-escaped text.",
    )
    parser.add_argument(
        "--postgres", action="store_true", help="Require the disposable PostgreSQL harness marker."
    )
    args = parser.parse_args()
    records = corpus()
    if args.postgres:
        from fourgoats_assistant.chunk_ingestion import ChunkIngestionService
        from fourgoats_assistant.postgres_chunks import PostgresChunkSetCatalog
        from tests.postgres_support import isolated_catalog

        with isolated_catalog() as catalog:
            for record in records:
                published = replace(
                    record, state=PublicationState.PUBLISHED, withdrawn_by=None, withdrawn_at=None
                )
                assert catalog.compare_exchange(record.revision_identity, None, published)
                ChunkIngestionService(PostgresChunkSetCatalog(catalog)).ingest(
                    record.revision_identity, CONFIG, now=AT
                )
                if record.state is PublicationState.WITHDRAWN:
                    assert catalog.compare_exchange(record.revision_identity, published, record)
            results = evaluate(PostgresChunkSetCatalog(catalog), records)
            assert results == evaluate(ReferenceReader(records), records)
            content = report(results, records, mode="real harness-owned PostgreSQL 17.11")
    else:
        content = report(
            evaluate(ReferenceReader(records), records),
            records,
            mode="reference double (no database)",
        )
    if args.output:
        args.output.write_text(content, encoding="utf-8")
    else:
        print(content.encode("ascii", errors="backslashreplace").decode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
