"""Offline BM25 evaluation of the owner-approved corpus; no model/provider/export work."""

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from fourgoats_assistant.bootstrap.intake import compose_corpus_reader, load_operator
from fourgoats_assistant.bootstrap.source_intake import bounded_read, load_verified_intake
from fourgoats_assistant.modules.knowledge.api import prepare_intake_plan
from fourgoats_assistant.modules.knowledge.contracts import (
    ChunkingConfig,
    ChunkReadBudget,
    ChunkSet,
    ChunkSetIneligible,
    ChunkSetNotFound,
    IngestionReceipt,
    PublicationRecord,
    RequestContext,
    RevisionIdentity,
    evaluate_eligibility,
    require_published,
)
from fourgoats_assistant.modules.knowledge.intake_contracts import IntakePublicationPlan
from fourgoats_assistant.modules.knowledge.ports import GuardedChunkReader
from fourgoats_assistant.modules.retrieval.api import LexicalRetrieval
from fourgoats_assistant.modules.retrieval.contracts import RetrievalRequest, RevisionScope

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ChunkingConfig(2048, 128)


class PreparedCorpusReader:
    """Explicit in-memory reference; this does not establish database persistence."""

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
        source = require_published(self.records.get(identity))
        decision = evaluate_eligibility(source.artifact.metadata, context, now=now)
        if not decision.eligible:
            raise ChunkSetIneligible(decision.reason)
        if configuration_id != CONFIG.configuration_id:
            raise ChunkSetNotFound()
        return IngestionReceipt(ChunkSet(source, CONFIG), source.published_at)


def evaluate_questions(
    reader: GuardedChunkReader,
    scopes: dict[str, RevisionScope],
    questions: list[dict[str, Any]],
    *,
    now: datetime,
) -> dict[str, Any]:
    rows = []
    for case in questions:
        selected_scope = scopes[case["language"]]
        if "scope" in case:
            selected_scope = RevisionScope(tuple(RevisionIdentity(**v) for v in case["scope"]))
        result = LexicalRetrieval(reader, selected_scope).retrieve(
            RetrievalRequest(
                case["question"], RequestContext(**case["context"]), now, CONFIG.configuration_id, 3
            )
        )
        actual = tuple(dict.fromkeys(p.chunk.document_id for p in result.passages))
        expected = set(case["expected_sources"])
        hits = len(expected & set(actual))
        rows.append(
            {
                "id": case["id"],
                "expected_sources": sorted(expected),
                "retrieved_sources": list(actual),
                "retrieval_status": result.status.value,
                "recall_at_3": hits / len(expected) if expected else None,
                "unexpected_match_for_unsupported": bool(actual) and not expected,
            }
        )
    supported = [row for row in rows if row["recall_at_3"] is not None]
    return {
        "question_count": len(rows),
        "supported_mean_recall_at_3": sum(row["recall_at_3"] for row in supported) / len(supported),
        "unsupported_or_scope_false_matches": sum(
            row["unexpected_match_for_unsupported"] for row in rows
        ),
        "cases": rows,
        "semantic_answer_quality": "not_assessed",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "docs/source-intake")
    parser.add_argument("--reader", choices=("reference", "postgres"), default="reference")
    parser.add_argument("--operator-config", type=Path)
    args = parser.parse_args()
    directory = args.data_dir
    manifest = load_verified_intake(args.bundle, directory / "curated-corpus.json")
    plan = IntakePublicationPlan.model_validate_json(
        bounded_read(directory, "publication-plan.json", 250_000)
    )
    artifacts = prepare_intake_plan(manifest, plan)
    now = max(a.metadata.effective_from for a in artifacts)
    records = tuple(
        PublicationRecord("reference:" + a.metadata.document_id, a, "reference-evaluator", now)
        for a in artifacts
    )
    scopes = {
        language: RevisionScope(
            tuple(
                RevisionIdentity(**v)
                for v in json.loads(bounded_read(directory, "scope-" + language + ".json"))
            )
        )
        for language in ("en", "ar")
    }
    assert {identity for scope in scopes.values() for identity in scope.revisions} == {
        record.revision_identity for record in records
    }
    questions = json.loads(bounded_read(directory, "curated-questions.json"))["cases"]
    reader: GuardedChunkReader = PreparedCorpusReader(records)
    if args.reader == "postgres":
        if args.operator_config is None:
            parser.error("--operator-config is required for PostgreSQL")
        reader = compose_corpus_reader(load_operator(args.operator_config))
    report = evaluate_questions(reader, scopes, questions, now=now)
    report["reader"] = args.reader
    report["publication_performed"] = False
    if args.reader == "reference":
        report["runtime"] = "BM25 / prepared-corpus reference reader; no database or model"
        report["published_persistently"] = False
    else:
        report["runtime"] = "BM25 / actual PostgreSQL guarded reads; no model or generation"
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(
        json.dumps(
            {
                k: report[k]
                for k in (
                    "question_count",
                    "supported_mean_recall_at_3",
                    "unsupported_or_scope_false_matches",
                    "semantic_answer_quality",
                )
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
