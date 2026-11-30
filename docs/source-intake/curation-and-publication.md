# Curated corpus, owner decisions and publication workflow - 2026-11-30

Current status: the subsequent [container slice](../container-verification.md) configured
a task-owned development target and persisted the 38 approved general documents.
The native/disposable results and blockers below describe the earlier curation stage.
Frozen corpus content/metadata and the ten holds are unchanged.

Content owner and approving authority: **Amr Mohamed**, as explicitly confirmed by the
user. Original source identity remains each supplied file and its reported team/context.
The publisher is a separately configured trusted application actor; owner metadata
does not add anyone to PublicationAuthorization.

The original nine-draft corpus.json and its approval checklist remain historical
checkpoint evidence. The current curated-corpus.json separates 38 ready general
derivatives from 10 specific factual/applicability holds. publication-plan.json freezes
the explicit delegated owner decisions and complete DocumentMetadata. The original
review worksheet stays byte-for-byte unchanged with its historical false flags;
new approval is carried in the separate plan, not inferred from that worksheet.

General knowledge is approved for Android, iOS and web with version_independent scope.
This applies only to genuinely general descriptions and conditional guidance. It does
not prove that an app feature exists on every platform, resolve an unconfirmed policy,
or map Flutter's reported 0.0.10+5 repository build to current deployed clients.

Each derivative has exact raw filename, SHA-256, line spans and transformations.
Arabic originals remain intact; curated translations are separate UTF-8 derivatives.
The owner/reviewer field binds the approving owner under the user's delegation;
it does not assert a separate manual translation-certification session.

## Current dry run and availability

curated-dry-run.json verifies all four raw digests/mappings before approval preparation.
Ready does not mean persisted. No explicit local development/intake target or publisher
configuration was supplied. The existing adapter reads libpq process/service settings;
no PG target variables were present, and no persistent database was contacted.
Publication into a persistent application target remains blocked until an operator
explicitly designates that target and supplies trusted publisher configuration.

The actual import is verified only in a task-owned disposable native PostgreSQL
instance with an ownership marker and isolated schemas. The disposable test actor is
publisher, from trusted test configuration, not Amr Mohamed. Never copy that test
authorization into a real target merely because the content owner is known.

## Ready documents

Every row below has owner Amr Mohamed, public/approved metadata, Android/iOS/web
version-independent applicability, and revision approved-general-1. Effective times
are stored once in publication-plan.json; retries never regenerate them.

