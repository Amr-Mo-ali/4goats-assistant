"""Deterministic contract doubles, never evidence of real semantic quality or model execution."""

from fourgoats_assistant.modules.retrieval.api import E5Embedder
from fourgoats_assistant.modules.retrieval.contracts import EmbeddingModelIdentity, EmbeddingProfile

TEST_PROFILE = EmbeddingProfile(dimension=2)
TEST_MODEL_IDENTITY = EmbeddingModelIdentity(
    TEST_PROFILE.model_id, TEST_PROFILE.revision, TEST_PROFILE.dimension, TEST_PROFILE.max_tokens
)


class TestRuntime:
    __test__ = False
    model_identity = TEST_MODEL_IDENTITY

    def __init__(self) -> None:
        self.seen: list[tuple[str, ...]] = []
        self.encoded: list[tuple[str, ...]] = []
        self.counts: tuple[int, ...] | None = None
        self.raw: object = None
        self.fail: str | None = None

    def token_counts(self, formatted: tuple[str, ...]) -> tuple[int, ...]:
        self.seen.append(formatted)
        if self.fail == "tokens":
            raise RuntimeError("SYNTHETIC_PRIVATE_QUERY")
        return (
            self.counts
            if self.counts is not None
            else tuple(len(text.split()) + 2 for text in formatted)
        )

    def encode(self, formatted: tuple[str, ...], *, batch_size: int) -> object:
        self.encoded.append(formatted)
        if self.fail == "encode":
            raise RuntimeError("SYNTHETIC_PRIVATE_PASSAGE")
        if self.raw is not None:
            return self.raw
        return [
            [1.0, 0.0] if "needle" in text or text.startswith("query: ") else [0.0, 1.0]
            for text in formatted
        ]


def test_embedder() -> E5Embedder:
    return E5Embedder(TestRuntime(), profile=TEST_PROFILE)


test_embedder.__test__ = False  # type: ignore[attr-defined]
