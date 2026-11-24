# Step 05B: controlled local semantic retrieval

This experiment adds an explicit local embedding boundary and bounded exact dense
scan. It keeps the committed BM25 baseline, stored source bytes, chunk identities,
offsets, eligibility policy, schema, and evaluation labels unchanged. There is no
vector database, embedding persistence, hybrid fusion, reranker, generation, new
HTTP endpoint, or deployment.

## Model and immutable profile

`local_embeddings.py` defines the frozen `EmbeddingProfile`. The default profile
uses the following complete configuration, rather than a mutable model branch:

| Field | Value |
|---|---|
| Model | `intfloat/multilingual-e5-small` |
| Revision | `614241f622f53c4eeff9890bdc4f31cfecc418b3` |
| Dimensions | 384 |
| Effective limit | 512 tokens, including role prefix and special tokens |
| Query formatting | `query: ` + original query |
| Passage formatting | `passage: ` + original passage |
| Normalization / similarity | L2 unit vectors / exact cosine |
| Preprocessing / adapter | `e5-original-prefix/1` / `sentence-transformers-e5/1` |
| Profile identity | `54b43ef438a91aa515b7c99523f6d7a188e01605eb13f9d6a06b625835440c87` |

The profile identity hashes all these fields. Batch profile equality is checked
before comparing vectors; retrieval also verifies each batch's role and ordered
input identities. Input identities bind the role and exact original text. Unit
vectors are immutable tuples; wrong counts/dimensions, nonnumeric values, bool,
NaN, infinity, and zero norms are rejected. Finite nonzero vectors are normalized
at the adapter boundary. Values are ranking weights, never confidence probabilities.

`EmbeddingModelIdentity` separately describes runtime-owned model ID, immutable
revision, output dimension, and native token capacity. The concrete runtime exposes
a read-only identity for the pinned E5 model (384 dimensions, 512-token capacity),
after checking its loaded dimension/token capacity and lowercasing behavior.
`E5Embedder` requires matching model ID/revision/dimension and a profile token limit
no greater than native capacity. One compatibility check runs at construction and
before each embed, so ordinary reconfiguration cannot attach a different model
identity to vectors. Mismatches raise static `EmbeddingProfileMismatch` before
tokenization, inference, or request-budget use, without retained exception context.

Prefixes, preprocessing/adapter versions, normalization/similarity policy, and the
effective token limit belong to the embedding profile. The adapter owns these
choices; changing them changes profile identity. A stricter limit is supported
explicitly: `E5Embedder(runtime, profile=replace(E5_PROFILE, max_tokens=256))` keeps
the same loaded model and native capacity while enforcing 256-token rejection.
The concrete runtime's optional load-profile argument still requires the exact
pinned `E5_PROFILE`; configure stricter preprocessing on the embedder. Custom
runtime implementations, including deterministic contract doubles, must declare
their own compatible immutable model identities; they cannot silently borrow E5's
384-dimensional declaration for two-dimensional synthetic vectors.

The adapter prepends its role prefix once, without stripping an identical literal
prefix from original application text. It never uses the BM25 analyzer. Encoding
passes `prompt=""`, which in Sentence Transformers 5.1.1 suppresses a configured
default prompt. The real-model verification deliberately installs an unwanted
default prompt, observes actual encode inputs, and compares batched vectors with
single-input outputs to check the library's restored order.

The pinned Sentence Transformers Transformer internally applies `str.strip()`
before tokenization and has `do_lower_case=False`. Preflight mirrors that exact
whitespace behavior on the formatted string, with special tokens enabled and
truncation/padding disabled. Original strings still reach `encode` unchanged;
neither this library preprocessing nor embedding generation changes stored text,
citations, source intervals, or hashes. A token count above the effective profile
limit (512 by default) raises
`EmbeddingTokenLimitExceeded` **before encoding any input in that batch**. The
character chunker does not prove token fit. Queries and passages must both pass;
an oversized passage fails the request rather than being skipped or represented
by a silently truncated vector.

Official references consulted alongside the installed library source:

- [Pinned E5 model card](https://huggingface.co/intfloat/multilingual-e5-small/blob/614241f622f53c4eeff9890bdc4f31cfecc418b3/README.md)
  specifies role prefixes even for non-English inputs, 384 dimensions, normalization,
  and the model's 512-token truncation behavior. This adapter adds rejection first.
- [SentenceTransformer 5.1.1 encode implementation](https://github.com/huggingface/sentence-transformers/blob/v5.1.1/sentence_transformers/SentenceTransformer.py)
  supplies explicit-prompt precedence and output-order restoration.
- [Transformer 5.1.1 implementation](https://github.com/huggingface/sentence-transformers/blob/v5.1.1/sentence_transformers/models/Transformer.py)
  supplies the whitespace/tokenization behavior matched by preflight.

## Authority, ranking, and bounds

`SentenceTransformerRuntime` explicitly loads the pinned model on CPU with remote
code disabled, safetensors selected, and anonymous access. Loading is offline by
default. Importing application or retrieval modules does not import Torch or
Sentence Transformers, initialize a model, or download weights.

`E5Embedder` performs formatting, token preflight, inference, and vector validation.
It knows no publication authority. `DenseRetrieval` uses the narrow private shared
orchestrator in `lexical_retrieval.py`, with `PostgresChunkSetCatalog` as its reader:

1. Enumerate the trusted, explicit `RevisionScope`. Load coherent persisted chunk
   sets through the existing guarded published-state/eligibility/data-validation
   path and cumulative read budget. Ineligible content never enters embedding.
2. After those transactions close, embed the original query/passages and compute
   cosine over the complete bounded candidate set. No database transaction or
   publication lock is held during inference or ranking.
3. Sort by descending cosine, then document ID, revision, start byte, end byte,
   and chunk ID. Ties are independent of scope ordering. All cosine values,
   including zero and negative values, are eligible for top-k selection; there is
   no invented threshold or no-match inference from a low score.
4. Recheck every selected source through the same guarded path and compare its
   full receipt. Remove invalid revisions and rerank all remaining candidates,
   preserving eligible fallback candidates. At most scope-size + 1 rounds are
   possible. Read and embedding allowances accumulate across these rounds.

Results retain the original chunk, full publication binding, ingestion identity
and time, preprocessing/ranker versions, and embedding profile identity. BM25
keeps its analyzer, formula, positive-score selection, status meanings, stable
ties, and default `embedding_profile_id=None`. Dense uses `exact-cosine/1` and the
profile's preprocessing version, returning `matches` for any available candidates
or `no_eligible_corpus` when none remain. It does not return `no_lexical_matches`.

| Default bound | Value |
|---|---|
| Query length / top-k / scoped revisions | 512 characters / 20 / 32 |
| Cumulative guarded source / chunk-text / record bytes | 2 MiB / 4 MiB / 4 MiB |
| Cumulative loaded chunks / window work | 2,000 / 4,000,000 characters |
| Encoding batch / Torch intra-op threads | 8 / 2, CPU |
| Cumulative embedding inputs | 512, including repeated queries/passages |
| Cumulative formatted input characters | 1,000,000, including role prefixes |
| Cumulative formatted model tokens | 262,144 |

Embedding limits require positive exact integers; bool, zero, negatives, floats,
and strings are invalid. Input/count/character bounds precede tokenization;
token-fit and cumulative token checks precede encoding. The allowances bound
actual work, not just returned hits. There is no cross-request vector cache or
production latency/capacity claim. Torch's configured thread setting is process-wide;
this controlled experiment loads one runtime, outside request handling.

Failures remain explicit: `EmbeddingRuntimeUnavailable`,
`EmbeddingModelUnavailable`, `EmbeddingInferenceError`,
`EmbeddingTokenLimitExceeded`, `EmbeddingBudgetExceeded`, `InvalidEmbedding`, and
`EmbeddingProfileMismatch`. Library errors become static typed exceptions raised
outside their handlers, without retaining input-bearing exception cause/context.
Storage corruption/errors and read-budget exhaustion retain their existing typed
failures. Nothing silently falls back to BM25, omits failed candidates, or reports
a partially searched corpus as complete.

The existing authority limits still apply: each source has a separate guarded
transaction snapshot, with no atomic cross-source snapshot. Withdrawal committed
before that source's selected recheck excludes it; withdrawal after its check may
commit before return. The result grants no authority for later caching, delivery,
or generation. Request time remains explicit and fixed throughout the operation.

## Explicit installation and real verification

From the repository root in PowerShell:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.cache\uv'
uv sync --locked --dev --group semantic
uv run --locked --no-sync python -m scripts.semantic_comparison --download-model --model-only
uv run --locked --no-sync python -m scripts.semantic_comparison --model-only
uv run --locked --no-sync python scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin' --evaluate-retrieval --compare-semantic
```

The opt-in group pins Sentence Transformers 5.1.1, Transformers 4.57.3, and Torch
2.9.1 in the lockfile. Ordinary `uv sync --locked --dev` excludes the ML group;
use `--no-sync` after the explicit ML sync so commands keep that environment.
The first model-only command explicitly allows public weight download to ignored
`.cache/huggingface`; later commands require the cached pinned model. They fail
nonzero if the real runtime/model cannot run. No fake model fallback is available.
The full comparison uses the existing disposable PostgreSQL ownership safeguards;
it does not target an arbitrary database. Its subprocess has a 180-second bound.

Contract/authority tests use clearly labeled deterministic doubles. Real-model
checks and quality evaluation are separate from those software tests. See the
[frozen comparison](semantic-comparison-step05b.md) for unchanged input fingerprints,
per-case rankings, measured timings, paraphrases, direct-match regressions, and
unsupported hits; see [verification](verification-step05b.md) for actual execution.
Do not infer an answerability threshold or production readiness from synthetic
metrics. Approved department documents and held-out user questions are required.