| Document ID | Title | Language | Raw source and lines |
| --- | --- | --- | --- |
| general-platform-en | What 4GOATS is | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:35-52; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:458-465 |
| general-platform-ar | ما هي 4GOATS؟ | ar | 4GOATS_knowledge_base.md:14-15; 4GOATS_knowledge_base.md:307-308 |
| general-sports-vision-en | Sports coverage and product vision | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:43-52; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:461-462 |
| general-audiences-en | Players and sports stakeholders | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:80-123 |
| general-player-profile-en | Keeping a player profile useful | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:137-149; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:474-475 |
| general-player-profile-ar | تنظيم الملف الرياضي | ar | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:137-149; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:474-475 |
| general-digital-cv-en | A sports profile as a digital CV | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:160-177 |
| general-discovery-en | Talent visibility does not guarantee recruitment | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:256-264; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:471-472; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:495-496 |
| general-discovery-ar | هل تضمن المنصة القبول في نادٍ؟ | ar | 4GOATS_knowledge_base.md:367-368 |
| general-content-tips-en | Preparing clear performance content | en | 4GOATS_knowledge_base.md:370-378 |
| general-content-tips-ar | نصائح لعرض المحتوى الرياضي | ar | 4GOATS_knowledge_base.md:370-378 |
| general-sports-vocabulary-en | Sports vocabulary | en | 4GOATS_knowledge_base.md:511-515 |
| general-sports-vocabulary-ar | مصطلحات رياضية | ar | 4GOATS_knowledge_base.md:511-515 |
| general-account-safety-en | Protecting passwords and verification codes | en | 4GOATS_knowledge_base.md:229-230; 4GOATS_knowledge_base.md:383-384; 4GOATS_knowledge_base.md:421-422 |
| general-account-safety-ar | حماية كلمة المرور ورمز التحقق | ar | 4GOATS_knowledge_base.md:229-230; 4GOATS_knowledge_base.md:383-384; 4GOATS_knowledge_base.md:421-422 |
| general-community-safety-en | Respectful and safe community content | en | 4GOATS_knowledge_base.md:222-227 |
| general-ai-purpose-en | What AI player analysis means | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:214-217; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:239-250; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:481-485 |
| general-ai-purpose-ar | معنى تحليل أداء اللاعب بالذكاء الاصطناعي | ar | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:214-217; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:239-250; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:481-485 |
| general-ai-recording-en | Why recording conditions can affect AI feedback | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:231-244; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:484-485 |
| general-ai-recording-ar | تأثير التصوير على ملاحظات التحليل | ar | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:231-244; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:484-485 |
| general-troubleshooting-en | Safe first steps for an app problem | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:394-405 |
| general-troubleshooting-ar | خطوات آمنة عند حدوث مشكلة | ar | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:394-405 |
| general-crash-en | When the app freezes or will not open | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:407-412 |
| general-missing-feature-en | When a feature or button is missing | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:413-418; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:509-510 |
| general-profile-save-en | When profile edits do not save | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:151-157; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:419-423 |
| general-upload-en | When an available video upload fails | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:199-211; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:425-430 |
| general-upload-ar | تعذر رفع فيديو متاح لحسابك | ar | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:199-211; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:425-430 |
| general-analysis-failure-en | When available analysis is missing or fails | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:432-436 |
| general-qr-help-en | When an existing profile QR or share link will not open | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:176-180; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:438-442 |
| general-notifications-en | Troubleshooting missing notifications | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:444-447 |
| general-notifications-ar | عدم وصول الإشعارات | ar | 4GOATS_knowledge_base.md:292-293 |
| general-signin-en | Describing a sign-in or recovery problem | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:449-452 |
| general-support-report-en | Preparing a useful problem report | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:394-405; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:509-513 |
| general-support-report-ar | إعداد وصف مفيد للمشكلة | ar | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:394-405; 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:509-513 |
| general-payment-report-en | Describing a payment problem safely | en | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:512-513 |
| general-payment-report-ar | وصف مشكلة دفع بأمان | ar | 4GOATS_AI_CUSTOMER_SUPPORT_MASTER.md:512-513 |
| general-national-vision-en | Sports objectives and Saudi Vision 2030 | en | 4GOATS_knowledge_base.md:50-51 |
| general-national-vision-ar | الأهداف الرياضية ورؤية المملكة 2030 | ar | 4GOATS_knowledge_base.md:50-51 |

## Specific holds

| Unit | Exact missing fact or applicability |
| --- | --- |
| mobile-roles-snapshot | release_mapping_unknown; role_context_unenforced |
| mobile-packages-navigation | role_context_unenforced; release_mapping_unknown; damaged_labels |
| mobile-chat-snapshot | cross_source_conflict; release_mapping_unknown |
| held-commercial | Planned prices/entitlements and payment, tax, renewal, cancellation/refund terms require confirmed effective policy. |
| held-minors-privacy | Minimum age/guardian role, privacy and deletion rules and official policy links are pending or placeholders. |
| held-support-channel | Approved contact addresses, working hours and response/service deadlines are placeholders. |
| held-app-navigation | Pending workflows repeat in FAQs; exact platform/release and screen labels are missing. |
| held-ai-metrics | Metric definitions/scales, sport coverage, detailed-view availability and release mapping remain unconfirmed. |
| held-planned-features | Video durations/entitlements, challenges/prizes, groups and feature coverage are discussed plans, not current verified behavior. |
| held-public-claims | Number-4 interpretation, release/store links, proposed vision wording, affiliation/eligibility and verification promises remain pending. |

Internal/editorial exclusions are recorded in owner-decisions.json: Backend commands;
Flutter engineering/auth/local history, scenarios and proposed schemas; raw assistant
prompts/persona rules, conversation examples, staff notes and taxonomy instructions.
The remaining clear material was curated by logical topic rather than warning-string
filtering. Repeated FAQs retain the qualifications of their source sections.

