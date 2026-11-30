# 4goats documentation assistant — Step 06: grounded answers

هدف المشروع: مساعد داخل التطبيق والموقع يشرح الاستخدام والتعريف بالمنصة وحلول المشكلات المعتمدة من وثائق الأقسام. نبدأ بخدمة Python صغيرة ثم نضيف قدرات البحث والإجابة تدريجيًا مع عقود واختبارات لكل سلوك مهم.

**الحالة الوظيفية:** خدمة liveness مع عقد metadata بإصدار صريح وسياسة أهلية نقية للمساعد العام، وأمثلة اصطناعية واختبارات. لا توجد نقطة HTTP للوثائق بعد. لم ننفذ RAG أو chatbot، ولا توجد مفاتيح API مطلوبة. هذه ليست نسخة جاهزة للنشر العام. أُعيد فحص البيئة بعد النقل إلى `E:` ونجح اختبارا HTTP السابقان؛ راجع [نتائج التحقق](docs/verification.md).

ابدأ بـ[شرح الخطوة الثانية بالعربية](docs/document-contract.ar.md)، ثم [الأمثلة وقالب التأليف](examples/documents/README.md). يفصل العقد بين schema version ومراجعة الوثيقة وإصدار التطبيق، وترفض السياسة الوثائق الداخلية أو غير المعتمدة أو غير السارية أو غير المطابقة للسياق.

أضافت الخطوة 03A `DocumentArtifact` غير قابل للتعديل يربط metadata المتحقق منها
ببايتات UTF-8 الأصلية وبصمة SHA-256 محسوبة، مع حد حجم قابل للضبط وفحص بصمة
متوقعة اختياري. البناء لا يثبت أصالة المصدر أو اعتماد النشر ولا يمنح أهلية الاستخدام.
راجع [الشرح والمثال بالعربية](docs/document-artifact.ar.md) و[تحقق الخطوة 03A](docs/verification-step03a.md).

أضافت الخطوة 03B خدمة نشر وسحب مع كتالوج ذاكرة مرجعي: تفويض من تكوين موثوق،
وربط ثابت لكل `(document_id, revision)`، وإعادات آمنة دون overwrite أو إحياء بعد
السحب. هذا ليس تخزينًا دائمًا أو مصادقة أو مسار نشر إنتاجيًا، ولم نضف HTTP للوثائق.
راجع [شرح كتالوج النشر](docs/publication-catalog.ar.md) و[نتائج التحقق للخطوة 03B](docs/verification-step03b.md).

## Current milestone: Step 06

`GroundedAnswerService` composes explicit retrieval, bounded original evidence,
one strict structured Groq generation call, quote/source validation, and complete
source checks before sending and before delivery. The synchronous `fourgoats-answer`
CLI requires a retrieval backend (`bm25` or `e5`) and explicit live opt-in. Groq
dependencies require the optional `generation` group. Clients and credentials are
not loaded on import; the existing liveness HTTP contract is unchanged.

See the [grounded-answer contracts, CLI and limits](docs/grounded-answers.md),
[live evaluation status](docs/answer-evaluation-step06.md), and
[Step 06 verification](docs/verification-step06.md). Live Groq grounding is blocked
until a project credential is configured. Deterministic doubles and mock transport
checks establish software behavior, not live semantic support or production quality.

## Architecture checkpoint: modular monolith

The implementation now has explicit knowledge, retrieval and answering business
modules. Each owns its public contracts/ports and private domain, application and
adapter code. Knowledge retains publication and authoritative chunk storage in one
transactional owner; retrieval and answering use its public guarded-read interface.
Legacy imports remain same-object compatibility exports. Bootstrap owns dependency
construction and HTTP/CLI entry points retain their existing commands and behavior.
See the [ownership, migration and verification report](docs/architecture-refactor.md).
Architecture import and cycle rules run in the normal pure suite and through
`python scripts/check_architecture.py`.

## Optional Langfuse observability

