# Step 05B: frozen local semantic comparison

Real multilingual-e5-small CPU inference over real persisted, guarded PostgreSQL sources.
Synthetic diagnostics only; no calibrated abstention threshold or production-quality claim.

## Reproducible profile and inputs

Model: `intfloat/multilingual-e5-small` at immutable revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`.
Embedding profile: `54b43ef438a91aa515b7c99523f6d7a188e01605eb13f9d6a06b625835440c87`; dimension 384; effective limit 512 tokens including prefixes/special tokens.
Original text + `query: ` / `passage: ` once; encode prompt is explicitly empty. L2-normalized float vectors; exact cosine, no fusion/reranker/threshold.
Corpus definition SHA-256: `1bf182981dd8dd206ccae859400bbda84b3b19c19adc734409cb684f9eeee4e4`
Labels SHA-256: `022814c27312f1e41e64ea738607f1fa4a83e8e4c24362eb0d2bdcdc7d6fc242`
Complete source corpus identity: `b403cd4a39a9836f86440e2b929e8fc3bffede48aa0e83e518273ee8b7cdc1b6`
Frozen chunk config: `3701ad484b97ae8aa50aac744a259e3b4f37415438201e8eba53dbe63374ed5f` (160/40).
All 18 cases, contexts, support labels, original passages, and evaluation times match committed Step 05A.
11 answerable cases; seven unsupported cases excluded from Recall/MRR denominators.
Metrics use top-k passage ranks; relevant revisions are deduplicated, so overlapping chunks cannot add recall.

## Quality results

| Ranker | Recall@1 | Recall@3 | MRR@3 | Unsupported cases with hits / 7 |
|---|---|---|---|---|
| BM25 | 0.7727 | 0.8182 | 0.8182 | 1 |
| E5 exact cosine | 0.8182 | 0.9545 | 0.8939 | 6 |

| Case | Relevant revisions | BM25 top 3 | E5 top 3 | BM25 Recall@3 / RR@3 | E5 Recall@3 / RR@3 |
|---|---|---|---|---|---|
| ar-direct | synthetic-profile/rev-a | synthetic-profile/rev-a | synthetic-profile/rev-a, synthetic-upload/rev-a, synthetic-product-overview/rev-a | 1.0 / 1.0 | 1.0 / 1.0 |
| ar-diacritics | synthetic-offline/rev-a | synthetic-offline/rev-a, synthetic-upload/rev-a | synthetic-offline/rev-a, synthetic-upload/rev-a, synthetic-profile/rev-a | 1.0 / 1.0 | 1.0 / 1.0 |
| ar-tatweel | synthetic-profile/rev-a | synthetic-profile/rev-a | synthetic-offline/rev-a, synthetic-product-overview/rev-a, synthetic-profile/rev-a | 1.0 / 1.0 | 1.0 / 0.3333333333333333 |
| english | synthetic-notifications/rev-a | synthetic-notifications/rev-a, synthetic-password/rev-a | synthetic-notifications/rev-a, synthetic-upload/rev-a, synthetic-password/rev-a | 1.0 / 1.0 | 1.0 / 1.0 |
| mixed-code | synthetic-upload/rev-a | synthetic-upload/rev-a | synthetic-upload/rev-a, synthetic-product-overview/rev-a, synthetic-profile/rev-a | 1.0 / 1.0 | 1.0 / 1.0 |
| english-recovery | synthetic-password/rev-a | synthetic-password/rev-a | synthetic-password/rev-a, synthetic-upload/rev-a, synthetic-notifications/rev-a | 1.0 / 1.0 | 1.0 / 1.0 |
| weak-paraphrase | synthetic-profile/rev-a | none | synthetic-profile/rev-a, synthetic-upload/rev-a, synthetic-offline/rev-a | 0.0 / 0.0 | 1.0 / 1.0 |
| english-paraphrase | synthetic-notifications/rev-a | none | synthetic-notifications/rev-a, synthetic-password/rev-a, synthetic-product-overview/rev-a | 0.0 / 0.0 | 1.0 / 1.0 |
| ambiguous-settings | synthetic-profile/rev-a, synthetic-notifications/rev-a | synthetic-profile/rev-a, synthetic-notifications/rev-a | synthetic-product-overview/rev-a, synthetic-profile/rev-a, synthetic-upload/rev-a | 1.0 / 1.0 | 0.5 / 0.5 |
| unsupported-invoice | none | synthetic-password/rev-a, synthetic-notifications/rev-a | synthetic-password/rev-a, synthetic-notifications/rev-a, synthetic-upload/rev-a | None / None | None / None |
| unsupported-quantum | none | none | synthetic-upload/rev-a, synthetic-product-overview/rev-a, synthetic-password/rev-a | None / None | None / None |
| wrong-platform | none | none | synthetic-profile/rev-a, synthetic-product-overview/rev-a, synthetic-upload/rev-a | None / None | None / None |
| right-platform | synthetic-export/rev-a | synthetic-export/rev-a | synthetic-export/rev-a, synthetic-profile/rev-a, synthetic-product-overview/rev-a | 1.0 / 1.0 | 1.0 / 1.0 |
| wrong-version | none | none | synthetic-product-overview/rev-a, synthetic-profile/rev-a, synthetic-upload/rev-a | None / None | None / None |
| right-version | synthetic-android-v2/rev-a | synthetic-android-v2/rev-a | synthetic-android-v2/rev-a, synthetic-product-overview/rev-a, synthetic-profile/rev-a | 1.0 / 1.0 | 1.0 / 1.0 |
| future-denied | none | none | synthetic-product-overview/rev-a, synthetic-profile/rev-a, synthetic-notifications/rev-a | None / None | None / None |
| expired-denied | none | none | synthetic-password/rev-a, synthetic-notifications/rev-a, synthetic-product-overview/rev-a | None / None | None / None |
| withdrawn-denied | none | none | none | None / None | None / None |

## Paraphrases, regressions and unsupported questions

- ar-tatweel: BM25 recall/RR=1.0/1.0; E5=1.0/0.3333333333333333.
- mixed-code: BM25 recall/RR=1.0/1.0; E5=1.0/1.0.
- weak-paraphrase: BM25 recall/RR=0.0/0.0; E5=1.0/1.0.
- english-paraphrase: BM25 recall/RR=0.0/0.0; E5=1.0/1.0.
- ambiguous-settings: BM25 recall/RR=1.0/1.0; E5=0.5/0.5.
- Unsupported unsupported-invoice: BM25 returned 2, E5 returned 3 passages. None is labeled supporting evidence.
- Unsupported unsupported-quantum: BM25 returned 0, E5 returned 3 passages. None is labeled supporting evidence.
- Unsupported wrong-platform: BM25 returned 0, E5 returned 3 passages. None is labeled supporting evidence.
- Unsupported wrong-version: BM25 returned 0, E5 returned 3 passages. None is labeled supporting evidence.
- Unsupported future-denied: BM25 returned 0, E5 returned 3 passages. None is labeled supporting evidence.
- Unsupported expired-denied: BM25 returned 0, E5 returned 3 passages. None is labeled supporting evidence.
- Unsupported withdrawn-denied: BM25 returned 0, E5 returned 0 passages. None is labeled supporting evidence.

Cosine values and BM25 weights are different scales and neither is answer confidence. E5 deliberately returns top-k even for unrelated queries when eligible corpus exists; do not infer an abstention threshold from these 18 examples.

## Runtime evidence and timings

OS: Windows-11-10.0.26300-SP0; CPU: Intel64 Family 6 Model 158 Stepping 13, GenuineIntel; logical CPUs: 16.
Device CPU; Torch intra-op threads 2; encode batch size 8; cached pinned weights. No cross-request vector cache; inference is repeated per request/reselection.
Dependencies: `{"huggingface-hub": "0.36.2", "numpy": "2.5.5", "sentence-transformers": "5.1.1", "tokenizers": "0.22.2", "torch": "2.9.1", "transformers": "4.57.3"}`

| Phase | Seconds |
|---|---|
| model initialization wall (imports + load) | 28.431886 |
| model load | 2.099184 |
| BM25 retrieval wall, 18 cases | 13.641131 |
| E5 retrieval wall, 18 cases | 17.458666 |
| query encode | 0.363972 |
| passage encode | 2.227566 |
| exact cosine scoring | 0.003869 |

Sample counts: `{"evaluation_cases": 18, "formatted_tokens": 4794, "passage_encodings": 121, "query_encodings": 17, "ranking_rounds": 17}`
Actual runtime checks: `{"batch_order_matches_single": true, "default_prompt_suppressed": true, "dimension": 384, "incompatible_profiles_rejected_before_encode": true, "oversized_rejected_before_encode": true, "oversized_tokens": 1805, "probe_texts_per_role": 2, "role_prefixes_once": true, "stricter_token_limit_enforced": true, "token_counts_match_encode": true}`

Model initialization includes runtime import/load overhead; model load excludes imports. Query/passage encode timings exclude tokenizer validation and vector checks. Cosine scoring excludes shared sorting and source rechecks; full retrieval wall time includes those. Single-run diagnostics, not latency/capacity benchmarks.

## Citation sample

- synthetic-upload/rev-a [0,181) 355382a92c4e5b3f90db1295774b1199ff25fe46c7d640307f796f8b10d08337
- synthetic-product-overview/rev-a [209,425) f6b6be7b7e972c0e02dc76af3bc5371af402365386923eb12ad1a33a56d40524
- synthetic-profile/rev-a [0,168) 320cdc22ef56fa61b0b840a5dce152a44e5df65881d71612d3ccfef967e72cc5

Guarded selected-source rechecks remain required; no atomic cross-source snapshot or lasting authorization for later caching/generation is claimed. Real approved department documents and held-out user questions are required before selecting a retrieval approach.
