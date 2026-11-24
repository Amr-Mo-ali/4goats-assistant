# Step 05A: bounded lexical retrieval

`LexicalRetrieval(reader, RevisionScope(...)).retrieve(request)` returns ranked
source passages from persisted chunk sets. Configure `PostgresChunkSetCatalog` as
the production storage reader; the evaluation reference double is explicitly a test
tool. No corpus discovery, indexing service, LLM, embeddings, vector database,
HTTP endpoint, external paid service, stemming, or query rewriting is included.

## Request, results, and trusted scope

`RevisionScope` contains an immutable, nonempty, duplicate-free tuple of validated
revision identities and immutable `RetrievalLimits`. Configure it in trusted
application code. Query text cannot add revisions or cause source references to be
opened. Scope enumeration is sorted by document ID/revision; corpus-wide discovery
and maintaining an authorized corpus registry remain later responsibilities.

`RetrievalRequest` contains query text, existing frozen `RequestContext`, explicit
timezone-aware time, an exact lowercase 64-hex chunk configuration ID, and positive
integer `top_k`. Time is normalized through the existing UTC audit-time validator.
Wrong types, naive/unrepresentable time, blank or punctuation-only analyzed queries,
and request/scope limits fail with static `InvalidRetrievalInput`. Numeric limits
reject bool, floats, strings, and other non-exact Python integers.

`RetrievalResult` and `RetrievedPassage` are immutable. A passage contains its rank,
BM25 score, original immutable chunk, full publication snapshot, ingestion identity
and original ingestion time, and analyzer/ranker versions. The nested chunk retains
exact text, source reference, revision, content SHA-256, configuration identity,
chunk ID, and half-open byte interval. Neither analysis nor scoring changes source
bytes, line endings, text, offsets, or identities. Source bodies are excluded from
request/result repr output through their nested contracts.

| Outcome | Meaning |
|---|---|
| `matches` | At least one positive lexical score survived selected-binding checks |
| `no_eligible_corpus` | No scoped, configured persisted set was available after guarded reads/rechecks |
| `no_lexical_matches` | Available eligible corpus had no analyzed query-term matches |
| `InvalidRetrievalInput` | Invalid request, scope, time, or limits |
| `ChunkReadBudgetExceeded` | Complete scan/recheck could not fit the configured work allowance |
| Existing catalog/schema/corruption errors | Storage failed or stored data is inconsistent; never converted into no matches |

Missing publications, withdrawn sources, request-ineligible sources, and absent
configuration sets are expected exclusions. Corruption and driver errors propagate
as their existing sanitized typed failures, including during final rechecks.

## Authority and concurrent changes

Each candidate is loaded through the existing guarded-read operation. That operation
locks the publication row, checks published state and current metadata eligibility,
and captures a coherent source/manifest/chunk view. Only after those checks and full
stored-data validation do passages enter analysis, BM25 statistics, or ranking.
Higher-scoring ineligible material cannot influence IDF, average length, or result slots.

Selected revisions are read again through the same guarded path. The full returned
receipt/source/configuration/chunk binding must equal the ranked snapshot. Missing,
withdrawn, ineligible, missing-set, or changed bindings are removed from the corpus;
statistics and top_k are recomputed. Each failed round permanently removes at least
one revision. There are at most scope-size + 1 ranking rounds, with at most top_k
selected revision checks per round, also bounded by cumulative read budgets.
An exhausted budget returns an error, not partial results or a false no-match claim.

Analysis, reconstruction, and ranking occur outside publication locks. Each selected
source has its own guarded transaction snapshot; there is no atomic cross-document
snapshot. A withdrawal committed before that source's recheck begins prevents its
return. A concurrent withdrawal may commit after its check, including while another
source is being checked. The final result does not grant authority for later caching,
generation, or delivery. Those use-time boundaries need their own current-state and
eligibility policy. The explicit request time is reused across checks; there is no
hidden wall-clock read or claim that eligibility remains true indefinitely.

## Analyzer ar-en-conservative/1

The query and original passage search views use the same function:

1. Unicode NFC, then Unicode `casefold()` (including Latin case folding).
2. Fold Arabic alef forms `أ إ آ ٱ` to `ا` and `ى` to `ي`.
3. Remove tatweel U+0640 and Arabic nonspacing marks in U+0610–061A,
   U+064B–065F, U+0670, and U+06D6–06ED. Other letters/accents remain distinct;
   ta marbuta, waw-hamza, and ya-hamza are not folded.
4. Map Unicode decimal digits to ASCII digit values. Tokenize Unicode alphanumeric
   runs, preserving internal single hyphens/underscores between such runs.

Examples: `أَعِدْ` becomes `اعد`; `صــورة` becomes `صورة`; `FG-UPLOAD-٠٤٢`
becomes `fg-upload-042`. The whole error code is one token. Hyphenless or differently
split codes need not match. Punctuation, emoji, and isolated connectors contribute
no terms. Token boundaries are lexical rather than semantic; no Arabic article
removal, stemming, synonyms, stopword removal, or semantic expansion is performed.
Latin accents remain meaningful after NFC. Unicode behavior uses the pinned Python
3.12 runtime; analyzer changes require a version increment.

## BM25 positive IDF baseline, version 1

For every eligible persisted **chunk** d, use:

```text
score(q,d) = sum over distinct analyzed query terms t:
  ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))
  * tf(t,d) * (k1 + 1)
  / (tf(t,d) + k1 * (1 - b + b * length(d)/average_length))
k1 = 1.2; b = 0.75
```

