"""Explicit real CPU/model verification and frozen comparison on harness-owned PostgreSQL."""

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import platform
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from typing import cast

from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import PostgresChunkSetCatalog
from fourgoats_assistant.modules.knowledge.api import ChunkIngestionService
from fourgoats_assistant.modules.knowledge.contracts import PublicationRecord, PublicationState
from fourgoats_assistant.modules.knowledge.ports import GuardedChunkReader
from fourgoats_assistant.modules.retrieval._adapters.sentence_transformers import (
    SentenceTransformerRuntime,
)
from fourgoats_assistant.modules.retrieval.api import DenseRetrieval, E5Embedder
from fourgoats_assistant.modules.retrieval.contracts import (
    E5_PROFILE,
    EmbeddingError,
    EmbeddingProfileMismatch,
    EmbeddingTokenLimitExceeded,
    EmbeddingWork,
    RevisionScope,
    Role,
)
from fourgoats_assistant.shared.identity import deterministic_identity
from scripts.retrieval_evaluation import (
    AT,
    CONFIG,
    DATA,
    CaseResult,
    corpus,
    evaluate,
    revision_metrics,
)

ROOT = Path(__file__).resolve().parents[1]
FROZEN_CORPUS = "1bf182981dd8dd206ccae859400bbda84b3b19c19adc734409cb684f9eeee4e4"
FROZEN_LABELS = "022814c27312f1e41e64ea738607f1fa4a83e8e4c24362eb0d2bdcdc7d6fc242"
FROZEN_SOURCE_ID = "b403cd4a39a9836f86440e2b929e8fc3bffede48aa0e83e518273ee8b7cdc1b6"