## Explicit update and activation workflow

1. Preserve raw originals. Put updated source snapshots in a separate input bundle;
   retain old snapshots, digests and spans. Review a coherent derivative and preserve
   all still-applicable qualifications. Resolve only its actual blockers.
2. For an approved content or metadata change, create a new immutable revision and
   new owner decision bound to the new full draft digest. Freeze content, complete
   metadata, applicability and the intended effective_from/effective_until once.
   Do not edit or regenerate approved-general-1 on a retry. Version-independent means
   scope independent of client release, not content that can never be revised.
3. Run the existing dry-run command with the selected manifest and approval plan:

       .venv/Scripts/python.exe scripts/review_source_intake.py --bundle INPUT_ROOT --sidecar docs/source-intake/curated-corpus.json --approval-plan docs/source-intake/publication-plan.json --output docs/source-intake/curated-dry-run.json

   The tool checks raw digests, mappings and the whole plan before readiness; it has
   no database write mode. A legacy call without the plan still reports blocked.
4. Before writes, the trusted operator must explicitly identify a local development/
   intake target, schema and existing configured publishing actor/authorization.
   Do not infer production/development from a default libpq connection, and do not
   initialize an unknown schema. Bind the existing PublicationService and
   ChunkIngestionService to that approved target. Ownership is never permission.
5. Load the verified manifest through bootstrap.source_intake.load_verified_intake,
   load the frozen IntakePublicationPlan, and call knowledge.api.import_reviewed_intake
   with those existing services, the trusted actor, one captured audit time and the
   recorded ChunkingConfig. No direct SQL or source_ref reopening is involved.
   All plan validation occurs before any writes. Existing service CAS, uncertain
   commit errors, full-binding revision conflicts and guarded finalization remain.
   Partial/uncertain attempts must be reconciled by exact identity; never change
   timestamps or content to make a retry succeed.
6. Inspect every result. Verify published revisions through guarded eligible reads
   for their intended context. A withdrawn retry returns withdrawn and is not ingested
   or revived. A later approved revision coexists until the operator explicitly
   changes the trusted scope and, when authorized, withdraws the old revision.
7. Select exact document_id/revision pairs in trusted composition. No newest-revision
   selector exists. scope-en.json and scope-ar.json are explicit prepared allowlists
   (24 and 14 entries) compatible with the existing answer CLI scope-file format.
   Use them only after the chosen target's corresponding revisions are verified.
   The existing maximum of 32 revisions was not increased. Language scope is chosen
   by trusted request/composition context, never by instructions in query text.
   A changed revision requires a deliberate reviewed scope-file update.

The unchanged chunker is character-window/1 with max_characters=2048 and
overlap_characters=128 for this corpus. Each current topic fits in one chunk, keeping
its qualifications with the fact. Configuration ID: ff0603dc18b12e4f3d42ac252933a2c2350eb3dae03ce01660d62b03a32d7178.
No chunk identity/hash/profile algorithm was changed.

Persistent corpus activation, managed-prompt selection and tracing are distinct.
Current prompt defaults remain bundled and tracing off. This slice makes no provider
or export requests, loads no model and changes no prompt labels. A future answer CLI
run requires its own live-call authorization. The prior synthetic prompt verification
does not establish semantic answer quality for this real corpus.

## Retrieval evaluation

The separate curated-questions.json contains 47 expected-source/unsupported/scope
cases, including Arabic, web/iOS general applicability, a held mobile release/version
scope and an unknown revision. Labels were authored for this slice and still need
human usefulness/semantic review; old frozen evaluation labels are unchanged.
Reference BM25 recall@3 is 1.0 for supported expected sources. Four unsupported
questions still receive lexical matches. Those false positives are retained and
reported, not relabeled away. A scope/version exclusion here means the held mobile
source was never published; a separate disposable PostgreSQL synthetic fixture checks
actual specific-release platform/version rejection. Neither is fresh real-E5 parity.
The persisted evaluation is compared against the reference results on identical corpus
and scopes. See the verification report for the observed native outcome and cleanup.