The existing answer CLI and evaluation pipeline support opt-in Langfuse 5.2.0
tracing through an injected boundary. Tracing is disabled by default and requires
the optional `observability` dependency group. Enabled tracing records metadata
only unless sanitized query/final-answer capture is explicitly selected. No source
bodies, vectors, rejected drafts or model reasoning are recorded.

See [configuration, trace hierarchy and lifecycle limits](docs/observability.md),
[fresh verification results](docs/verification-observability.md), and the
[live audit status](docs/langfuse-live-audit.md). Live delivery remains blocked by
missing project configuration; in-memory SDK tests do not establish live delivery.

## Semantic checkpoint: Step 05B

`DenseRetrieval` reuses the bounded publication/eligibility/recheck path with an
explicitly loaded, revision-pinned `intfloat/multilingual-e5-small` CPU adapter.
Original passages receive E5 role prefixes, actual tokenizer preflight, validated
384-dimensional unit vectors, and exact cosine ranking. ML dependencies require
the optional `semantic` group; ordinary application imports load no model.

See the [semantic contract and commands](docs/semantic-retrieval.md),
[real-model frozen comparison](docs/semantic-comparison-step05b.md), and
[Step 05B verification](docs/verification-step05b.md). Both existing paraphrases
improved, but direct/ambiguous cases regressed and unsupported hits increased.
This synthetic experiment establishes no production quality or abstention rule.

## Lexical checkpoint: Step 05A

`LexicalRetrieval` scans an explicit trusted revision scope through guarded,
budgeted chunk reads. A versioned Arabic/English analyzer and BM25 rank only
eligible persisted passages, and selected source bindings are rechecked before
return. Scores are lexical ranking weights, not answer confidence.

See the [retrieval contract and limits](docs/lexical-retrieval.md),
[synthetic evaluation results](docs/retrieval-evaluation-step05a.md), and
[Step 05A verification](docs/verification-step05a.md). This is a controlled-corpus
reference baseline with no LLM, embeddings, HTTP endpoint, or deployment.

## Ingestion checkpoint: Step 04B

`ChunkIngestionService` reads authoritative publications, computes deterministic
chunks outside the final transaction, and persists complete chunk sets under the
publication row lock. Exact retries preserve original ingestion times. Guarded
reads require current published state and request eligibility; retained withdrawn
chunks remain unavailable. Configuration selection is explicit.

Schema v2 adds chunk storage. Fresh initialization and the explicit v1 upgrade are
administrative operations; application reads never migrate. See the
[ingestion contract and walkthrough](docs/chunk-ingestion.md) and
[Step 04B verification](docs/verification-step04b.md). No embeddings, generation,
workers, authentication, or new HTTP endpoints are included.

## Chunking checkpoint: Step 04A

`chunk_document` transforms a validated artifact into immutable character-window
chunks with exact source-byte offsets and deterministic identities. The baseline
uses Unicode code points, treats Markdown as source text, and carries no publication
authority. It adds no ingestion, embeddings, retrieval, or HTTP operations.

See the [chunking contract and synthetic walkthrough](docs/document-chunking.md)
and [Step 04A verification](docs/verification-step04a.md). Run the example with
`uv run --locked --no-sync python examples/chunk_document.py`.

## Storage checkpoint: Step 03C

`PostgresPublicationCatalog` now implements the existing publication storage
contract using Psycopg 3 and explicit PostgreSQL transactions. The publication
service and document contracts remain unchanged. Schema initialization is explicit;
no database connection occurs on import, and no publishing HTTP endpoint was added.

See the [PostgreSQL adapter guide](docs/postgres-publication-catalog.md) for mapping,
commit/rollback behavior, schema initialization, and the isolated verification
harness. See [Step 03C verification](docs/verification-step03c.md) for actual results
and the Docker-runtime limitation. Existing Arabic content below is preserved.

## قرارات هذه الخطوة

