import importlib
import subprocess
import sys
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from typing import cast

import pytest

from fourgoats_assistant.document_eligibility import RequestContext
from fourgoats_assistant.document_metadata import Platform
from fourgoats_assistant.lexical_retrieval import (
    LexicalRetrieval,
    RetrievalRequest,
    RevisionScope,
)
from fourgoats_assistant.local_embeddings import (
    E5_PROFILE,
    E5Embedder,
    EmbeddingBatch,
    EmbeddingBudgetExceeded,
    EmbeddingInferenceError,
    EmbeddingLimits,
    EmbeddingModelUnavailable,
    EmbeddingProfile,
    EmbeddingProfileMismatch,
    EmbeddingRuntimeUnavailable,
    EmbeddingTokenLimitExceeded,
    EmbeddingWork,
    InvalidEmbedding,
    Role,
    SentenceTransformerRuntime,
    cosine_scores,
    input_ids,
)
from fourgoats_assistant.semantic_retrieval import DenseRetrieval
from scripts.retrieval_evaluation import AT, CONFIG, ReferenceReader, corpus
from tests.semantic_doubles import TEST_MODEL_IDENTITY, TEST_PROFILE, TestRuntime, test_embedder


def work(limits: EmbeddingLimits | None = None) -> EmbeddingWork:
    return EmbeddingWork(limits or EmbeddingLimits())


def test_role_prefixes_are_applied_once_and_original_text_is_preserved() -> None:
    runtime = TestRuntime()
    embedder = E5Embedder(runtime, profile=TEST_PROFILE)
    texts = ("  نَصّ أصلي\r\n", "MiXeD FG-UPLOAD-042")
    for role, prefix in [("query", "query: "), ("passage", "passage: ")]:
        batch = embedder.embed(cast(Role, role), texts, work())
        assert runtime.seen[-1] == runtime.encoded[-1] == tuple(prefix + text for text in texts)
        assert batch.input_ids == input_ids(cast(Role, role), texts)
        assert batch.profile == TEST_PROFILE
    assert texts == ("  نَصّ أصلي\r\n", "MiXeD FG-UPLOAD-042")


def test_input_output_order_is_position_bound() -> None:
    runtime = TestRuntime()
    runtime.raw = [[0.0, 2.0], [3.0, 0.0]]
    batch = E5Embedder(runtime, profile=TEST_PROFILE).embed("passage", ("first", "second"), work())
    assert batch.input_ids == input_ids("passage", ("first", "second"))
    assert batch.vectors == ((0.0, 1.0), (1.0, 0.0))


@pytest.mark.parametrize("role", ["query", "passage"])
@pytest.mark.parametrize("count", [512, 513])
def test_token_limit_includes_all_formatted_tokens_before_encode(role: Role, count: int) -> None:
    runtime = TestRuntime()
    runtime.counts = (count,)
    embedder = E5Embedder(runtime, profile=TEST_PROFILE)
    if count == 512:
        assert embedder.embed(role, ("synthetic",), work()).vectors
    else:
        with pytest.raises(EmbeddingTokenLimitExceeded) as error:
            embedder.embed(role, ("synthetic",), work())
        assert not runtime.encoded and error.value.__context__ is None


@pytest.mark.parametrize(
    "raw",
    [
        [],
        [[1.0, 0.0], [1.0, 0.0]],
        [[1.0]],
        [[float("nan"), 1.0]],
        [[float("inf"), 1.0]],
        [[0.0, 0.0]],
        [[True, 1.0]],
        [["secret", 1.0]],
    ],
)
def test_malformed_vectors_fail_without_data_context(raw: object) -> None:
    runtime = TestRuntime()
    runtime.raw = raw
    with pytest.raises(InvalidEmbedding) as error:
        E5Embedder(runtime, profile=TEST_PROFILE).embed(
            "query", ("SYNTHETIC_PRIVATE_QUERY",), work()
        )
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert "SYNTHETIC_PRIVATE" not in repr(error.value) and not vars(error.value)


@pytest.mark.parametrize("counts", [(), (True,), (0,), (1.5,)])
def test_bad_tokenizer_counts_are_rejected(counts: object) -> None:
    runtime = TestRuntime()
    runtime.counts = cast(tuple[int, ...], counts)
    with pytest.raises(InvalidEmbedding):
        E5Embedder(runtime, profile=TEST_PROFILE).embed("query", ("synthetic",), work())
    assert not runtime.encoded


@pytest.mark.parametrize("stage", ["tokens", "encode"])
def test_inference_failure_has_no_fallback_or_retained_context(stage: str) -> None:
    runtime = TestRuntime()
    runtime.fail = stage
    with pytest.raises(EmbeddingInferenceError) as error:
        E5Embedder(runtime, profile=TEST_PROFILE).embed("query", ("synthetic",), work())
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert not vars(error.value)


