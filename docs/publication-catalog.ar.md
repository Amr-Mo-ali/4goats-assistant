# الخطوة 03B: قواعد كتالوج النشر المرجعي

أضفنا خدمة نشر وسحب وقراءة مراجعة محددة، مع كتالوج ذاكرة مرجعي. هذه خطوة
لتثبيت السلوك والعقود، دون قاعدة بيانات أو إدارة HTTP أو استرجاع أو توليد.

## العقود والمسؤوليات

| الجزء | مسؤوليته |
|---|---|
| `DocumentMetadata` و`DocumentArtifact` الموجودان | صحة الوصف وربطه ببايتات المحتوى وبصمتها؛ لم يتغيرا |
| `PublicationAuthorization` | إعداد موثوق بمجموعة publishers ومجموعة withdrawers مستقلتين وغير قابلتين للتعديل |
| `PublicationRecord` | publication_id ثابت وartifact كاملة وفاعل/وقت النشر وحالة النشر وفاعل/وقت السحب عند حدوثه |
| `PublicationService` | التفويض أولًا، شروط القبول، تعارض المراجعات، idempotency والسحب |
| `PublicationCatalog` | واجهة تخزين صغيرة: قراءة مراجعة وتحديث compare/exchange ذري |
| `InMemoryPublicationCatalog` | dict وقفل thread؛ لا قواعد تفويض أو اختيار وثائق داخله |

سجلات النشر ولقطات القراءة مجمدة، والـartifact وmetadata المتداخلتان تحتفظان
بتجميدهما. السحب يستبدل السجل بلقطة جديدة؛ اللقطة القديمة لا تتغير، لكنها لم تعد
دليلًا على الحالة الحالية. `get_revision(document_id, revision)` يعيد `None`
للمجهول، أو سجلًا بحالة `published` أو `withdrawn`. لا توجد عملية latest أو ترتيب
للمراجعات المعتمة. publication_id معرف UUID يُنشأ عند الفوز بأول إدراج ويبقى ثابتًا.

المدخل `actor` **هوية يزودها كود تطبيق موثوق**؛ لا نثبت أن الإنسان صاحب هذه
الهوية. اختيار permitted actors يأتي من تكوين التطبيق، لا من owner أو department.
من يعرف نص معرف actor لا يكتسب صلاحية إرساله عبر واجهة عامة: لم نضف مثل هذه
الواجهة. يجب استخدام الخدمة لعمليات التطبيق؛ عمليتا التخزين منخفضتا المستوى
مخصصتان للخدمة الموثوقة ولا تمثلان حد تفويض مستقلًا.

التفويض منفصل عن التعديل، ويُفحص قبل الوصول للكتالوج حتى في retry/no-op، وقبل
إمكان كشف وجود المراجعة عبر نتائج الأوامر. القراءة هنا فحص حالة فقط وليست واجهة
توزيع محتوى عامة. قبل تعريضها خارجيًا نحتاج تصميم المصادقة وصلاحيات القراءة.

## الاعتماد في metadata ليس نشرًا

`status=approved` تصريح داخل الوثيقة؛ لا ينشئ سجل نشر ولا يمنح الكاتب سلطة نشر.
أول إدراج في هذا الكتالوج يشترط معًا `visibility=public` و`status=approved` وactor
مخولًا بالنشر. internal أو draft أو archived ترفض بـ`ArtifactNotAdmissible`.
الوثيقة ذات effective_from مستقبلي يمكن تسجيلها؛ تاريخ نشرها لا يلغي فترة صلاحية
المحتوى أو قيود المنصة والإصدار.

## ربط المراجعة وعمليات الإعادة

مفتاح الربط هو `(document_id, revision)`؛ ومساواة الربط تعني:

- مساواة **كل قيم الحقول المتحقق منها** باستخدام `metadata.model_dump()`،
  بما فيها owner وsource_ref والانطباق والحالة والجمهور وفترة الصلاحية.
- مساواة بايتات المحتوى نفسها؛ بصمة المحتوى وحدها ليست معيار المساواة.

اختلاف مصدر JSON في إظهار الحقل الاختياري effective_until لا يهم بعد تحققه
كـNone، وإزاحات التوقيت المتكافئة تصبح UTC وفق العقد الموجود. ترتيب tuples
للمنصات والإصدارات يدخل في المساواة هنا؛ إعادة ترتيبها تُعد تغيير metadata حتى
إن تشابه معناها. هذه مساواة قيم صريحة، دون تطبيع جديد أو بصمة metadata ثانية.

| العملية | النتيجة |
|---|---|
| أول نشر مخول لربط مقبول | سجل جديد published |
| نشر مطابق للربط نفسه | السجل الموجود، بهويته وفاعل ووقت نشره الأصليين |
| الربط نفسه مع محتوى أو metadata مختلفة | `RevisionConflict`؛ لا كتابة |
| سحب published بواسطة مخول | نفس الهوية والربط، مع حالة withdrawn وفاعل/وقت السحب |
| تكرار السحب | يحفظ أول فاعل ووقت سحب |
| سحب مجهول | `RevisionNotFound`؛ لا كتابة |
| إعادة طلب نشر مطابق بعد السحب | السجل withdrawn نفسه؛ لا إحياء |

عند وجود ربط، يُفحص التعارض قبل قبول metadata للنشر: تغيير approved إلى draft
لنفس المراجعة هو تعارض أيضًا، وليس وسيلة لتعديل السجل أو محو ربطه. السحب لا يحذف
المراجعة، لأنه لو حذفناها فقد يصل طلب نشر قديم لاحقًا ويعاملها كإدراج جديد.
إعادة نشر مادة مسحوبة تتطلب **مراجعة جديدة صريحة**؛ لا توجد عملية restore ضمنية.

