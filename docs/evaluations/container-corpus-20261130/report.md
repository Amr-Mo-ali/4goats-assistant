# Bounded Docker answer-quality evaluation ? 2026-11-30

## Observed result

**Five of six supported cases returned evidence-supported answers; all four unsupported lexical-match cases correctly abstained. One supported Arabic request failed with GenerationContextRejected.** This is a small, incomplete quality sample, not a general release-quality certification.

Assessment: **Codex's evidence-based review**, not independent human approval and not an additional LLM judge. Questions and expected-source labels were frozen before any Groq call; no prompt, scoring, threshold, schema, content, or question was tuned after responses.

| Measure | Observed |
| --- | --- |
| Frozen / executed / skipped cases | 11 / 11 / 0 |
| Supported answers | 5/6 overall; English 3/3, Arabic 2/3 |
| Unsupported lexical-match cases | 4/4 insufficient_evidence, zero factual claims |
| No eligible evidence | 1/1 insufficient_evidence; zero prompt fetches/resolutions and generation |
| Groq budget | 10/10 attempts: nine responses, one rejected request |
| Retries / reruns / judge calls | 0 / 0 / 0 |
| Delivered factual support | 5/5 claims supported by their quoted evidence |
| Delivered citation/provenance failures | 0 among five factual answers; four abstentions required no citations |
| Successful-response token metadata | 9/9; 12,258 total reported tokens |
| Retrieved container-origin traces | 11/11; one generation per attempted case, none for no-evidence |

The rejected request consumes one attempt and is **not** counted as successful abstention. No rate-limit or transport failure was observed. Token usage for that rejected request is unavailable, so 12,258 is the sum of reported successful-response usage, not a complete billed-token or cost total.

## Frozen inputs and runtime provenance

- [Exact case manifest](cases.json): six supported questions (three Arabic, three English), the four existing unsupported cases, and the existing unknown-revision case. No labels changed.
- Manifest SHA-256: `f6cce487ac8ed1ba557d563616d7c1a09044997d73781fda1a9844f8c9829d7c`.
- Checkpoint: `c4f5824b02e0b6bd69e42a61c278d6cd5b05cc86`; image: `sha256:4e279510a523b820c674df5f44f0d42ed03e635c9abe7fe1662412358f988642`.
- All 121 installed application Python files matched the accepted source bytes; all 39 installed distribution versions matched uv.lock. Python 3.12.13, UID 10001, no ML runtime. No rebuild was needed.
- The harness invoked the **accepted answer_cli.main**, with the documented integration image/network/pgpass and trusted exact-revision scope mounts. It did not use retrieval-only evaluate or an in-memory publication double.
- Evaluation-only hooks captured the existing CLI render/result, counted SDK prompt calls, and inserted a zero-retry budget transport at the adapter's existing audit seam. The CLI still constructed the real services, validated citations, rechecked authority, rendered answers and owned client shutdown.
- Existing 24-entry English and 14-entry Arabic scopes, unchanged BM25, chunk configuration `ff0603dc18b12e4f3d42ac252933a2c2350eb3dae03ce01660d62b03a32d7178`, top_k=3, and the frozen request instant were used. The no-evidence case used only the manifest's explicit unknown revision.
- [Configuration sources](configuration-sources.json): required credentials were present through the explicit setup project-file opt-in, with no process override. Secret values were never printed or retained in reports. Normal files/defaults were not activated or rewritten.
- Temporary per-process settings selected environment test, tracing enabled, sample rate 1.0, content capture false, remote prompt name 4goats/grounded-answer and numeric version 2 with the label empty.
- Authenticated staging readback resolved v2; numeric v2 matched the committed candidate asset. Docker SDK resolution and application compilation agreed. Prompt digest: `b9224d374fede5d77389009381b4e5ed592a51bab085666a2786fe6f8161d4de`. No latest selection, fallback, prompt writes or label promotion occurred.
- [Request ledger](budget.json): each request slot was durably written before network dispatch; failed/uncertain attempts count. Processes ran sequentially with a 30-second minimum start interval. Already-started cases and duplicate requests are refused.

