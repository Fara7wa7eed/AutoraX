# AutoraX operational recovery | متابعة تشغيل الطلبات

## English

The Dispatch desk lists each order's operational priority separately from its model score. Filter by overdue status to inspect missed commitments. The original committed date remains fixed when the operator changes the estimated delivery date. Historical commitments are inferred from available notices or the previously stored estimate. Operator-entered dates are recorded entries without independent source verification.

WF-18 triggers the operational sweep and sends individual notifications for eligible HIGH orders. It also retains the predicted-risk alert path. The sweep generates a pending recovery recommendation and uses the existing reviewer assignment and approval steps. For a tracked shipment, the recommendation includes the last recorded facility and a suggested next check. The facility is evidence of where to investigate. It does not establish why the shipment is late.

An eligible reviewer approves or rejects the recommendation. WF-21 processes an approved sandbox handoff and records its receipt. A sandbox outcome adds a customer-visible notice and can queue an email for WF-23. The actual checkpoint remains the last recorded movement. The customer opens the private tracking code to see the notice and ask for the recorded status.

In a fresh local preview, customer email is simulated. Use the credentials printed by deploy/local_preview.py. Use authorized recipients for any provider test. The legacy local assistant still answers from order records. n8n AI agents and live factory, warehouse and carrier feeds are open integration tasks.

## بالمصري

في شاشة متابعة الشحنات، الأولوية التشغيلية بتظهر جنب درجة المخاطر من الموديل. استخدم فلتر الطلبات المتأخرة علشان تشوف الطلبات اللي عدّت ميعادها. تغيير موعد الوصول المتوقع ما بيغيّرش ميعاد التسليم الأصلي. المواعيد القديمة ممكن تكون متقدّرة من أول إشعار أو من الموعد اللي كان متسجل قبل التحديث، والشاشة بتوضح ده.

مسار WF-18 في n8n بيراجع المواعيد، وبيفتح حالة للطلب اللي أولويته عالية، وبيجهّز تنبيه للفريق على تيليجرام. الحالة بتوضح آخر مكان متسجل وتقترح الخطوة اللي الفريق يراجعها. آخر مكان ظاهر بيساعد الفريق يحدد نقطة البداية للتحقيق.

المراجع المعتمد يوافق على الاقتراح أو يرفضه. WF-21 بيتابع التنفيذ التجريبي وبيسجّل إيصال التنفيذ. بعد تسجيل نتيجة التجربة، العميل بيشوف رسالة جديدة على لوحة الطلب. مسار WF-23 مسؤول عن إرسال البريد عند تفعيل الإرسال. مكان الشحنة في صفحة التتبع بيعتمد على آخر حركة متسجلة.

في النسخة المحلية الرسائل تجريبية. العميل يفتح صفحة التتبع بالكود الخاص بالطلب. المساعد الحالي بيجاوب من سجلات الطلب، وربط مساعد n8n الذكي ومصادر الشحن الفعلية لسه ضمن الشغل المتبقي.

## Source checkpoint workflow

WF-26 receives a checkpoint from an authenticated adapter and writes it to AutoraX through the service API. Factory records can set Factory. Warehouse records can set Storage in or Storage out. Carrier records can set Shipping or Delivered. Market records can set Market. The adapter identifies an existing operational order. Duplicate submissions return the original tracking version. Conflicting or stale submissions require source reconciliation. Accepted records appear in tracking and operator agent evidence, and use the customer mail outbox. CSV, Excel and Sheets can submit to this workflow through adapter mappings. Those mappings and production provider connections are pending.

### مزامنة مراحل الشحنة

مسار WF-26 بيستقبل تحديث من مصدر معتمد، زي المصنع أو المخزن أو شركة الشحن أو السوق. لازم التحديث يكون مرتبط بطلب موجود وله رقم سجل من المصدر ووقت واضح. لو نفس السجل اتبعت تاني، النظام بيرجع نفس النسخة من غير ما يكرر الرسالة. لما التحديث يتقبل، صفحة التتبع بتتحدّث والعميل بيشوف رسالة جديدة. لو المصدر عدّل الموعد المتوقع، ميعاد التسليم الأصلي بيفضل محفوظ.