N is the number of eligible chunks; df counts chunks containing the term at least
once. tf is raw analyzed occurrence count; length is analyzed token count. No query
term-frequency multiplier is used: repeated query terms count once. Sorted unique
query terms make summation reproducible. Empty analyzed chunks count in N and
average length but score zero. If all chunks analyze empty, every score is zero.
Only positive scores are returned. There is no minimum answerability threshold.

Ties sort by document ID, revision, start byte, end byte, then chunk ID, independently
of input ordering. `top_k` applies after eligibility filtering and returns passages;
overlapping passages may still occupy multiple slots. The evaluator deduplicates
revision relevance rather than counting repeated passages as additional relevant docs.

The baseline follows the BM25 term-saturation/length-normalization form in the
[Stanford IR text](https://nlp.stanford.edu/IR-book/html/htmledition/okapi-bm25-a-non-binary-model-1.html)
and the positive-IDF formula/default parameters documented by
[Apache Lucene BM25Similarity](https://lucene.apache.org/core/9_12_1/core/org/apache/lucene/search/similarities/BM25Similarity.html).
It is not an assertion of bit-identical Lucene scoring or production-quality tuning.
A BM25 score is not answer confidence or a probability that the passage answers
the question. Vocabulary mismatch and incidental overlap remain explicit failures.

## Budgets and complexity

Development defaults, configurable by trusted application code:

| Limit | Default |
|---|---|
| Query code points | 512 |
| top_k | 20 maximum |
| Scoped revisions (maximum candidate documents) | 32 |
| Loaded source bytes, cumulative | 2 MiB |
| Loaded chunk rows, cumulative | 2,000 |
| Loaded original chunk-text bytes, cumulative | 4 MiB |
| Loaded identity/metadata/audit-ID/manifest bytes, cumulative | 4 MiB |
| Chunk reconstruction window-character upper bound, cumulative | 4,000,000 |

The request-local `ChunkReadBudget` is mutable accounting, separate from immutable
limits. Optional budgeted guarded reads lock and inspect SQL byte lengths before
fetching original binary source fields. After eligibility, they reserve manifest
bytes and use a limited ordered subquery to inspect at most remaining-chunks + 1
rows before loading chunk text. The extra row detects budget exhaustion; it is
never a silently truncated search corpus. Existing unbudgeted Step 04B callers
retain their original behavior. No schema/version migration is needed.

If the source preflight finds no publication, that read returns `SourceNotFound`
immediately. PostgreSQL does not row-lock absence: a publication committed after
that statement must not be fetched by a subsequent statement without reservation.
A new operation can observe the new publication and enforce its budgets normally.

Reconstruction also reserves a conservative maximum window-character count derived
from source length and configuration before creating chunks. This prevents a corrupt
manifest from requesting extreme overlap work despite missing chunk rows. The bound
includes whitespace-only windows and can deliberately reject some whitespace-heavy
sets conservatively. Initial, denied, and repeated selected-source reads consume
their applicable allowance. Rechecks are not free. Fixed-size SQL fields, tuple/object
overhead, duplicate reconstruction buffers, and the database's own memory are not
an exact process-RSS accounting claim.

For C loaded chunks, T analyzed tokens, U distinct query terms and R validation
rounds, the in-memory ranking implementation uses approximately O(R*(T + C*U +
C log C)) work and O(T + C) memory in addition to source/manifest/tuple storage.
The SQL and source work are bounded by scope and allowances, but there is no global
wall-clock deadline or capacity guarantee. Existing per-statement timeouts remain.
This synchronous reference scan is not a scalable production search index.

## Reproducible synthetic evaluation

The checked-in corpus and labels live in `examples/retrieval/`. They contain only
imaginary training procedures and reuse the existing product/mobile fixtures.
Supporting quotations and relevant revision labels were authored independently
of retrieval scores. The reference command does not access a database:

```powershell
uv run --locked --no-sync python scripts/retrieval_evaluation.py --output docs/retrieval-evaluation-reference-step05a.md
```

The real persisted evaluation uses only the existing harness-owned database:

```powershell
uv run --locked --no-sync python scripts/verify_postgres.py --native-bin 'C:\Program Files\PostgreSQL\17\bin' --evaluate-retrieval
```

Docker is the harness default if native binaries are omitted; execution remains
unverified unless actually run. `--postgres` on the evaluation script refuses an
unmarked database. The native harness creates/cleans its disposable cluster; the
evaluation creates its own exact UUID-owned schema. No production database is used.

At k=3, recall is the fraction of labeled relevant revisions present among the first
three passages; hits are deduplicated by document ID and revision. MRR is reciprocal
rank of the first relevant passage, or zero when absent. Metrics are macro-averaged
over answerable cases. No-relevant-document cases are excluded from those denominators
and reported separately, including false-positive returns. Matching common words in
an unsupported question does not make it answerable. There are no quality-threshold
tests that turn misses into passes.

See the [real persisted report](retrieval-evaluation-step05a.md) and the explicitly
labeled [reference report](retrieval-evaluation-reference-step05a.md) for aggregate
metrics, all cases, failures, corpus/label/config identities, and citations. Synthetic
results establish reproducibility, not quality on real department documents. The next
evaluation needs an approved real corpus and held-out user questions. Semantic
retrieval should be measured for paraphrase recall while preserving authority,
bounded work, exact citations, and honest treatment of unsupported questions.