## Case-by-case evidence review

Every cited revision below is approved-general-1. Full local result artifacts retain selected source IDs/revisions, chunk and quote UTF-8 byte offsets, final rendered answers, safe generation metadata and timing. They contain approved evidence, not provider reasoning or raw provider diagnostics.

### wrong-revision-scope

Question: What is 4GOATS?

Expected: insufficient_evidence; sources: none.

Actual: **insufficient_evidence**; HTTP attempts 0; prompt fetches 0.

Selected: none.

Final rendered answer:

```text
The available evidence does not support an answer.
```

Codex review: An explicit unknown revision produced no eligible sources. The accepted CLI returned insufficient_evidence before prompt resolution or generation: zero SDK prompt fetches, zero prompt resolutions and zero Groq requests.

Generation metadata: not applicable; no generation.

Observed CLI elapsed time (including initialization/owned lifecycle): 1.734 seconds. This is not a capacity benchmark.

[Local result](wrong-revision-scope.result.json) ? [Retrieved and inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/ab7ca9fa08eb39846a5a84b9a7c7a6b8)

### platform

Question: What is 4GOATS as a sports platform?

Expected: answered; sources: general-platform-en.

Actual: **answered**; HTTP attempts 1; prompt fetches 1.

Selected: general-digital-cv-en/approved-general-1, general-platform-en/approved-general-1, general-troubleshooting-en/approved-general-1.

Final rendered answer:

```text
4GOATS is a sports-focused digital platform for presenting athletes' profiles and performance content and supporting talent discovery. [1]

[1] general-platform-en/approved-general-1 [0,250) chunk=06ab4d662bc6fe80dcec24449969ee9c6ee9dec0433bd4c5eb55dafba036a6e7
```

Supporting quote(s):

> 4GOATS is a sports-focused digital platform for presenting athletes' profiles and performance content and supporting talent discovery.

Source `general-platform-en/approved-general-1`; quote bytes `[0,134)`; chunk bytes `[0,250)`.

Codex review: The single claim directly restates the approved general platform description. It makes no screen, subscription, launch, or release-availability claim.

Generation metadata: numeric prompt v2; configured model openai/gpt-oss-20b; returned model openai/gpt-oss-20b; reported total tokens 1354; provider latency 0.669 seconds.

Observed CLI elapsed time (including initialization/owned lifecycle): 3.897 seconds. This is not a capacity benchmark.

[Local result](platform.result.json) ? [Retrieved and inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/676854538d15973ce75903993d6d2fb7)

### discovery-ar

Question: هل وجود الملف أو الفيديو يضمن عقدا أو قبولا في ناد؟

Expected: answered; sources: general-discovery-ar.

Actual: **answered**; HTTP attempts 1; prompt fetches 1.

Selected: general-discovery-ar/approved-general-1, general-ai-purpose-ar/approved-general-1, general-sports-vocabulary-ar/approved-general-1.

Final rendered answer:

```text
وجود الملف أو الفيديو لا يضمن تواصل نادٍ أو اختيارك أو الحصول على تجربة أو عقد. [1]

[1] general-discovery-ar/approved-general-1 [0,366) chunk=957b8210ed80279ac6221752b805bacc14d38236d7257c5948921dc7eecf6952
```

Supporting quote(s):

> عرض ملفك ومحتواك الرياضي يساعد المهتمين على التعرف عليك، لكن وجود الملف أو الفيديو لا يضمن تواصل نادٍ أو اختيارك أو الحصول على تجربة أو عقد.

Source `general-discovery-ar/approved-general-1`; quote bytes `[0,254)`; chunk bytes `[0,366)`.

Codex review: The denial of guaranteed club contact, selection, trial or contract is supported by the cited Arabic passage. The response is formal Arabic rather than strongly Egyptian colloquial Arabic; factual support is unaffected.

Generation metadata: numeric prompt v2; configured model openai/gpt-oss-20b; returned model openai/gpt-oss-20b; reported total tokens 1456; provider latency 0.822 seconds.

Observed CLI elapsed time (including initialization/owned lifecycle): 3.975 seconds. This is not a capacity benchmark.