@pytest.mark.parametrize("field", list(EmbeddingLimits.__dataclass_fields__))
@pytest.mark.parametrize("value", [0, True, 1.5])
def test_invalid_resource_limits(field: str, value: object) -> None:
    with pytest.raises(EmbeddingBudgetExceeded):
        EmbeddingLimits(**{field: cast(int, value)})


@pytest.mark.parametrize(
    "limits",
    [
        EmbeddingLimits(max_texts=1),
        EmbeddingLimits(max_input_characters=1),
        EmbeddingLimits(max_total_tokens=1),
    ],
)
def test_embedding_work_is_bounded(limits: EmbeddingLimits) -> None:
    runtime = TestRuntime()
    with pytest.raises(EmbeddingBudgetExceeded):
        E5Embedder(runtime, profile=TEST_PROFILE).embed(
            "passage", ("first", "second"), work(limits)
        )
    assert not runtime.encoded


def test_profiles_unit_vectors_and_roles_are_enforced() -> None:
    embedder = test_embedder()
    query = embedder.embed("query", ("needle",), work())
    passages = embedder.embed("passage", ("needle", "other"), work())
    assert cosine_scores(query, passages) == (1.0, 0.0)
    with pytest.raises(EmbeddingProfileMismatch):
        cosine_scores(query, replace(passages, profile=replace(TEST_PROFILE, revision="0" * 40)))
    with pytest.raises(InvalidEmbedding):
        cosine_scores(passages, query)
    with pytest.raises(InvalidEmbedding):
        replace(query, vectors=((0.0, 0.0),))
    attribute = "revision"
    with pytest.raises(FrozenInstanceError):
        setattr(query.profile, attribute, "0" * 40)
    assert replace(E5_PROFILE, max_tokens=256).profile_id != E5_PROFILE.profile_id
    with pytest.raises(EmbeddingProfileMismatch):
        EmbeddingProfile(revision="main")


def test_unavailable_optional_runtime_is_a_clear_typed_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable(name: str) -> object:
        raise ModuleNotFoundError("SYNTHETIC_PRIVATE_PATH")

    monkeypatch.setattr(importlib, "import_module", unavailable)
    with pytest.raises(EmbeddingRuntimeUnavailable) as error:
        SentenceTransformerRuntime(Path("unused"))
    assert error.value.__context__ is None and not vars(error.value)


def test_unavailable_model_is_a_clear_typed_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    def load(*args: object, **kwargs: object) -> object:
        assert kwargs["revision"] == E5_PROFILE.revision and kwargs["local_files_only"] is True
        assert kwargs["device"] == "cpu" and kwargs["trust_remote_code"] is False
        raise OSError("SYNTHETIC_PRIVATE_MODEL")

    monkeypatch.setattr(
        importlib,
        "import_module",
        lambda name: SimpleNamespace(SentenceTransformer=load, set_num_threads=lambda value: None),
    )
    with pytest.raises(EmbeddingModelUnavailable) as error:
        SentenceTransformerRuntime(Path("unused"))
    assert error.value.__context__ is None and not vars(error.value)


@pytest.mark.parametrize(
    "changes",
    [{"model_id": "SYNTHETIC_PRIVATE_MODEL"}, {"revision": "0" * 40}, {"dimension": 2}],
)
def test_concrete_runtime_rejects_incompatible_embedder_profile_before_work(
    monkeypatch: pytest.MonkeyPatch, changes: dict[str, object]
) -> None:
    """A deterministic loader exercises the concrete runtime, without ML inference."""
    from types import SimpleNamespace

    loaded: list[dict[str, object]] = []
    calls: list[str] = []

    def forbidden(*args: object, **kwargs: object) -> object:
        calls.append("tokenization or inference")
        raise AssertionError("incompatible profile reached model work")

    def load(*args: object, **kwargs: object) -> object:
        loaded.append(kwargs)
        return SimpleNamespace(
            get_sentence_embedding_dimension=lambda: 384,
            max_seq_length=512,
            _first_module=lambda: SimpleNamespace(do_lower_case=False),
            tokenizer=forbidden,
            encode=forbidden,
        )

    monkeypatch.setattr(
        importlib,
        "import_module",
        lambda name: SimpleNamespace(SentenceTransformer=load, set_num_threads=lambda value: None),
    )
    runtime = SentenceTransformerRuntime(Path("unused"))
    assert loaded[0]["revision"] == E5_PROFILE.revision
    profile = replace(E5_PROFILE, **changes)  # type: ignore[arg-type]
    with pytest.raises(EmbeddingProfileMismatch) as error:
        E5Embedder(runtime, profile=profile)
    assert not calls
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert not vars(error.value) and "SYNTHETIC_PRIVATE" not in repr(error.value)


