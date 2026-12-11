# Native Windows AutoraX operator handover

## Customer accounts

In Administration, unlock with the dispatch credential and open Customer accounts. Create the username and initial password, then use the returned customer ID to assign tracked orders. The portal allows either a named sign-in or a private code. The account path lists only its assigned orders and preserves AI and support authorization. The example account is seeded privately by the local launcher and its password appears only in that terminal.

## Source automation

For WF-28 bind a dedicated Header Auth credential to the upload webhook. POST a raw file to /webhook/autorax-checkpoint-file?format=csv or format=xlsx. The first row must contain source, external_id, event_id, stage, location and occurred_at. An ISO timestamp needs a timezone. Optional inputs are estimated_delivery, inventory_units, capacity_units and incident_reference. Use under 2 MB and at most 500 rows. Save the returned row statuses. Resend only identical source events or corrected rows with a new event identifier.

For WF-29 bind an approved read-only Google Sheets credential. Set AUTORAX_CHECKPOINT_SHEET_ID and AUTORAX_CHECKPOINT_SHEET_TAB for a bounded operational tab using the same headers. Preserve source identifiers and keep timestamps as ISO text. The workflow polls every five minutes when activated. A real Sheets run requires authorized data and credentials.

## Approved knowledge

In n8n, bind WF-30 to Header Auth, an authorized Qdrant credential and an Embeddings OpenAI credential. Use the same embedding model for indexing and querying. Create separate collections autorax_approved_customer and autorax_approved_operator. The customer collection accepts only published, customer-visible policies. Use an administrator-approved indexing process that supplies approval=approved, kind, visibility, source, version and approval_ref. A resolved-case record also needs verification_ref. Never import draft policies, unresolved cases or customer identifiers into the customer collection.

Set N8N_APPROVED_KNOWLEDGE_WEBHOOK_URL to the activated WF-30 production webhook. Match X-AutoraX-Agent to the backend agent credential. Retain the local draft fallback until the approved corpus, native provider calls and citation behavior are verified with real records. Existing RAG exports remain in the release.

## Digital Twin crosswalk

An approved mapping can be supplied privately through TWIN_OPERATIONAL_CROSSWALK. Use a JSON array with source_dataset, source_record_id, checkpoint_source, checkpoint_id, operational_location, observed_product_card_id, simulation_product_id, simulation_facility_id, simulation_route_id, scenario_id and approval_reference. Use a checkpoint already accepted for that order and a reviewed mapping from the operations owner. The backend verifies catalog relationships and returns recorded capacity or inventory as context. The simulator continues to use scenario assumptions. It does not convert estimates into operational outcomes.

## الكلام بالمصري

حساب العميل بيفتح الطلبات اللي الإدارة ربطتها به بس. من شاشة الإدارة، اعمل اسم مستخدم وكلمة سر مبدئية، وبعدها اربط الطلبات المتتبعة بالحساب. كود التتبع الخاص لسه شغال لأي طلب متاح بالكود.

ملفات CSV وExcel بتتبعت لمسار WF-28 بعد ربط بيانات الدخول. كل صف بيطلع له نتيجة واضحة، وتكرار نفس الحدث ما بيعملش تحديث إضافي. WF-29 يقرأ Google Sheets لما حساب القراءة يتفعّل. الاسترجاع من Qdrant محتاج مستندات معتمدة ومراجع واضحة، وشاشة المحاكاة بتوضح إن النتائج تقديرية.

## Latest local evidence

The backend passed 183 tests. WF-28 was exercised over the published native n8n endpoint using both uploads, and it rejected a missing authorization. WF-29 processed fixture rows and replayed them without a second movement. The extracted release passed named-portal browser checks. Actual Qdrant credentials, approved document indexing and production providers are still required.