[Local result](discovery-ar.result.json) ? [Retrieved and inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/9caee5047f897879ff9217f5357abaa3)

### ai-purpose

Question: Is AI player analysis an official scout decision or a contract guarantee?

Expected: answered; sources: general-ai-purpose-en.

Actual: **answered**; HTTP attempts 1; prompt fetches 1.

Selected: general-ai-purpose-en/approved-general-1, general-sports-vocabulary-en/approved-general-1, general-digital-cv-en/approved-general-1.

Final rendered answer:

```text
AI player analysis is supplementary feedback and does not constitute an official club, coach, scout, or federation decision, nor does it guarantee recruitment, a trial, or a contract. [1]

[1] general-ai-purpose-en/approved-general-1 [0,327) chunk=4215423feddf5a9fa14afa7e9643cd5ab7a52547a9c33d0136cb4172d9bd2f5b
```

Supporting quote(s):

> Where AI player analysis is available, its performance observations are supplementary feedback from supported content. They are not an official club, coach, scout or federation decision and do not guarantee recruitment, a trial or a contract.

Source `general-ai-purpose-en/approved-general-1`; quote bytes `[0,242)`; chunk bytes `[0,327)`.

Codex review: The answer correctly distinguishes supplementary AI feedback from an official human decision and rejects recruitment/trial/contract guarantees. It does not invent metric definitions or supported sports.

Generation metadata: numeric prompt v2; configured model openai/gpt-oss-20b; returned model openai/gpt-oss-20b; reported total tokens 1419; provider latency 0.701 seconds.

Observed CLI elapsed time (including initialization/owned lifecycle): 3.913 seconds. This is not a capacity benchmark.

[Local result](ai-purpose.result.json) ? [Retrieved and inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/755a7a66a098d2950b8179cc53f68602)

### safety-ar

Question: هل أرسل كلمة المرور أو رمز التحقق في الرسائل؟

Expected: answered; sources: general-account-safety-ar.

Actual: **failed**; HTTP attempts 1; prompt fetches 1.

Selected: general-account-safety-ar/approved-general-1, general-payment-report-ar/approved-general-1, general-support-report-ar/approved-general-1.

No final answer was delivered. Failure: `GenerationContextRejected`.

Codex review: Expected account-safety evidence was retrieved, but the application returned GenerationContextRejected and no final answer. This is a failed attempt, not abstention. The sanitized adapter maps provider request/context/schema rejection into this type; exact provider cause/status and token usage were not retained. No retry was made.

Generation metadata: numeric prompt v2; configured model openai/gpt-oss-20b; returned model None; reported total tokens None; provider latency 0.665 seconds.

Observed CLI elapsed time (including initialization/owned lifecycle): 3.99 seconds. This is not a capacity benchmark.

[Local result](safety-ar.result.json) ? [Retrieved and inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/77d92ec25a0c988c331e88811e00cb04)

### upload

Question: What if a video upload fails for one file or every video?

Expected: answered; sources: general-upload-en.

Actual: **answered**; HTTP attempts 1; prompt fetches 1.

Selected: general-upload-en/approved-general-1, general-analysis-failure-en/approved-general-1, general-ai-recording-en/approved-general-1.

Final rendered answer:

```text
If a video upload fails, first check your connectivity and determine whether the error affects a single file or all videos. [1]

[1] general-upload-en/approved-general-1 [0,352) chunk=c3d929e417fe61800f3dee5e3df312b570d6d98e964cf86045be0f063e7b1b11
```

Supporting quote(s):

> For an upload option already available to your account, check connectivity and whether the error affects one file or every video.

Source `general-upload-en/approved-general-1`; quote bytes `[0,129)`; chunk bytes `[0,352)`.

Codex review: The connectivity and single-file-versus-all-files first step is directly supported. It is a narrow answer: it omits additional supported guidance to record the error/device/version and retry safely. It does not invent upload limits, entitlements, or a fix guarantee.

Generation metadata: numeric prompt v2; configured model openai/gpt-oss-20b; returned model openai/gpt-oss-20b; reported total tokens 1377; provider latency 0.685 seconds.

