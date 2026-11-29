"""BM25 analysis/scoring with compatibility re-exports of the neutral retrieval contracts."""

from fourgoats_assistant.modules.knowledge.ports import GuardedChunkReader as GuardedChunkReader
from fourgoats_assistant.modules.retrieval._application import guarded as guarded
from fourgoats_assistant.modules.retrieval._domain.lexical import (
    ANALYZER_VERSION as ANALYZER_VERSION,
)
from fourgoats_assistant.modules.retrieval._domain.lexical import RANKER_VERSION as RANKER_VERSION
from fourgoats_assistant.modules.retrieval._domain.lexical import analyze, bm25_scores
from fourgoats_assistant.modules.retrieval.contracts import (
    InvalidRetrievalInput as InvalidRetrievalInput,
)
from fourgoats_assistant.modules.retrieval.contracts import RetrievalLimits as RetrievalLimits
from fourgoats_assistant.modules.retrieval.contracts import RetrievalRequest as RetrievalRequest
from fourgoats_assistant.modules.retrieval.contracts import RetrievalResult as RetrievalResult
from fourgoats_assistant.modules.retrieval.contracts import RetrievalStatus as RetrievalStatus
from fourgoats_assistant.modules.retrieval.contracts import RetrievedPassage as RetrievedPassage
from fourgoats_assistant.modules.retrieval.contracts import RevisionScope as RevisionScope
from fourgoats_assistant.observability.contracts import NO_TELEMETRY, Telemetry


class LexicalRetrieval:
    backend_name = "bm25"

    def __init__(
        self,
        reader: GuardedChunkReader,
        scope: RevisionScope,
        *,
        telemetry: Telemetry = NO_TELEMETRY,
    ) -> None:
        self._reader, self.scope = reader, scope
        self.telemetry = telemetry

    def retrieve(self, request: RetrievalRequest) -> RetrievalResult:
        if (
            len(request.query) > self.scope.limits.max_query_characters
            or request.top_k > self.scope.limits.max_top_k
        ):
            raise InvalidRetrievalInput()
        if not analyze(request.query):
            raise InvalidRetrievalInput()

        def score(query: str, passages: tuple[str, ...]) -> tuple[float, ...]:
            return bm25_scores(analyze(query), tuple(analyze(text) for text in passages))

        return guarded.retrieve_guarded(
            self._reader, self.scope, request, score, telemetry=self.telemetry
        )
