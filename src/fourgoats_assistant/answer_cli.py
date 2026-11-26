"""Explicit synchronous project CLI; trusted scope comes from a configuration file."""

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from fourgoats_assistant.answer_contracts import AnswerError, AnswerRequest, InvalidAnswerInput
from fourgoats_assistant.answer_rendering import render_answer
from fourgoats_assistant.chunk_ingestion import IngestionError
from fourgoats_assistant.chunk_read_budget import ChunkReadBudgetExceeded
from fourgoats_assistant.document_eligibility import RequestContext
from fourgoats_assistant.document_metadata import Platform
from fourgoats_assistant.groq_generation import GroqGenerator
from fourgoats_assistant.grounded_answer import AnswerRetriever, GroundedAnswerService
from fourgoats_assistant.lexical_retrieval import (
    GuardedChunkReader,
    InvalidRetrievalInput,
    LexicalRetrieval,
    RetrievalRequest,
    RevisionScope,
)
from fourgoats_assistant.local_embeddings import EmbeddingError
from fourgoats_assistant.postgres_catalog import CatalogStorageError, PostgresPublicationCatalog
from fourgoats_assistant.postgres_chunks import PostgresChunkSetCatalog
from fourgoats_assistant.publication import RevisionIdentity
from fourgoats_assistant.telemetry import NO_TELEMETRY, Telemetry, create_telemetry

ROOT = Path(__file__).resolve().parents[2]


def project_groq_key(*, project_env: bool = False) -> str | None:
    """Read only the explicit project variable, or opt-in repository .env, never other projects."""
    key = os.environ.get("FOURGOATS_GROQ_API_KEY")
    if key:
        return key
    if not project_env:
        return None
    values = {}
    path = ROOT / ".env"
    if path.exists():
        if path.stat().st_size > 64_000:
            raise InvalidAnswerInput()
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, separator, value = line.strip().partition("=")
            if separator and name.strip() in ("FOURGOATS_GROQ_API_KEY", "GROQ_API_KEY"):
                values[name.strip()] = value.strip().strip("\"'")
    return values.get("FOURGOATS_GROQ_API_KEY") or values.get("GROQ_API_KEY") or None


def compose_retriever(
    backend: str,
    reader: GuardedChunkReader,
    scope: RevisionScope,
    *,
    telemetry: Telemetry = NO_TELEMETRY,
) -> AnswerRetriever:
    if backend == "bm25":
        return LexicalRetrieval(reader, scope, telemetry=telemetry)
    if backend == "e5":
        from fourgoats_assistant.local_embeddings import E5Embedder, SentenceTransformerRuntime
        from fourgoats_assistant.semantic_retrieval import DenseRetrieval
        from fourgoats_assistant.tracing_composition import ObservedEmbedder

        return DenseRetrieval(
            reader,
            scope,
            ObservedEmbedder(
                E5Embedder(SentenceTransformerRuntime(ROOT / ".cache/huggingface")), telemetry
            ),
            telemetry=telemetry,
        )
    raise InvalidAnswerInput()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", required=True, choices=("bm25", "e5"))
    parser.add_argument(
        "--live", required=True, action="store_true", help="Allow one Groq generation call."
    )
    parser.add_argument("--scope-file", type=Path, required=True)
    parser.add_argument("--configuration-id", required=True)
    parser.add_argument("--schema", default="fourgoats_publications")
    parser.add_argument("--question", required=True)
    parser.add_argument("--language", choices=("ar-EG", "en"), default="ar-EG")
    parser.add_argument("--platform", choices=[item.value for item in Platform], required=True)
    parser.add_argument("--version")
    parser.add_argument("--at", help="ISO timestamp; otherwise capture UTC once for this attempt.")
    parser.add_argument(
        "--project-env", action="store_true", help="Allow this repository's .env key."
    )
    args = parser.parse_args()
    failure: Exception | None = None
    telemetry = NO_TELEMETRY
    try:
        if args.scope_file.stat().st_size > 16_000:
            raise InvalidAnswerInput()
        identities = json.loads(args.scope_file.read_bytes())
        if type(identities) is not list or any(
            type(item) is not dict or set(item) != {"document_id", "revision"}
            for item in identities
        ):
            raise InvalidAnswerInput()
        scope = RevisionScope(tuple(RevisionIdentity(**item) for item in identities))
        telemetry = create_telemetry(project_env=args.project_env)
        if telemetry.status not in ("disabled", "ready"):
            print("Tracing disabled: " + telemetry.status, file=sys.stderr)
        reader = PostgresChunkSetCatalog(PostgresPublicationCatalog(schema=args.schema))
        retriever = compose_retriever(args.backend, reader, scope, telemetry=telemetry)
        request = AnswerRequest(
            RetrievalRequest(
                args.question,
                RequestContext(platform=Platform(args.platform), version=args.version),
                datetime.fromisoformat(args.at) if args.at else datetime.now(UTC),
                args.configuration_id,
                top_k=3,
            ),
            args.language,
        )
        answer = GroundedAnswerService(
            retriever,
            reader,
            GroqGenerator(project_groq_key(project_env=args.project_env), telemetry=telemetry),
            telemetry=telemetry,
        ).answer(request)
        print(render_answer(answer))
        return 0
    except (
        AnswerError,
        InvalidRetrievalInput,
        ChunkReadBudgetExceeded,
        EmbeddingError,
        IngestionError,
        CatalogStorageError,
        ValueError,
        OSError,
        TypeError,
    ) as error:
        failure = error
    finally:
        telemetry.shutdown()
    # Do not print validation errors or arbitrary input-bearing exception messages.
    print("Answer attempt failed: " + (type(failure).__name__), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