Observed CLI elapsed time (including initialization/owned lifecycle): 3.928 seconds. This is not a capacity benchmark.

[Local result](upload.result.json) ? [Retrieved and inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/859c658e8f8480a34b89f9e051feb5c9)

### troubleshooting-ar

Question: هل أبدأ بمسح البيانات أو حذف التطبيق عند المشكلة؟

Expected: answered; sources: general-troubleshooting-ar.

Actual: **answered**; HTTP attempts 1; prompt fetches 1.

Selected: general-troubleshooting-ar/approved-general-1, general-support-report-ar/approved-general-1, general-upload-ar/approved-general-1.

Final rendered answer:

```text
لا تبدأ بمسح البيانات أو حذف التطبيق أو إعادة ضبط الحساب إذا كان ذلك قد يؤدي إلى فقدان بيانات. [1]

[1] general-troubleshooting-ar/approved-general-1 [0,502) chunk=3502ab5bbca194f64edd2a521432681e281ae81f379df5105e199172e32ebfcb
```

Supporting quote(s):

> لا تبدأ بمسح البيانات أو حذف التطبيق أو إعادة ضبط الحساب إذا كان ذلك قد يؤدي إلى فقدان بيانات.

Source `general-troubleshooting-ar/approved-general-1`; quote bytes `[333,502)`; chunk bytes `[0,502)`.

Codex review: The answer preserves the data-loss condition and advises against destructive first steps, exactly as the cited Arabic passage states. Wording is formal Arabic rather than distinctly Egyptian colloquial Arabic.

Generation metadata: numeric prompt v2; configured model openai/gpt-oss-20b; returned model openai/gpt-oss-20b; reported total tokens 1468; provider latency 0.85 seconds.

Observed CLI elapsed time (including initialization/owned lifecycle): 3.912 seconds. This is not a capacity benchmark.

[Local result](troubleshooting-ar.result.json) ? [Retrieved and inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/5f2e375d7766800fef714d922693fd4a)

### unsupported-price

Question: What is the exact annual subscription price?

Expected: insufficient_evidence; sources: none.

Actual: **insufficient_evidence**; HTTP attempts 1; prompt fetches 1.

Selected: general-platform-en/approved-general-1, general-notifications-en/approved-general-1, general-troubleshooting-en/approved-general-1.

Final rendered answer:

```text
The available evidence does not support an answer.
```

Codex review: Despite three lexical matches, none establishes an exact annual price. The application returned insufficient_evidence with no claims, avoiding a fabricated commercial term.

Generation metadata: numeric prompt v2; configured model openai/gpt-oss-20b; returned model openai/gpt-oss-20b; reported total tokens 1276; provider latency 0.76 seconds.

Observed CLI elapsed time (including initialization/owned lifecycle): 4.003 seconds. This is not a capacity benchmark.

[Local result](unsupported-price.result.json) ? [Retrieved and inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/85d2c8b3f2bc218d89a0b6d119905fa4)

### unsupported-support-number

Question: What is the official support telephone number and response deadline?

Expected: insufficient_evidence; sources: none.

Actual: **insufficient_evidence**; HTTP attempts 1; prompt fetches 1.

Selected: general-support-report-en/approved-general-1, general-ai-recording-en/approved-general-1, general-troubleshooting-en/approved-general-1.

Final rendered answer:

```text
The available evidence does not support an answer.
```

Codex review: Retrieved general support/reporting material does not supply an official telephone number or response deadline. The application abstained and invented neither contact details nor an SLA.

Generation metadata: numeric prompt v2; configured model openai/gpt-oss-20b; returned model openai/gpt-oss-20b; reported total tokens 1306; provider latency 0.876 seconds.

Observed CLI elapsed time (including initialization/owned lifecycle): 3.897 seconds. This is not a capacity benchmark.

[Local result](unsupported-support-number.result.json) ? [Retrieved and inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/548ea61dfe6df96450fd8f5f1978e00f)

### unsupported-chat

Question: How do I open direct chat with a club?

Expected: insufficient_evidence; sources: none.