| الجزء | الاختيار | السبب وحدود الاختيار |
|---|---|---|
| Python | 3.12.13 | موجود محليًا ومتوافق مع أدوات الفحص المتاحة. يحدد `.python-version` النسخة؛ نطاق المشروع 3.12 فقط |
| إدارة الاعتماديات | uv 0.11.2، وملف `uv.lock` | عزل المشروع وتسجيل الإصدارات الدقيقة. التحديث قرار منفصل تُراجع معه نتائج الفحص |
| HTTP | FastAPI وUvicorn | نقطة دخول مناسبة للتكامل مع التطبيق. الخدمة محلية على `127.0.0.1:8010` |
| الفحص | Ruff، mypy strict، pytest، uv pip check | تنسيق، lint، types، وسلوك التشغيل وتوافق الاعتماديات |
| الإعدادات | dataclass مجمدة مع environment enum | إعداد واحد لا يحتاج مكتبة إضافية. المتغير غير الصحيح يوقف بدء الخدمة |
| عقد الوثيقة | Pydantic 2 كاعتماد مباشر | تحقق بنيوي صارم للمعرفات، نطاق إصدار صريح وتوقيتات واعية؛ لا يثبت صلاحية الناشر |
| أهلية الوثيقة | دالة نقية وقرار بسبب ثابت | تستقبل السياق والوقت؛ مستقلة عن HTTP وLLM والتخزين |
| ربط المحتوى | artifact مجمد وSHA-256 للبايتات الأصلية | لا تطبيع للمحتوى؛ رفض BOM في البداية؛ 1 MiB حد تطوير قابل للتغيير |
| قواعد النشر | خدمة مستقلة وتكوين فاعلين/أفعال صريح | الربط يشمل metadata كاملة والمحتوى؛ حالة النشر مستقلة عن approved |
| كتالوج مرجعي | ذاكرة وLock مع compare/exchange | تزامن threads لنفس النسخة؛ لا تنسيق بين عمليات أو بقاء بعد restart |
| البيانات والنموذج | مؤجلان | نحدد عقد الوثائق والصلاحيات قبل اختيار التخزين والمزوّد |

استُخدمت الحزم الموجودة في الكاش المحلي أثناء الإعداد، وحافظت الخطوة الثانية على إصداراتها. الإصدارات المختارة ليست ادعاءً بأنها أحدث إصدارات منشورة. راجع `docs/verification.md` لنتيجة التنفيذ الفعلية.

## التشغيل على Windows / PowerShell

من مجلد المشروع:

```powershell
uv --version
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.cache\uv'
uv sync --locked --dev
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
uv run --locked --env-file .env fourgoats-assistant
```

