# Scheduled sandbox shipment feed

WF-27 demonstrates checkpoint synchronization without a carrier account or a live order. Its independent loopback adapter releases synthetic factory, warehouse, shipping, market, and delivery records over time. The schedule reads the next released record and passes it to the existing source movement API. Each record has a stable external ID and timestamp, and existing order versions, stale scans, and duplicates are handled by that API.

## Local setup

1. From the project directory, run ` .\.venv\Scripts\python.exe deploy/local_preview.py --sandbox-source ` in PowerShell. It creates a fresh local database and an `AX-SBX-4200` order. Copy the printed sandbox event ID for the next step. Keep operator and customer credentials in the terminal.
2. In another PowerShell window, run ` .\.venv\Scripts\python.exe deploy/sandbox_source.py --state tmp/sandbox-feed.json --event-id EVENT_ID --reference AX-SBX-4200 `. Replace `EVENT_ID` with the value printed by the preview. The default port is 8971 and each checkpoint becomes available one minute after the previous one.
3. Configure a local n8n instance with `AUTORAX_API` for that preview URL, `AUTORAX_ADMIN_TOKEN` for its printed administrator token, and `AUTORAX_SANDBOX_FEED_URL=http://127.0.0.1:8971/feed`. Use a local instance that shares the host loopback network. Set `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` only on that isolated instance so the exported expressions can read those values.
4. Import and publish WF-27. Keep the n8n instance running. It polls every minute. The first accepted new movement is Storage in, followed by Storage out, Shipping, Market and Delivered. View the same checkpoint on Dispatch desk and the dedicated private tracking entry. Customer notices are marked for preview by local mode.

The adapter retains the same timestamps and identifiers in its state file across restarts. The workflow stops after Delivered. Use a new state filename for a new preview order. Stop either process with Ctrl+C when finished.

WF-27 refuses non-local AutoraX workspaces and accepts only a loopback feed associated with an exact tracked `AX-SBX-` order. For real partner integrations, use the authenticated WF-26 connector and approved source mappings. No Telegram, Gmail or AI provider credential is needed for WF-27.

## مصري

مسار WF-27 بياخد تحديثات شحنة تجريبية كل دقيقة من مصدر محلي مستقل. الشحنة بتبدأ من المصنع وتمر بالمخزن والشحن والسوق والتسليم. شغّل العرض المحلي باستخدام `--sandbox-source`، وخد رقم الطلب الداخلي اللي بيظهر في التيرمنال، وشغّل مصدر التحديثات على نفس الجهاز. اربط المسار بعنوان العرض ومصدر التحديثات. بعد نشر المسار، تقدر تتابع الحركة من شاشة التشغيل وصفحة العميل الخاصة بنفس الطلب. ملف الحالة بيحفظ أرقام التحديثات ومواعيدها لو حصل إعادة تشغيل. المسار مخصص لطلبات العرض اللي بتبدأ بـ `AX-SBX-`.