def frozen_inputs() -> tuple[PublicationRecord, ...]:
    # Git-normalized fixture definitions; source artifacts retain their actual original bytes.
    for name, expected in [("corpus.json", FROZEN_CORPUS), ("questions.json", FROZEN_LABELS)]:
        actual = hashlib.sha256((DATA / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        if actual != expected:
            raise RuntimeError("frozen semantic evaluation definitions changed")
    records = corpus()
    actual_source = deterministic_identity(
        [
            [r.artifact.metadata.model_dump(mode="json"), r.artifact.content_sha256, r.state.value]
            for r in records
        ]
    )
    if (
        actual_source != FROZEN_SOURCE_ID
        or CONFIG.configuration_id
        != "3701ad484b97ae8aa50aac744a259e3b4f37415438201e8eba53dbe63374ed5f"
    ):
        raise RuntimeError("frozen source artifacts or chunking configuration changed")
    return records


def verify_real_runtime(runtime: SentenceTransformerRuntime) -> dict[str, object]:
    """Instrument real inference to verify prompts, count parity and restored batch order."""
    model = runtime._model
    original = model.tokenize
    prompts, default = model.prompts, model.default_prompt_name
    seen: list[tuple[str, int]] = []

    def observe(sentences: list[str], **kwargs: object) -> object:
        features = original(sentences, **kwargs)
        counts = features["attention_mask"].sum(dim=1).tolist()
        seen.extend(zip(sentences, counts, strict=True))
        return features

    model.tokenize = observe
    model.prompts, model.default_prompt_name = (
        {"forbidden": "UNEXPECTED DEFAULT PREFIX "},
        "forbidden",
    )
    probe = E5Embedder(runtime)
    texts = ("Short original", "نَصّ أصلي MiXeD FG-UPLOAD-042 " * 3)
    try:
        for incompatible in (
            replace(E5_PROFILE, model_id="incompatible-model"),
            replace(E5_PROFILE, revision="0" * 40),
            replace(E5_PROFILE, dimension=2),
        ):
            try:
                E5Embedder(runtime, profile=incompatible)
            except EmbeddingProfileMismatch as error:
                assert error.__context__ is None and error.__cause__ is None
            else:
                raise RuntimeError("real runtime accepted an incompatible embedding profile")
        assert not seen
        strict_profile = replace(E5_PROFILE, max_tokens=32)
        strict = E5Embedder(runtime, profile=strict_profile)
        assert (
            strict.embed("query", (texts[0],), EmbeddingWork(strict.limits)).profile
            == strict_profile
        )
        seen.clear()
        try:
            strict.embed("query", ("synthetic " * 20,), EmbeddingWork(strict.limits))
        except EmbeddingTokenLimitExceeded:
            pass
        else:
            raise RuntimeError("real runtime ignored the stricter preprocessing token limit")
        assert not seen
        for role, prefix in [("query", "query: "), ("passage", "passage: ")]:
            seen.clear()
            batch = probe.embed(cast(Role, role), texts, EmbeddingWork(probe.limits))
            formatted = tuple(prefix + text for text in texts)
            assert sorted(text for text, _ in seen) == sorted(formatted)
            counts_by_text = dict(zip(formatted, runtime.token_counts(formatted), strict=True))
            assert all(counts_by_text[text] == count for text, count in seen)
            for index, text in enumerate(texts):
                single = probe.embed(cast(Role, role), (text,), EmbeddingWork(probe.limits))
                assert all(
                    math.isclose(a, b, abs_tol=2e-5)
                    for a, b in zip(batch.vectors[index], single.vectors[0], strict=True)
                )
        seen.clear()
        oversized = "synthetic " * 600
        tokens = runtime.token_counts((E5_PROFILE.query_prefix + oversized,))[0]
        assert tokens > E5_PROFILE.max_tokens
        try:
            probe.embed("query", (oversized,), EmbeddingWork(probe.limits))
        except EmbeddingTokenLimitExceeded:
            pass
        else:
            raise RuntimeError("real tokenizer failed to reject oversized input")
        assert not seen  # No model encode/tokenize call after the token-limit rejection.
    finally:
        model.tokenize = original
        model.prompts, model.default_prompt_name = prompts, default
    return {
        "incompatible_profiles_rejected_before_encode": True,
        "stricter_token_limit_enforced": True,
        "role_prefixes_once": True,
        "default_prompt_suppressed": True,
        "token_counts_match_encode": True,
        "batch_order_matches_single": True,
        "oversized_tokens": tokens,
        "oversized_rejected_before_encode": True,
        "probe_texts_per_role": len(texts),
        "dimension": E5_PROFILE.dimension,
    }


def metrics(results: tuple[CaseResult, ...]) -> tuple[float, float, float, int]:
    answerable = [r for r in results if r.relevant]
    recall1 = sum(
        cast(float, revision_metrics(r.ranked[:1], r.relevant)[0]) for r in answerable
    ) / len(answerable)
    recall3 = sum(cast(float, r.recall) for r in answerable) / len(answerable)
    mrr = sum(cast(float, r.reciprocal_rank) for r in answerable) / len(answerable)
    false_returns = sum(bool(r.ranked) for r in results if not r.relevant)
    return recall1, recall3, mrr, false_returns


def comparison_report(
    bm25: tuple[CaseResult, ...],
    dense: tuple[CaseResult, ...],
    *,
    timing: dict[str, float],
    counts: dict[str, int],
    probes: dict[str, object],
) -> str:
    versions = {
        name: importlib.metadata.version(name)
        for name in [
            "sentence-transformers",
            "transformers",
            "torch",
            "huggingface-hub",
            "tokenizers",
            "numpy",
        ]
    }
    lines = [
        "# Step 05B: frozen local semantic comparison",
        "",
        "Real multilingual-e5-small CPU inference over real persisted, guarded PostgreSQL sources.",
        "Synthetic diagnostics only; no calibrated abstention threshold "
        "or production-quality claim.",
        "",
        "## Reproducible profile and inputs",
        "",
        f"Model: `{E5_PROFILE.model_id}` at immutable revision `{E5_PROFILE.revision}`.",
        f"Embedding profile: `{E5_PROFILE.profile_id}`; dimension {E5_PROFILE.dimension}; "
        f"effective limit {E5_PROFILE.max_tokens} tokens including prefixes/special tokens.",
        "Original text + `query: ` / `passage: ` once; encode prompt is explicitly empty. "
        "L2-normalized float vectors; exact cosine, no fusion/reranker/threshold.",
        f"Corpus definition SHA-256: `{FROZEN_CORPUS}`",
        f"Labels SHA-256: `{FROZEN_LABELS}`",
        f"Complete source corpus identity: `{FROZEN_SOURCE_ID}`",
        f"Frozen chunk config: `{CONFIG.configuration_id}` (160/40).",
        "All 18 cases, contexts, support labels, original passages, and evaluation times "
        "match committed Step 05A.",
        "11 answerable cases; seven unsupported cases excluded from Recall/MRR denominators.",
        "Metrics use top-k passage ranks; relevant revisions are deduplicated, "
        "so overlapping chunks cannot add recall.",
        "",
        "## Quality results",
        "",
        "| Ranker | Recall@1 | Recall@3 | MRR@3 | Unsupported cases with hits / 7 |",
        "|---|---|---|---|---|",
    ]
    for label, results in [("BM25", bm25), ("E5 exact cosine", dense)]:
        r1, r3, mrr, false_returns = metrics(results)
        lines.append(f"| {label} | {r1:.4f} | {r3:.4f} | {mrr:.4f} | {false_returns} |")
    lines += [
        "",
        "| Case | Relevant revisions | BM25 top 3 | E5 top 3 | "
        "BM25 Recall@3 / RR@3 | E5 Recall@3 / RR@3 |",
        "|---|---|---|---|---|---|",
    ]
    for lexical, semantic in zip(bm25, dense, strict=True):
        assert lexical.name == semantic.name and lexical.relevant == semantic.relevant

        def names(result: CaseResult) -> str:
            return ", ".join(i.document_id + "/" + i.revision for i in result.ranked) or "none"

        relevant = ", ".join(i.document_id + "/" + i.revision for i in lexical.relevant) or "none"
        lines.append(
            f"| {lexical.name} | {relevant} | {names(lexical)} | {names(semantic)} | "
            f"{lexical.recall} / {lexical.reciprocal_rank} | "
            f"{semantic.recall} / {semantic.reciprocal_rank} |"
        )
    lines += ["", "## Paraphrases, regressions and unsupported questions", ""]
    for lexical, semantic in zip(bm25, dense, strict=True):
        if lexical.name in {"weak-paraphrase", "english-paraphrase", "mixed-code"} or (
            lexical.relevant and metrics((semantic,))[:3] < metrics((lexical,))[:3]
        ):
            lines.append(
                f"- {lexical.name}: BM25 recall/RR={lexical.recall}/{lexical.reciprocal_rank}; "
                f"E5={semantic.recall}/{semantic.reciprocal_rank}."
            )
        if not lexical.relevant:
            lines.append(
                f"- Unsupported {lexical.name}: BM25 returned {len(lexical.ranked)}, "
                f"E5 returned {len(semantic.ranked)} passages. None is labeled supporting evidence."
            )
    lines += [
        "",
        "Cosine values and BM25 weights are different scales and neither is answer confidence. "
        "E5 deliberately returns top-k even for unrelated queries when eligible corpus exists; "
        "do not infer an abstention threshold from these 18 examples.",
        "",
        "## Runtime evidence and timings",
        "",
        f"OS: {platform.platform()}; CPU: {platform.processor()}; logical CPUs: {os.cpu_count()}.",
        "Device CPU; Torch intra-op threads 2; encode batch size 8; cached pinned weights. "
        "No cross-request vector cache; inference is repeated per request/reselection.",
        f"Dependencies: `{json.dumps(versions, sort_keys=True)}`",
        "",
        "| Phase | Seconds |",
        "|---|---|",
    ]
    lines.extend(f"| {key} | {value:.6f} |" for key, value in timing.items())
    lines += [
        "",
        f"Sample counts: `{json.dumps(counts, sort_keys=True)}`",
        f"Actual runtime checks: `{json.dumps(probes, sort_keys=True)}`",
        "",
        "Model initialization includes runtime import/load overhead; model load excludes imports. "
        "Query/passage encode timings exclude tokenizer validation and vector checks. "
        "Cosine scoring excludes shared sorting and source rechecks; "
        "full retrieval wall time includes those. "
        "Single-run diagnostics, not latency/capacity benchmarks.",
        "",
        "## Citation sample",
        "",
    ]
    sample = next(result for result in dense if result.name == "mixed-code")
    lines.extend(f"- {citation}" for citation in sample.citations)
    lines += [
        "",
        "Guarded selected-source rechecks remain required; "
        "no atomic cross-source snapshot or lasting "
        "authorization for later caching/generation is claimed. Real approved department documents "
        "and held-out user questions are required before selecting a retrieval approach.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download-model",
        action="store_true",
        help="Explicitly allow pinned public weights to download into workspace cache.",
    )
    parser.add_argument(
        "--model-only",
        action="store_true",
        help="Run real-model prefix/order/token checks without database comparison.",
    )
    parser.add_argument("--output", type=Path, default=ROOT / "docs/semantic-comparison-step05b.md")
    args = parser.parse_args()
    started = perf_counter()
    runtime: SentenceTransformerRuntime | None = None
    failure: EmbeddingError | None = None
    try:
        runtime = SentenceTransformerRuntime(
            ROOT / ".cache/huggingface", allow_download=args.download_model
        )
    except EmbeddingError as error:
        failure = error
    if runtime is None:
        print(str(failure))
        return 1
    initialized = perf_counter() - started
    probes = verify_real_runtime(runtime)
    if args.model_only:
        print(
            json.dumps(
                {
                    "profile": E5_PROFILE.profile_id,
                    "revision": E5_PROFILE.revision,
                    "checks": probes,
                },
                sort_keys=True,
            )
        )
        return 0
    from tests.postgres_support import isolated_catalog

    records = frozen_inputs()
    embedder = E5Embedder(runtime)
    instances: list[DenseRetrieval] = []

    def factory(reader: GuardedChunkReader, scope: RevisionScope) -> DenseRetrieval:
        retriever = DenseRetrieval(reader, scope, embedder)
        instances.append(retriever)
        return retriever

    with isolated_catalog() as catalog:
        store = PostgresChunkSetCatalog(catalog)
        for record in records:
            published = replace(
                record, state=PublicationState.PUBLISHED, withdrawn_by=None, withdrawn_at=None
            )
            assert catalog.compare_exchange(record.revision_identity, None, published)
            ChunkIngestionService(store).ingest(record.revision_identity, CONFIG, now=AT)
            if record.state is PublicationState.WITHDRAWN:
                assert catalog.compare_exchange(record.revision_identity, published, record)
        started = perf_counter()
        bm25 = evaluate(store, records)
        lexical_seconds = perf_counter() - started
        assert math.isclose(metrics(bm25)[1], 9 / 11) and math.isclose(metrics(bm25)[2], 9 / 11)
        started = perf_counter()
        dense = evaluate(store, records, retriever_factory=factory)
        semantic_seconds = perf_counter() - started
    output = comparison_report(
        bm25,
        dense,
        timing={
            "model initialization wall (imports + load)": initialized,
            "model load": runtime.load_seconds,
            "BM25 retrieval wall, 18 cases": lexical_seconds,
            "E5 retrieval wall, 18 cases": semantic_seconds,
            "query encode": embedder.query_seconds,
            "passage encode": embedder.passage_seconds,
            "exact cosine scoring": sum(item.ranking_seconds for item in instances),
        },
        counts={
            "evaluation_cases": len(dense),
            "query_encodings": embedder.query_count,
            "passage_encodings": embedder.passage_count,
            "formatted_tokens": embedder.token_count,
            "ranking_rounds": sum(item.ranking_rounds for item in instances),
        },
        probes=probes,
    )
    args.output.write_text(output, encoding="utf-8")
    print("Real local semantic comparison completed; report written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
