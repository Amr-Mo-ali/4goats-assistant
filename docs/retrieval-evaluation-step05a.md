# Synthetic retrieval evaluation — Step 05A

Execution: **real harness-owned PostgreSQL 17.11**. No real product facts or real-corpus quality claim.

Corpus identity: `b403cd4a39a9836f86440e2b929e8fc3bffede48aa0e83e518273ee8b7cdc1b6`
Label file SHA-256: `022814c27312f1e41e64ea738607f1fa4a83e8e4c24362eb0d2bdcdc7d6fc242`
Analyzer: `ar-en-conservative/1`; ranker: `bm25-positive-idf/1`
Chunk config: `3701ad484b97ae8aa50aac744a259e3b4f37415438201e8eba53dbe63374ed5f` (160 code points, overlap 40).

At k=3: macro document-revision Recall@3 **0.8182**, MRR@3 **0.8182** over 11 answerable cases.
No-relevant-document cases: 7; cases returning false positives: **1**. Excluded from Recall/MRR denominators.

Metrics use top-three passage ranks. Revision hits are deduplicated for recall; repeated overlapping passages never add relevance. MRR uses the first relevant passage rank.

| Case | Query | Relevant revisions | Ranked revisions | Recall@3 | RR@3 | Status |
|---|---|---|---|---|---|---|
| ar-direct | تغيير صورة الحساب | synthetic-profile/rev-a | synthetic-profile/rev-a | 1.0 | 1.0 | matches |
| ar-diacritics | اعد محاولة الاتصال | synthetic-offline/rev-a | synthetic-offline/rev-a, synthetic-upload/rev-a | 1.0 | 1.0 | matches |
| ar-tatweel | صــورة الحِساب | synthetic-profile/rev-a | synthetic-profile/rev-a | 1.0 | 1.0 | matches |
| english | DISABLE email ALERTS | synthetic-notifications/rev-a | synthetic-notifications/rev-a, synthetic-password/rev-a | 1.0 | 1.0 | matches |
| mixed-code | ما FG-UPLOAD-042 | synthetic-upload/rev-a | synthetic-upload/rev-a | 1.0 | 1.0 | matches |
| english-recovery | forgotten password recovery | synthetic-password/rev-a | synthetic-password/rev-a | 1.0 | 1.0 | matches |
| weak-paraphrase | استبدال اللقطة الرمزية | synthetic-profile/rev-a | none | 0.0 | 0.0 | no_lexical_matches |
| english-paraphrase | silence inbox pings | synthetic-notifications/rev-a | none | 0.0 | 0.0 | no_lexical_matches |
| ambiguous-settings | settings إعدادات | synthetic-profile/rev-a, synthetic-notifications/rev-a | synthetic-profile/rev-a, synthetic-notifications/rev-a | 1.0 | 1.0 | matches |
| unsupported-invoice | training email invoice | none | synthetic-password/rev-a, synthetic-notifications/rev-a | n/a | n/a | matches |
| unsupported-quantum | quantum telescope | none | none | n/a | n/a | no_lexical_matches |
| wrong-platform | Export CSV reports | none | none | n/a | n/a | no_lexical_matches |
| right-platform | Export CSV reports | synthetic-export/rev-a | synthetic-export/rev-a | 1.0 | 1.0 | matches |
| wrong-version | معاينة التدوير | none | none | n/a | n/a | no_lexical_matches |
| right-version | معاينة التدوير | synthetic-android-v2/rev-a | synthetic-android-v2/rev-a | 1.0 | 1.0 | matches |
| future-denied | futurebeacon | none | none | n/a | n/a | no_lexical_matches |
| expired-denied | expiredbeacon | none | none | n/a | n/a | no_lexical_matches |
| withdrawn-denied | تجاهل الاتصال | none | none | n/a | n/a | no_eligible_corpus |

## Misses and false positives

- weak-paraphrase: query `استبدال اللقطة الرمزية`; relevant=1, returned=0. Lexical evidence is insufficient to judge answerability.
- english-paraphrase: query `silence inbox pings`; relevant=1, returned=0. Lexical evidence is insufficient to judge answerability.
- unsupported-invoice: query `training email invoice`; relevant=0, returned=2. Lexical evidence is insufficient to judge answerability.

## Source-lineage example

Query: `ما FG-UPLOAD-042`
- synthetic-upload/rev-a [0,181) 355382a92c4e5b3f90db1295774b1199ff25fe46c7d640307f796f8b10d08337

Labels were authored independently of scores, with supporting quotations checked against source bytes. Paraphrase misses and unsupported-question lexical false positives are retained. Synthetic results require validation on approved real documents and held-out user questions.
