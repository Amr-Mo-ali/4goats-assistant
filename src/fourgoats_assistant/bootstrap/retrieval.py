"""Select and inject a retriever explicitly; no model load unless dense is selected."""

from fourgoats_assistant.bootstrap.paths import PROJECT_ROOT
from fourgoats_assistant.modules.answering.contracts import InvalidAnswerInput
from fourgoats_assistant.modules.knowledge.ports import GuardedChunkReader
from fourgoats_assistant.modules.retrieval.api import LexicalRetrieval
from fourgoats_assistant.modules.retrieval.contracts import RevisionScope
from fourgoats_assistant.modules.retrieval.ports import AnswerRetriever
from fourgoats_assistant.observability.contracts import NO_TELEMETRY, Telemetry

ROOT = PROJECT_ROOT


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
        from fourgoats_assistant.modules.retrieval._adapters.observed import ObservedEmbedder
        from fourgoats_assistant.modules.retrieval._adapters.sentence_transformers import (
            SentenceTransformerRuntime,
        )
        from fourgoats_assistant.modules.retrieval.api import DenseRetrieval, E5Embedder

        return DenseRetrieval(
            reader,
            scope,
            ObservedEmbedder(
                E5Embedder(SentenceTransformerRuntime(ROOT / ".cache/huggingface")), telemetry
            ),
            telemetry=telemetry,
        )
    raise InvalidAnswerInput()