يتشارك نص واحد بين وثيقتين أو مراجعتين دون توحيد هويتيهما. كذلك قد تظل بصمة النص
ثابتة بينما تغيرت المنصة أو صلاحية النشر أو حالة الاعتماد؛ لهذا لا يكفي content_sha256
أو source_ref لحماية الربط. السجل يربط artifact كاملة، لكنه ليس توقيعًا تشفيريًا.

## الأوقات وقصة اصطناعية قابلة للتشغيل

جميع أوقات الأوامر datetime واعية وصريحة من المستدعي، وتحفظ كـUTC. لا نقرأ
ساعة الجهاز. الصفر أو النص أو datetime الساذجة ليست أوقات أوامر صالحة. سحب فعلي
قبل وقت النشر مرفوض؛ السحب في اللحظة نفسها مقبول. يجب توافر فاعل ووقت السحب
معًا في withdrawn، وغيابهما في published.

في retry مطابق لا نكتب وقتًا جديدًا؛ نتحقق من صلاحية نوع الوقت ومنطقته الزمنية
لكن لا نستبدل الوقت الأصلي أو نفرض أن وقت طلب retry يتجاوز وقت السحب. بذلك يمكن
إعادة طلب قديم بتوقيته القديم دون إعادة إحياء المادة.

UTC range correction: an audit time must also normalize to a representable UTC
datetime. Conversion underflow or overflow raises `InvalidPublicationTime` before
catalog mutation. The original conversion exception is not retained as context.

المثال التالي يستخدم fixtures الموجودة فقط. قراءتها هنا خارج الخدمة:

```python
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fourgoats_assistant.document_artifact import build_document_artifact
from fourgoats_assistant.document_metadata import DocumentMetadata
from fourgoats_assistant.publication import (
    PublicationAuthorization,
    PublicationService,
    PublicationState,
    RevisionConflict,
)
from fourgoats_assistant.publication_catalog import InMemoryPublicationCatalog

fixtures = Path("examples/documents")
metadata = DocumentMetadata.model_validate_json((fixtures / "product.metadata.json").read_bytes())
artifact = build_document_artifact(metadata, (fixtures / "product.md").read_bytes())
service = PublicationService(
    InMemoryPublicationCatalog(),
    PublicationAuthorization(frozenset({"fixture-publisher"}), frozenset({"fixture-withdrawer"})),
)
now = datetime(2026, 6, 1, tzinfo=UTC)
first = service.publish(artifact, actor="fixture-publisher", now=now)
assert service.publish(artifact, actor="fixture-publisher", now=now + timedelta(hours=1)) == first
changed = DocumentMetadata.model_validate(metadata.model_dump() | {"title": "SYNTHETIC changed"})
try:
    service.publish(
        build_document_artifact(changed, artifact.content), actor="fixture-publisher", now=now
    )
except RevisionConflict:
    pass
else:
    raise AssertionError("expected revision conflict")
withdrawn = service.withdraw(
    metadata.document_id, metadata.revision, actor="fixture-withdrawer", now=now + timedelta(days=1)
)
assert withdrawn.state is PublicationState.WITHDRAWN
assert service.publish(artifact, actor="fixture-publisher", now=now) == withdrawn
```

## حدود الذرية والتوسع

تُنفذ قراءة اللقطة وcompare/exchange كل منهما تحت Lock خاص **بنسخة الكتالوج**.
الخدمة تفحص الربط ثم تقترح تحديثًا مشروطًا بأن السجل لم يتغير؛ إن سبقها thread
آخر تعيد القراءة وتطبق القواعد على الفائز. لا يوجد فصل غير محمي بين فحص المراجعة
والكتابة يمكنه استبدال الفائز. تنشئ المنشورات المتطابقة المتزامنة ربطًا واحدًا،
والمتعارضة فائزًا واحدًا وباقيها conflicts. السحب لا يعيد published أبدًا.

العمليات خطية لكل مراجعة عبر الخدمات التي تشترك في **نفس نسخة التخزين**؛ نقطة
التأثير هي CAS الناجحة، أو القراءة التي ثبت عندها رفض/عدم تغيير الأمر. إذا تداخل
retry مع سحب فقد يعيد لقطة كانت منشورة عند قراءتها، لكنه لا يكتبها مجددًا؛ قراءة
الحالة الحالية بعد اكتمال السحب تعيد withdrawn. لا توجد معاملة تجمع مراجعات متعددة
أو ضمان عدالة وجدولة أو أداء من اختبارات الصحة.

القفل لا ينسق نسختين من الكتالوج أو عمليتين أو خوادم متعددة. كل البيانات تضيع
عند إعادة تشغيل العملية، ولا توجد مصادقة أو إدارة نشر إنتاجية. على adapter دائم
لاحقًا حفظ الربط كاملًا، وحالات السحب وسجل التدقيق وعمليات المقارنة والتحديث الذرية
بنفس النتائج المرئية؛ unique constraint وحدها لا تكفي لتطبيق كل قواعد الإعادة.

عند إضافة retrieval يجب التحقق من **حالة النشر الحالية AND سياسة الأهلية الحالية**
بالسياق والوقت، قبل استعمال المحتوى أو الاستشهاد به. إصابة vector search أو لقطة
قديمة ليست إذنًا. إصدارات التطبيق القديمة قد تحتاج مراجعات مختلفة ما زالت منشورة،
لذلك لا نستبدل الجميع بمراجعة «أحدث» عامة. معالجة السباق بين فحص الحالة وتسليم
الإجابة عبر مخزن موزع أو cache جزء من تصميم الاسترجاع اللاحق.
