# التحقق — 2026-11-24 — الخطوة 02

**النتيجة:** نجح فحص العقد والأهلية والاختبارات السابقة، بما فيها HTTP. العائق
السابق في asyncio/socketpair لم يظهر في المحاولة الحالية؛ لم نغير event loop
التطبيق. لا تعني هذه النتائج وجود RAG أو جاهزية إنتاجية.

## المستودع والبيئة بعد النقل

- المشروع: `E:\4goats-assistant`؛ العمل على الفرع `main` عند HEAD
  `57f68cb651a67753286c86f2f73292f5411e3428`. كانت شجرة العمل نظيفة قبل التنفيذ.
  لم ننفذ commit أو push أو deploy، ولم نستخدم checkout آخر.
- المفسر: `E:\4goats-assistant\.venv\Scripts\python.exe`، Python `3.12.13`.
  `sys.prefix` يشير إلى `.venv` على E:؛ المفسر الأساسي من
  `E:\super7\.uv-python\cpython-3.12.13-windows-x86_64-none`.
- لا يوجد أمر `python` عام على PATH في هذه الجلسة؛ مفسر المشروع و`uv run` يعملان.
  نجحت استيرادات `typing` و`ssl` و`sqlite3`.
- استيراد الحزمة يحل إلى
  `E:\4goats-assistant\src\fourgoats_assistant\__init__.py`؛ وبيانات التثبيت editable
  تشير إلى `file:///E:/4goats-assistant`.
- uv `0.11.2`؛ Pydantic المثبت `2.14.3`. أضيف Pydantic كاعتماد مباشر، وتغير في
  `uv.lock` ربط اعتماد المشروع فقط؛ بقيت إصدارات الحزم السابقة كما هي.

## إصلاح مشغلات الأدوات

نجحت الاختبارات الثمانية السابقة أولًا عبر المفسر، لكن تشغيل أوامر المشروع كشف
أن مشغل `mypy.exe` يفشل برسالة:

```text
error: uv trampoline failed to canonicalize script path
```

نجح `python -m mypy --version` في نفس البيئة. أُصلح تثبيت الحزم والمشغلات داخل
البيئة الموجودة دون حذف `.venv`، باستخدام الكاش المحلي والإصدارات المقفلة:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.cache\uv'
uv sync --locked --dev --offline --reinstall
```

أعاد الأمر تثبيت 28 حزمة، ثم نجح `uv run --locked --no-sync mypy` المعتاد.
لا نفترض أن نسخ virtual environment يجعل كل مشغلاتها صالحة للنقل.

وجدت المراجعة مسار C: القديم في ملفات تفعيل Bash وCMD وcsh وfish وNu أيضًا.
محاولة تجديد ملفات البيئة عبر `uv venv --allow-existing` مع نفس المفسر توقفت
بـWindows error 32 لأن `Scripts/python.exe` قيد الاستخدام؛ لم نحذف البيئة ولم
نوقف عمليات Python الموجودة. صُحح المسار القديم وحده داخل ملفات التفعيل النصية
الخمسة، مع الحفاظ على باقي بايتاتها. ملف PowerShell يستخدم مسارًا نسبيًا بالفعل.
نجح تفعيل CMD في عملية فرعية، وأكد `sys.executable` و`sys.prefix` المسار الصحيح
على E:. ثم نجحت المزامنة والاستيرادات والاختبارات كاملة مجددًا. لم نختبر تشغيل
كل shell آخر فعليًا، ولم ندّع نجاح إعادة إنشاء بيئة جديدة أثناء استخدام مفسرها.

## نتائج الفحص الفعلية

| الفحص | الأمر / الدليل | النتيجة |
|---|---|---|
| تحديث القفل | `uv lock --offline` بعد تعديل pyproject | ناجح؛ 28 حزمة دون ترقية إصدارات |
| المزامنة | `uv sync --locked --dev --offline` ثم الإصلاح أعلاه | ناجحة |
| اتساق القفل | `uv lock --check --offline` | ناجح |
| Ruff lint | `uv run --locked --no-sync ruff check .` | All checks passed |
| Ruff format | `uv run --locked --no-sync ruff format --check .` | 17 files already formatted |
| mypy strict للمشروع | `uv run --locked --no-sync mypy` | ناجح على 5 ملفات مصدر |
| mypy strict الموسع | `uv run --locked --no-sync mypy src tests scripts/run_tests.py` | ناجح على 10 ملفات |
| مجموعة الاختبارات كاملة | `uv run --locked --no-sync python scripts/run_tests.py` | **106 passed, 1 warning in 0.51s** في آخر تشغيل بعد إصلاح التفعيل؛ لا skip أو deselection |
| تفصيل الاختبارات | 98 حالة جديدة للعقد والأهلية + 8 اختبارات سابقة | ناجحة، بما فيها اختبارا HTTP |
| HTTP فعلي | Uvicorn في عملية مؤقتة، على منفذ محلي متاح مع انتظار محدود | `GET /health/live` أعاد `200` و`{"status":"ok"}`؛ أوقفت العملية بعد الفحص |
| توافق الحزم | `uv pip check` | 28 حزمة متوافقة |

التغطية الجديدة تشمل فساد البيانات، التقريب غير المسموح للمعرفات، النطاقات
المتعارضة والمكررة، تجميد السجل، الأمثلة والقالب، الجمهور والحالة، حدود الزمن،
توقيتات متكافئة بإزاحات مختلفة، السياق الناقص، مطابقة الإصدارات حرفيًا وربطها
بمنصاتها، وثبات القرار بالوقت الصريح.

## القيود المتبقية

تشغيل `scripts/check.ps1` مباشرةً مرفوض بسياسة PowerShell الحالية:
`running scripts is disabled on this system`. لم نغير السياسة؛ نُفذت أوامر الفحص
المكافئة منفردة، مع فحص exit code وإيقاف التسلسل عند أي فشل. هذا قيد في تشغيل
المشغل PowerShell نفسه، وليس فشلًا في الاختبارات.

يبقى تحذير `StarletteDeprecationWarning` السابق: استخدام `httpx` مع TestClient
مهمل ويقترح `httpx2`. لم نخف التحذير ولم نوسع النطاق بتغيير الاعتماديات.

المزامنة والفحص استخدما الكاش المحلي. لم نتحقق من أحدث الإصدارات المنشورة، أو
التثبيت من الصفر عبر الشبكة، أو Linux أو Docker أو أنظمة نشر خارجية. لا يوجد
عائق متبقٍ أمام اختبارات Python أو HTTP المطلوبة لهذه الخطوة في هذه الجلسة.
