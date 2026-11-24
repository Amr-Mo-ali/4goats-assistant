# التحقق — 2026-11-24

**النتيجة:** إعداد الكود وعزل الاعتماديات ناجحان. تحقق HTTP داخل جلسة التنفيذ الحالية محجوب بعائق runtime؛ لا نعد الاختبارات الكاملة ناجحة.

| الفحص | النتيجة الفعلية |
|---|---|
| Python | 3.12.13؛ نسخة كاملة من `E:\super7\.uv-python\cpython-3.12.13-windows-x86_64-none\python.exe` |
| uv | 0.11.2 |
| حل الاعتماديات | نجح `uv lock --offline` باستخدام كاش موجود محليًا |
| التثبيت | نجح `uv sync --locked --dev --offline`، 28 package بما فيها المشروع |
| Ruff lint | ناجح |
| Ruff format check | ناجح |
| mypy strict | ناجح على ملفات src وtest runner؛ أربعة ملفات |
| اختبارات الإعدادات | `6 passed, 2 deselected` عند اختيار `-m 'not http'`؛ هذا ليس نجاحًا للاختبارات الثمانية |
| اختبارات HTTP | اختباران غير متحققين؛ تعلقت محاولة تشغيلهما داخل إنشاء حلقة asyncio |
| فحص HTTP فعلي | لم يصل الخادم إلى liveness خلال مهلة المحاولة، ثم أُوقف |
| توافق الاعتماديات | `uv pip check` ناجح على 28 package |
| Docker | CLI مثبت، لكن محرك Docker Desktop Linux غير متاح أثناء الفحص |

## العائق وأدلته

أظهر `faulthandler` أن thread إنشاء حلقة asyncio عالق في `socket._fallback_socketpair` ثم `accept`، قبل بدء استقبال الطلبات. تجربة مستقلة من التطبيق لـ`socket.socketpair()` مع مهلة ثانيتين انتهت بـ`TimeoutError` على Python 3.12.13 وعلى Python 3.13.13 أيضًا. هذا يدعم أن المشكلة في مسار socket المحلي داخل بيئة التنفيذ الحالية. السبب الدقيق في إعدادات Windows أو قيود الجلسة لم يثبت بعد.

لم نغير event loop الخاص بالتطبيق، ولم نخترع ردود HTTP لتجاوز الفحص. أُضيف test runner بمهلة 45 ثانية؛ عند تجاوزها يرجع exit code 124 ويصرح بأن الاختبارات لم تنجح. `scripts/check.ps1` يفشل عند فشل أي مرحلة، ولا يعتبر deselection نجاحًا للفحص الكامل.

فشل الوصول إلى PyPI بـDNS منع تنزيل حزم جديدة. الإصدارات الموجودة في `uv.lock` اختيرت من الكاش؛ لم نتحقق من كونها الأحدث أو من التثبيت على Linux.

تحذير غير مانع: إصدار Starlette المحلول يحذر من الاعتماد على `httpx` في TestClient ويقترح `httpx2`. لم نخف التحذير. عند تحديث الاعتماديات نراجع هذا الانتقال ونشغل اختبارات HTTP كاملة.

## استكمال التحقق من PowerShell عادي على الجهاز

من مجلد المشروع، افحص أولًا:

```powershell
.\.venv\Scripts\python.exe -c 'import socket; socket.setdefaulttimeout(2); a,b=socket.socketpair(); print("socketpair OK"); a.close(); b.close()'
```

إذا نجح، شغل:

```powershell
.\scripts\check.ps1
uv run --locked --env-file .env fourgoats-assistant
```

وفي نافذة أخرى:

```powershell
Invoke-RestMethod http://127.0.0.1:8010/health/live
```

معيار إغلاق خطوة الإعداد: الفحص الكامل ينجح بثمانية اختبارات، وطلب HTTP يرجع `status: ok`. أوقف الخادم بـ`Ctrl+C` بعد التحقق. إذا فشل socketpair أيضًا في PowerShell العادي، نحقق في runtime والاتصال المحلي قبل مواصلة بناء طبقة البحث.