@pytest.mark.parametrize("count", [8, 9])
@pytest.mark.parametrize("role", ["query", "passage"])
def test_runtime_identity_allows_stricter_preprocessing_token_limits(
    role: Role, count: int
) -> None:
    runtime = TestRuntime()
    runtime.counts = (count,)
    profile = replace(TEST_PROFILE, max_tokens=8)
    embedder = E5Embedder(runtime, profile=profile)
    assert profile.profile_id != TEST_PROFILE.profile_id
    assert runtime.model_identity == TEST_MODEL_IDENTITY
    if count == 8:
        assert embedder.embed(role, ("synthetic",), work()).profile == profile
    else:
        with pytest.raises(EmbeddingTokenLimitExceeded):
            embedder.embed(role, ("synthetic",), work())
        assert not runtime.encoded


def test_profile_cannot_exceed_runtime_native_capacity() -> None:
    runtime = TestRuntime()
    runtime.model_identity = replace(TEST_MODEL_IDENTITY, max_tokens=256)
    with pytest.raises(EmbeddingProfileMismatch):
        E5Embedder(runtime, profile=TEST_PROFILE)
    assert not runtime.seen and not runtime.encoded


def test_reconfigured_embedder_is_rechecked_before_tokenization_or_budget_use() -> None:
    runtime = TestRuntime()
    embedder = E5Embedder(runtime, profile=TEST_PROFILE)
    embedder.profile = replace(TEST_PROFILE, revision="0" * 40)
    allowance = work()
    with pytest.raises(EmbeddingProfileMismatch) as error:
        embedder.embed("query", ("SYNTHETIC_PRIVATE_QUERY",), allowance)
    assert not runtime.seen and not runtime.encoded
    assert allowance.texts == allowance.characters == allowance.tokens == 0
    assert error.value.__context__ is None and error.value.__cause__ is None
    assert not vars(error.value)


def test_normal_imports_do_not_load_optional_ml_runtime() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import fourgoats_assistant.semantic_retrieval; "
            "assert 'torch' not in sys.modules; assert 'sentence_transformers' not in sys.modules",
        ],
        check=False,
        capture_output=True,
        timeout=10,
    )
    assert completed.returncode == 0


def test_dense_ties_lineage_versions_and_no_threshold() -> None:
    records = corpus()[:2]
    reader = ReferenceReader(records)
    scope = RevisionScope(tuple(record.revision_identity for record in reversed(records)))
    request = RetrievalRequest(
        "unrelated question",
        RequestContext(platform=Platform.ANDROID),
        AT,
        CONFIG.configuration_id,
        3,
    )
    dense = DenseRetrieval(reader, scope, test_embedder())
    result = dense.retrieve(request)
    assert result.embedding_profile_id == TEST_PROFILE.profile_id
    assert len(result.passages) == 2  # zero-score candidates are not an abstention policy
    assert [p.chunk.document_id for p in result.passages] == sorted(
        p.chunk.document_id for p in result.passages
    )
    for passage in result.passages:
        assert passage.embedding_profile_id == TEST_PROFILE.profile_id
        assert passage.ranker_version == "exact-cosine/1"
        assert passage.analyzer_version == TEST_PROFILE.preprocessing_version
        assert (
            passage.publication.artifact.content[
                passage.chunk.start_byte : passage.chunk.end_byte
            ].decode()
            == passage.chunk.text
        )
    assert LexicalRetrieval(reader, scope).retrieve(request).passages == ()


@pytest.mark.parametrize("kind", ["profile", "order"])
def test_dense_rejects_wrong_profile_or_order_from_embedder(kind: str) -> None:
    base = test_embedder()

    class Wrong:
        profile = TEST_PROFILE
        limits = EmbeddingLimits()

        def embed(
            self, role: Role, texts: tuple[str, ...], allowance: EmbeddingWork
        ) -> EmbeddingBatch:
            batch = base.embed(role, texts, allowance)
            if kind == "profile":
                return replace(batch, profile=replace(TEST_PROFILE, revision="0" * 40))
            return replace(batch, input_ids=tuple("0" * 64 for _ in texts))

    records = corpus()[:1]
    request = RetrievalRequest(
        "synthetic", RequestContext(platform=Platform.ANDROID), AT, CONFIG.configuration_id
    )
    with pytest.raises(EmbeddingProfileMismatch if kind == "profile" else InvalidEmbedding):
        DenseRetrieval(
            ReferenceReader(records), RevisionScope((records[0].revision_identity,)), Wrong()
        ).retrieve(request)