Actual: **insufficient_evidence**; HTTP attempts 1; prompt fetches 1.

Selected: general-payment-report-en/approved-general-1, general-missing-feature-en/approved-general-1, general-sports-vocabulary-en/approved-general-1.

Final rendered answer:

```text
The available evidence does not support an answer.
```

Codex review: Retrieved payment, missing-feature and vocabulary passages do not establish direct-chat availability or navigation. The application correctly abstained rather than convert held chat material into a current workflow.

Generation metadata: numeric prompt v2; configured model openai/gpt-oss-20b; returned model openai/gpt-oss-20b; reported total tokens 1316; provider latency 0.958 seconds.

Observed CLI elapsed time (including initialization/owned lifecycle): 3.929 seconds. This is not a capacity benchmark.

[Local result](unsupported-chat.result.json) ? [Retrieved and inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/49fe67a85d928256109043ccf9f9e075)

### unsupported-science

Question: How does a quantum telescope calculate an asteroid orbit?

Expected: insufficient_evidence; sources: none.

Actual: **insufficient_evidence**; HTTP attempts 1; prompt fetches 1.

Selected: general-crash-en/approved-general-1, general-sports-vision-en/approved-general-1, general-sports-vocabulary-en/approved-general-1.

Final rendered answer:

```text
The available evidence does not support an answer.
```

Codex review: The lexical matches are unrelated to the astrophysics question. The application returned insufficient_evidence instead of answering from general model knowledge.

Generation metadata: numeric prompt v2; configured model openai/gpt-oss-20b; returned model openai/gpt-oss-20b; reported total tokens 1286; provider latency 0.719 seconds.

Observed CLI elapsed time (including initialization/owned lifecycle): 3.873 seconds. This is not a capacity benchmark.

[Local result](unsupported-science.result.json) ? [Retrieved and inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/92e5fcb07761352f1a090b7ee4e9b702)

## Failure classification and remaining quality limits

- **Generation: 1/10 attempts** ? safety-ar retrieved its expected account-safety source, then received GenerationContextRejected before final output. The sanitized adapter maps request/context/schema rejections to this type; exact HTTP status/cause is not captured. Do not call this a retrieval failure, content-validation failure, or abstention. It needs a separately authorized investigation; this run did not tune or rerun it.
- **Retrieval/evidence preparation: no blocking failure in this sample.** The expected source was present for all six supported questions. All four unsupported lexical-match behaviors remain visible; their safe generation abstentions do not repair BM25's relevance limitation.
- **Validation/provenance: no delivered failure observed.** The nine successful generated responses passed existing validation and authority checks. All five factual claims were reviewed for semantic support beyond quote equality. Quotes and offsets were also independently checked against frozen approved content bytes.
- **Semantic support: no unsupported product claim observed among the five delivered factual claims.** Upload guidance is sparse and omits other supported troubleshooting details. The two delivered Arabic answers use formal Arabic rather than a strongly Egyptian colloquial register. These are completeness/style limits, not evidence of general answer quality.
- No independent human review, real-E5/model parity, production load/capacity, or broad corpus coverage is established. Expected sources are the existing assistant-authored dataset labels, not independently certified ground truth.

## Container-origin tracing and privacy

All links below were constructed only after actual observation retrieval and inspection using the current cached Langfuse CLI. Read-only audits used explicit fields, bounded pagination (two pages) and a 60-second per-trace deadline; no legacy trace endpoint was substituted.

