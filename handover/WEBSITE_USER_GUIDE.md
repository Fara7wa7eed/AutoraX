# AutoraX website user guide

## Choose a workspace

Use the product home at /welcome to enter the operator tools or open private shipment tracking. The operator dashboard starts at /operator. The existing analytics overview remains at /. The customer portal is /track, with tracking-code entry or a private order link.

## Operator Control Tower

1. Unlock Dispatch desk with an authorized operator credential.
2. Select a KPI to filter the order list. Total orders includes all operational rows returned by the dispatch API. Active orders includes any row whose checkpoint is earlier than Delivered or still missing. Overdue commitments uses the original promised date. High predicted risk comes from the model independently of operational urgency. Delivered counts orders whose last checkpoint is Delivered.
3. Select a recorded checkpoint, search for a reference or location, or toggle a priority bar. The priority distribution reflects the currently scoped result set. The checkpoint chart counts current recorded stages in the full dispatch response. Use Refresh to query the backend again.
4. Select an order. Review its immutable original promise, editable ETA, location, operational priority and forecast. Investigate with AI requests a scoped advisory investigation. When the provider is unavailable the UI reports it and you can continue using the recorded evidence.
5. Edit controlled fields and post a customer-visible update. Strategy selection for authorized execution lives in Review decisions. Use Digital Twin to compare scenarios, Incidents for shared disruptions and escalation, and Automation Center to inspect workflows.
6. Customer communications shows recent recorded updates and their email state. Email delivery review exposes notices awaiting provider reconciliation or at the retry limit. Record acceptance with a receipt, confirm the provider did not send, or cancel with evidence. The backend makes the retry decision. An uncertain provider response should remain unresolved while evidence is gathered.

## Customer Portal

- Enter a private code for each order you want to track. Each code is independently authorized, and the view keeps access in browser memory for the current session. Closing the session clears the order list and local read markers. This is a multi-order view using multiple authorized codes. A customer account and cross-device history are separate capabilities.
- The summary counts only orders in the current session. Select an order card to see its last recorded location, delivery commitment and ETA. A promise labeled reconstructed is an inference based on earlier records.
- The timeline and message board come from the selected order. Mark all as read hides the unread indicators for the current session. New updates can appear during the session when the portal refreshes.
- Ask the assistant about the selected order. If the n8n agent is unavailable, the existing read-only local assistant can answer from the order record. Submit a support request from the same shipment and save the receipt number.
- Choose العربية for Arabic and a right-to-left layout. Original source records and customer messages are displayed as recorded.

## دليل سريع بالمصري

- افتح لوحة التشغيل، وسجّل بالكود الخاص بالمشغّل. الأرقام بتتحدّث من السجلات. تقدر تختار طلب متأخر أو تشوف طلبات المخاطر العالية من الموديل. الأولوية التشغيلية بتتحسب من ميعاد الالتزام، والمخاطر المتوقعة ليها مؤشر منفصل.
- استخدم البحث أو اختار مرحلة معينة من مراحل الشحنة. افتح الطلب عشان تراجع آخر مكان متسجل، الميعاد الأصلي، والموعد المتوقع. احفظ التحديث علشان يظهر للعميل.
- افتح شاشة مراجعة القرارات علشان تختار إجراء معتمد. استخدم المحاكاة لمقارنة البدائل، وتابع إيصال التنفيذ من شاشة الطلب. في مراجعة البريد، سجّل حالة الإرسال بس بعد التحقق من مزود البريد.
- في بوابة العملاء، كل طلب محتاج كود تتبع خاص. ممكن تضيف أكتر من طلب وتشوفهم في نفس الجلسة. افتح الطلب عشان تشوف مراحل الشحنة والرسايل. تقدر تسأل المساعد أو تبعت طلب للدعم. زر العربية بيغيّر اللغة واتجاه العرض.

### Recorded delivery metrics

The Dispatch desk shows 14 UTC days of operational intake, pending approvals, recorded on-time and late delivery, and mean delay among late deliveries. Timing uses the first recorded Delivered update and an operator-entered commitment. Inferred dates are counted separately under insufficient evidence. Source location counts use the latest accepted record per order and source.

شاشة التشغيل بتعرض الطلبات اللي اتسجلت آخر ١٤ يوم، والموافقات المعلّقة، والتسليم المسجّل في ميعاده أو بعده. المقارنة بتستخدم ميعاد أصلي سجّله المشغّل. الطلبات اللي ميعادها متقدّر بتظهر ضمن البيانات اللي محتاجة تأكيد.
