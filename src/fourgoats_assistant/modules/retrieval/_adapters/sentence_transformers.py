"""Explicit optional CPU runtime; importing this adapter never loads a model."""

import importlib
from pathlib import Path
from time import perf_counter
from types import ModuleType
from typing import cast

from fourgoats_assistant.modules.retrieval._domain.embeddings import (
    E5_MODEL_IDENTITY,
    E5_PROFILE,
    EmbeddingLimits,
    EmbeddingModelIdentity,
    EmbeddingModelUnavailable,
    EmbeddingProfile,
    EmbeddingProfileMismatch,
    EmbeddingRuntimeUnavailable,
)


class SentenceTransformerRuntime:
    """Explicit CPU load; no remote-code execution, default offline, no implicit prompts."""

    @property
    def model_identity(self) -> EmbeddingModelIdentity:
        return E5_MODEL_IDENTITY

    def __init__(
        self,
        cache: Path,
        *,
        allow_download: bool = False,
        profile: EmbeddingProfile = E5_PROFILE,
        limits: EmbeddingLimits = EmbeddingLimits(),  # noqa: B008 - frozen captured default
    ) -> None:
        if profile != E5_PROFILE:
            raise EmbeddingProfileMismatch()
        libraries: tuple[ModuleType, ModuleType] | None = None
        try:
            libraries = (
                importlib.import_module("sentence_transformers"),
                importlib.import_module("torch"),
            )
        except Exception:
            pass
        if libraries is None:
            raise EmbeddingRuntimeUnavailable()
        sentence_module, torch = libraries
        model = None
        started = perf_counter()
        try:
            torch.set_num_threads(limits.cpu_threads)
            model = sentence_module.SentenceTransformer(
                profile.model_id,
                revision=profile.revision,
                device="cpu",
                cache_folder=str(cache),
                local_files_only=not allow_download,
                trust_remote_code=False,
                token=False,
                model_kwargs={"use_safetensors": True},
            )
            if (
                model.get_sentence_embedding_dimension() != profile.dimension
                or model.max_seq_length != profile.max_tokens
            ):
                model = None
            elif model._first_module().do_lower_case:
                model = None
        except Exception:
            model = None
        if model is None:
            raise EmbeddingModelUnavailable()
        self._model = model
        self.load_seconds = perf_counter() - started

    def token_counts(self, formatted: tuple[str, ...]) -> tuple[int, ...]:
        encoded = self._model.tokenizer(
            [text.strip() for text in formatted],
            add_special_tokens=True,
            truncation=False,
            padding=False,
            return_attention_mask=False,
        )
        return tuple(len(ids) for ids in encoded["input_ids"])

    def encode(self, formatted: tuple[str, ...], *, batch_size: int) -> object:
        return cast(
            object,
            self._model.encode(
                list(formatted),
                batch_size=batch_size,
                prompt="",
                show_progress_bar=False,
                normalize_embeddings=True,
                convert_to_numpy=True,
                device="cpu",
            ).tolist(),
        )