افتح [liveness](http://127.0.0.1:8010/health/live) أو [API docs](http://127.0.0.1:8010/docs). أوقف الخدمة بـ`Ctrl+C`.

للتطوير مع إعادة التحميل:

```powershell
uv run --locked --env-file .env uvicorn fourgoats_assistant.api:create_app --factory --host 127.0.0.1 --port 8010 --reload
```

عند عدم تثبيت Python المحدد، قد يحتاج `uv sync` تنزيله. لا يُشحن مجلد `.venv` مع الكود. إذا كانت الحزم متاحة محليًا والشبكة غير متاحة، أضف `--offline` إلى أمر sync. فشل DNS أثناء تنزيل الحزم مشكلة وصول إلى سجل الحزم، وليس دليلًا على تعارض الإصدارات.

**ملاحظة تخص جهاز الإعداد:** إحدى نسخ Python 3.12.13 المسجلة لدى uv كانت ناقصة المكتبة القياسية (`import typing` يفشل). أُنشئت `.venv` باستخدام النسخة الكاملة التالية. عند إنشاء البيئة من جديد على نفس الجهاز استخدم:

```powershell
uv sync --locked --dev --python 'E:\super7\.uv-python\cpython-3.12.13-windows-x86_64-none\python.exe'
```

على جهاز آخر استخدم نسخة Python كاملة مثبتة عندك؛ هذا المسار ليس متطلبًا للمشروع. يمكن التحقق من المفسر المستخدم داخل البيئة بـ:

```powershell
uv run --locked --no-sync python -c 'import sys,typing,ssl,sqlite3; print(sys.version); print(sys.base_prefix)'
```

الفحص الكامل:

```powershell
.\scripts\check.ps1
```

الأوامر منفردة، بعد sync ناجح:

إذا منعت سياسة PowerShell تشغيل ملف `.ps1` مباشرةً، استخدم الأوامر التالية؛ لا
تحتاج لتغيير سياسة الجهاز من أجل الفحص.

```powershell
uv run --locked --no-sync ruff check .
uv run --locked --no-sync ruff format --check .
uv run --locked --no-sync mypy
uv run --locked --no-sync python scripts/run_tests.py
uv pip check
```

`--locked` يرفض تغيير ملف القفل تلقائيًا. `--no-sync` في أوامر الفحص يستخدم البيئة التي تمت مزامنتها بالفعل. لا تحتاج لتفعيل `.venv` يدويًا عند استخدام `uv run`.

## توزيع المسؤوليات والعقود الحالية

| الملف | مسؤوليته | ما يعتمد عليه |
|---|---|---|
| `src/fourgoats_assistant/settings.py` | قراءة الإعدادات والتحقق منها | Python standard library |
| `src/fourgoats_assistant/api.py` | تجميع تطبيق HTTP وتعريف عقد liveness | Settings وFastAPI |
| `src/fourgoats_assistant/__init__.py` | أمر تشغيل محلي | Uvicorn، عند استدعاء الأمر فقط |
| `src/fourgoats_assistant/document_metadata.py` | العقد والتحقق البنيوي فقط | Pydantic وPython |
| `src/fourgoats_assistant/document_eligibility.py` | قرار الأهلية للسياق والوقت المعطيين | عقد metadata وPydantic وPython |
| `src/fourgoats_assistant/document_artifact.py` | تحقق UTF-8 والحجم وربط المحتوى ببصمته | عقد metadata وPython؛ لا I/O أو قرار أهلية |
| `src/fourgoats_assistant/publication.py` | عقود النشر والتفويض وقواعد الخدمة وواجهة التخزين الذري | artifact وPython |
| `src/fourgoats_assistant/publication_catalog.py` | تخزين مرجعي متزامن في ذاكرة العملية | عقود النشر وPython |
| `tests/test_startup.py` | التحقق من حدود التشغيل العامة | التطبيق وإعدادات مستقلة لكل اختبار |
| `tests/test_document_*.py` | حدود العقد والأهلية والأمثلة الاصطناعية | metadata والسياسة فقط؛ دون HTTP |

**عقد الإعدادات:** `FOURGOATS_ENVIRONMENT` يقبل `local` أو `test` أو `production`. عدم ضبطه يعني `local`، أما القيمة الفارغة أو غير الصحيحة فتفشل. تمرير mapping فارغ إلى `from_env({})` يعزله تمامًا عن متغيرات الجهاز. قراءة `.env` مسؤولية أمر التشغيل عبر `--env-file`؛ لا نقرأ ملفًا ضمنيًا عند import.

**عقد HTTP:** `GET /health/live` يرجع `200` و`{"status":"ok"}`. يدل على استجابة العملية فقط، ولا يضمن توفر الوثائق أو البحث أو النموذج. لا نعيد إعدادات الجهاز في هذا الرد. Swagger وOpenAPI متاحان في `local` فقط؛ تعطيلهما في production لا يغني عن المصادقة.

## ما نتعلمه من هذه البداية

- `pyproject.toml` يصف الاعتماديات ونطاقاتها؛ `uv.lock` يسجل ما تم حله بدقة؛ `.venv` هي النسخة المثبتة على جهاز معين. نراجع ملف القفل مع الكود ونستبعد البيئة من Git.
- `src` يجعلنا نتعامل مع package مثبتة بالفعل؛ نجاح import بسبب الوقوف في مجلد المصدر وحده قد يخفي أخطاء التغليف.
- app factory تقرأ الإعدادات عند تجميع التطبيق وتتيح حقن Settings في الاختبار؛ استيراد package لا ينشئ عملاء شبكة أو اتصال قاعدة بيانات.
- نفصل مسؤولية الإعدادات عن HTTP من البداية. عندما توجد use cases فعلية سنصمم interfaces صغيرة للاسترجاع والتوليد، ونختبر التزام البدائل بعقودها. لا نضيف interfaces فارغة لمجرد زيادة عدد الطبقات.
- التوسع يحتاج قرارات قابلة للقياس: حدود الاستخدام، زمن الاستجابة، التزامن، تخزين الحالة خارج العمليات، وفصل ingestion عن طلب الإجابة. هذه القرارات لم تُنفذ بعد.

## حدود الوثائق قبل إدخالها

| القسم | ما قد نستخدمه | سؤال إنتاجي نحتاج حسمه |
|---|---|---|
| Mobile / Website | خطوات الاستخدام والتنقل | هل الخطوة تخص Android أم iOS أم الموقع؟ وأي إصدار؟ |
| CEO / Product | التعريف والرؤية والخدمات المعلنة | ما المتاح الآن وما زال خطة مستقبلية؟ ومن يعتمد النص؟ |
| Backend / Support | تفسير الأخطاء وخطوات الحل المسموح بها | هل المعلومة للمستخدم أم داخلية؟ وهل نحتاج حالة حسابه الحقيقية؟ |

RAG من الوثائق يشرح معنى الخطأ والحلول الموثقة. معرفة حالة رفع فيديو أو حساب بعينه ستحتاج API مصرحًا به وهوية مستخدم؛ الوثائق وحدها لا تثبت الحالة. لن نستنتج بيانات شخصية أو حالة تشغيلية من نص عام.

## التدرج القادم

1. **منفذ:** بيئة قابلة للتكرار وفحص تشغيل واضح.
2. **منفذ:** عقد الوثيقة وسياسة أهلية مستقلة وأمثلة اصطناعية؛ اعتماد النشر الموثوق لم يُنفذ بعد.
3. **منفذ 03A:** ربط metadata ببايتات المحتوى وبصمة SHA-256. **الحالي 03B:** قواعد النشر والسحب والتعارض والإعادة مع تخزين ذاكرة مرجعي. **لاحقًا:** مصادقة إدارية ومصدر نشر موثوق وتخزين دائم يحافظ على العقود، ثم مسار ingestion.
4. retrieval baseline ومجموعة أسئلة تقييم عربية: الغموض، التعارض، عدم وجود إجابة، ومحاولات التعليمات الخبيثة داخل الوثائق.
5. إجابة بمصادر ورفض أو تصعيد واضح عندما لا تكفي الأدلة.
6. تكامل التطبيق: هوية وصلاحيات وسجل محادثة وحصص استخدام وأدوات دعم مصرح بها عند الحاجة.
7. اختبارات حمل وفشل، timeouts، observability، ونشر قابل للمراقبة والتراجع.

## مراجع

- [uv: project workflow and lockfile](https://docs.astral.sh/uv/guides/projects/)
- [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/)
- [Python dataclasses](https://docs.python.org/3.12/library/dataclasses.html)


## Optional managed prompts and reviewed source drafts

The answer CLI can resolve an explicit Langfuse chat label or numeric version while
tracing remains independently disabled. The default stays the exact bundled baseline.
See [configuration, fallback, lifecycle and source approval rules](docs/managed-prompts-and-intake.md).
The 38 owner-approved general documents have frozen content/metadata and are now
persisted in a task-owned local Docker development database. Specific factual and
release claims remain held. This does not activate a customer answering service.
See [current corpus and update workflow](docs/source-intake/curation-and-publication.md).

See [local container operations](docs/container-development.md) and
[fresh container verification](docs/container-verification.md) for the database-only
default, explicit administration, persistence and cleanup boundaries.