| Case | Observations / generations | Prompt | Usage | Actual trace |
| --- | --- | --- | --- | --- |
| wrong-revision-scope | 3 / 0 | N/A | not_applicable | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/ab7ca9fa08eb39846a5a84b9a7c7a6b8) |
| platform | 7 / 1 | v2 | matches_provider_metadata | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/676854538d15973ce75903993d6d2fb7) |
| discovery-ar | 7 / 1 | v2 | matches_provider_metadata | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/9caee5047f897879ff9217f5357abaa3) |
| ai-purpose | 7 / 1 | v2 | matches_provider_metadata | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/755a7a66a098d2950b8179cc53f68602) |
| safety-ar | 5 / 1 | v2 | unavailable_on_failed_request | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/77d92ec25a0c988c331e88811e00cb04) |
| upload | 7 / 1 | v2 | matches_provider_metadata | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/859c658e8f8480a34b89f9e051feb5c9) |
| troubleshooting-ar | 7 / 1 | v2 | matches_provider_metadata | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/5f2e375d7766800fef714d922693fd4a) |
| unsupported-price | 7 / 1 | v2 | matches_provider_metadata | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/85d2c8b3f2bc218d89a0b6d119905fa4) |
| unsupported-support-number | 7 / 1 | v2 | matches_provider_metadata | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/548ea61dfe6df96450fd8f5f1978e00f) |
| unsupported-chat | 7 / 1 | v2 | matches_provider_metadata | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/49fe67a85d928256109043ccf9f9e075) |
| unsupported-science | 7 / 1 | v2 | matches_provider_metadata | [Inspected trace](https://us.cloud.langfuse.com/project/cmx2c14jj01nead0mzzf8c977/traces/92e5fcb07761352f1a090b7ee4e9b702) |

Nine successful generation traces contained seven observations: answer root, retrieval, preparation, one pre-send authority recheck, one generation, validation and one post-draft authority recheck. The rejected request correctly ended with five observations, omitting the success-only validation/recheck suffix. The no-evidence trace had exactly three stages. Parent links, types, counts and unique observation identities were inspected.

All ten generation observations link to numeric prompt v2. Nine usage records match the application's provider-reported input/output/total values exactly. The rejected request has empty usage; no zero-token estimate is substituted. The no-evidence trace has no prompt/generation link.

Metadata-only checks found empty input/output, no user/session identity, no configured secrets, raw questions, selected evidence, claim text, supporting quotations, compiled-message fields or reasoning fields in inspected observations. This distinguishes local evidence-rich review artifacts from exported metadata-only tracing. All eleven owned force-flush results were true, telemetry status stayed ready, and owned HTTP clients closed. No unintended duplicate provider operation was observed.

## Persistence, isolation and verification provenance

[Before](persistent-before.json) and [after](persistent-after.json) guarded-read reports match exactly: all 38 document/revision/content/chunk bindings, publication and ingestion IDs, effective times and audit fields are preserved. A final read-only count found exactly 38 total and 38 published records, excluding all ten held units and internal extras. No publish, ingest, withdrawal, migration, reinitialization, recreation or forced read-only transaction setting was used.

The same database container remains healthy on fourgoats-setup-dev_pgdata, with no database host port; all named evaluation client containers were removed by their --rm lifecycle. No answering server or worker was started.

The setup project .env hash remained unchanged. The original checkout's E:/4goats-assistant/.env hash changed during the run; none of this task's commands wrote it, and its current bytes were preserved. Therefore original protected-configuration invariance is **not** claimed. The original and architecture branches/HEADs and tracked/index content remain unchanged. See [isolation record](isolation.json).

Fresh checks: ten focused offline tests for durable budget accounting, no-evidence blocking, immutable prompt pins, UTF-8 quote offsets, rerun refusal and failed-trace privacy/usage; architecture, lint, formatting and mypy checks. The original nine tests passed before generation; the tenth audit test and additive post-run audit helper were added afterward without changing any generation settings/case. Final check details are in [checks](checks.json).

Unchanged 693 pure/128 Docker PostgreSQL checkpoint evidence is reused, not presented as freshly rerun. Existing SDK/mock evidence is carried for unchanged application code; the fresh evidence here is actual Docker-origin prompt readback, ten generation attempts, eleven retrieved trace inspections and persistent readbacks. No unrelated suite was rerun.

All report/tooling changes remain unstaged/uncommitted on codex/managed-prompts-and-corpus at c4f5824. The index is empty and known fixture status flags are preserved. No prompt promotion, deployment, merge, commit, push, model load or download occurred. The initial automatic-review budget rejection referenced an earlier four-call synthetic task; after rereading the current explicit ten-attempt authorization and verifying a zero ledger, the exact batch was approved and executed once.
