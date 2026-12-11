# AutoraX 2.0 implementation checklist

| Requirement | Status | Evidence or remaining dependency |
|---|---|---|
| Original commitment and provenance | Implemented, locally tested, previously deployed | Migrations 019–020 and tracking regressions. |
| Operational tiers and overdue recovery | Implemented, sandbox verified | WF-18 and the existing recovery case path. |
| Native customer AI Agent | Implemented, import verified | WF-24. Backend tests verify scoped tool access and revocation. Model credential and activated authenticated webhook required for a provider-backed run. |
| Native operator AI Agent | Implemented, import verified | WF-25. Operator can request an advisory investigation from Dispatch desk. Tool retrieves the recorded checkpoint history for one authorized order. |
| Supply chain evidence | Partial | Local movement records are available. Independent factory, stock, carrier and market feeds need adapters and verified mappings. |
| Recovery options and selection | Implemented | Recommendation review selects a stored action and queues it in the sandbox handoff. Scope and required reviewer role are checked before approval. |
| AI Digital Twin and policy tool orchestration | Pending | The existing twin and RAG remain available. WF-25 uses recorded checkpoints today. It requires dedicated tools for policy, resolved cases and scenario evaluation. |
| Receipt and customer timeline | Implemented, sandbox verified in earlier rehearsal | WF-21 records a sandbox receipt and the outcome API posts a notice linked to the same order. |
| Risk alerts, Gmail and the 08:00 Cairo digest | Sandbox verified in earlier rehearsal | Production provider credentials, approved test destinations and scheduled execution still require verification. |
| Comprehensive notification recovery and external execution | Partial | Existing retry and claim logic remains. Ambiguous provider states and integration-driven outcomes require further evidence. |
| Dashboard redesign and automation metrics | Partial | Existing graphs, filters, workflow inventory, operator investigation and strategy selector are in place. Additional real metrics and integration history are pending. |
| Cleanup and final bilingual delivery | Partial | Earlier quarantine and file audit are preserved. Final archival package and full bilingual handover remain pending. |

## Configure the agents

Import WF-24 and WF-25. Bind a Header Auth credential named by the operator to both Webhook nodes, with header X-AutoraX-Agent and the same high-entropy value as N8N_AGENT_SECRET on AutoraX. Bind an authorized OpenAI credential to both chat-model nodes. Set the API address reachable from n8n in AUTORAX_API. Activate the workflows and set N8N_CUSTOMER_AGENT_WEBHOOK_URL and N8N_OPERATOR_AGENT_WEBHOOK_URL to the corresponding production webhook URLs. Standard mode enables agent calls. Local preview uses stored records and the deterministic customer fallback. Workflow execution payload storage is disabled for the agent exports.

The tools accept a short-lived signed scope bound to an order and purpose. The model cannot choose an order ID. Customer access is revoked when the private tracking code is replaced. The agents have no write tools.

## شرح الإعداد بالمصري

مسار WF-24 خاص بالعميل، ومسار WF-25 خاص بفريق التشغيل. الاتنين بيستخدموا وكيل n8n وأداة قراءة متقيّدة بطلب واحد. افتح إعدادات الـWebhook في n8n واربط حساب Header Auth. اسم الهيدر هو X-AutoraX-Agent، وقيمته نفس السر المعرّف في N8N_AGENT_SECRET على السيرفر. اربط حساب OpenAI معتمد، فعّل المسارين، واستخدم روابط الـWebhook الفعلية في إعدادات AutoraX. النسخة المحلية بتعرض حالة عدم توفر الوكيل وبتخلي العميل يقدر يرجع للمساعد المحلي.

قبل الموافقة، المراجع يختار الإجراء المطلوب من صفحة التوصيات. السيرفر بيراجع صلاحية الشخص على الإجراء المختار. الإجراء بيتسجل في طلب التنفيذ التجريبي، وإيصال التنفيذ بيعرض الإجراء اللي اتوافق عليه.

## Source feeds and revised dashboard

| Requirement | Status | Evidence or boundary |
|---|---|---|
| Operational source records | Implemented and locally tested | Migration 021 stores accepted factory, warehouse, carrier and market checkpoints with immutable source ID, event time and payload. Inventory and capacity are optional observations. |
| Workflow ID | Implemented | WF-26 Source checkpoint synchronization. WF-24 and WF-25 retain their IDs. |
| Source association | Implemented and locally tested | Adapter must provide a known tracked operational event ID. Source must match the checkpoint. External IDs are deduplicated and stale scans rejected. |
| Customer update | Implemented and locally tested | Accepted scans write a single timeline message and use the existing mail outbox. The original promise survives a revised ETA. |
| Agent evidence | Scoped tool locally tested | WF-25 reads source payloads for the authorized order. Provider model invocation remains pending. |
| Operator dashboard | Partial and deployed locally | Search by reference, location and checkpoint, with live counts and existing priority filters. |
| Customer dashboard | Partial and deployed locally | Light mobile view and existing private order journey. Multi-order accounts, unread state and RTL remain pending. |
| Source adapters | Partial | One JSON webhook covers all sources. CSV, Excel, Sheets and real carrier/facility adapters need mappings and authorized endpoints. |

To integrate a source, bind a dedicated Header Auth credential on WF-26, configure AUTORAX_API and the existing service token, and post one checkpoint per request. Fields include source, external_id, event_id, occurred_at, stage, location and optional estimated_delivery, inventory_units, capacity_units and incident_reference. Send ISO 8601 timestamps with timezone offsets. Source identity is the registered upstream sender at the authenticated workflow boundary. The adapter response distinguishes accepted and duplicate records. HTTP 409 means an external ID conflict, stale checkpoint or concurrent version change. Investigate the source record before attempting another mutation.

The WF-26 duplicate replay and subsequent order recovery rehearsal passed in isolated n8n. Both provider nodes used test responses. The authenticated webhook trigger and actual facility integrations remain unverified.

## Release status

| Requirement | Status | Verification |
|---|---|---|
| Landing, operator and customer redesign | Deployed locally | Browser checks passed at desktop and 390px. Customer Arabic RTL, KPI filters, order search and support request succeeded. |
| Customer multi-order access | Implemented and browser tested | Each order requires its own private code. Read state lasts for the browser session. Named customer accounts and cross-device sync remain open. |
| Draft reference policy and Digital Twin tools | Implemented and locally tested | Scoped WF-25 tools, bounded comparisons, and interactive Recommendations panel. Qdrant-primary orchestration and verified real-world mapping remain open. |
| Source authentication | Tested on published local n8n | WF-26 exercised incorrect credential, valid update, duplicate and the resulting timeline. |
| Independent source and scheduler | Sandbox verified on real n8n schedule | WF-27 processed a release from a persistent loopback source. |
| Provider ambiguity and retry | Implemented and sandbox verified | WF-23 isolates unknown results for reconciliation. Confirmed-unsent retries have a cap and backoff. |
| Operational completion | Partial | Closed-loop manual rehearsal passed with providers simulated. Actual 08:00 hosted delivery, live credentials and external source providers remain unverified. |
| Clean release and handover | Packaged and smoke tested | Source ZIP includes a built UI, synthetic fixtures, guides, screenshots and workflow exports. Full per-file business audit and verified live integrations remain open. |

## Master brief reconciliation

| Phase | Release coverage |
|---|---|
| 0 and 0.1 | Recursive inventory and recoverable baseline exist. File-by-file contextual review and some archival classifications are incomplete. |
| 1–3 | Existing architecture preserved. n8n orchestrates source, notifications, agents and fulfillment. FastAPI owns authenticated writes and computation. |
| 4–6 | Operational JSON intake, scheduled sandbox and authenticated checkpoints work. Bulk CSV/Excel/Sheets operational mappings, carrier corrections and partial shipments remain open. |
| 7–9 | Core operator and customer views, KPI filters and multiple order codes tested. Full source drill-downs, named accounts and cross-device read state remain open. |
| 10–11 | Native agent workflows and scoped tools are in place. Approved providers and broadly authorized knowledge feeds remain outstanding. |
| 12–13 | Selected operational strategy and receipt are verified. Simulation comparison exists without a verified operational-order matching rule. Group strategy execution remains open. |
| 14–18 | Alerts, outbox, digest, webhook and schedule exercised locally. Delivery providers were simulated and the hosted 08:00 schedule remains unverified. |
| 19–20 | Local draft retrieval, existing RAG export and original model provenance are preserved. Approved Qdrant ingestion, verified case learning and new outcome validation remain open. |
| 21–22 | Private per-order access, time-bound agent scope and operator credentials work. Complete individual RBAC and broader RTL remain open. |
| 23–26 | Sandbox recovery lifecycle, local automation tests, Compose template and walkthrough are packaged. Full production execution remains open. |
| 27–28 | Editable bilingual guides, printable handover, screenshots, workflow and API inventories, tests and clean local archive are delivered. Full individual-node bilingual narrative and production sign-off remain open. |

### Native agent verification and CSV intake

WF-24 and WF-25 are sandbox verified using the actual native n8n agents, a local synthetic chat server and successful order-scoped HTTP tool calls. Actual provider-backed model output and n8n calls to the policy and comparison tools remain unverified. The operator comparison and performance charts passed browser checks. The final backend run passed 180 tests.

Use deploy/upload_checkpoints.py Checkpoint-example.csv to validate a CSV before any submission. Configure AUTORAX_SOURCE_WEBHOOK, AUTORAX_SOURCE_HEADER and AUTORAX_SOURCE_SECRET, then use --send to post accepted rows to WF-26. This adapter reports the outcome by source line. Direct Excel and Google Sheets import remain pending.

## Native integration candidate

| Requirement | Status | Verification or boundary |
|---|---|---|
| Named customer accounts | Implemented, browser tested | Migration 024, Administration and customer portal. Exclusive ownership, cross-customer denial and sign-out tested. |
| CSV and Excel | Native n8n verified | WF-28 authenticated webhooks, static native parsers, per-row result and duplicate protection. |
| Google Sheets | Implemented, fixture verified | WF-29 parsed rows and deduplicated replay through n8n. Google credentials and an approved sheet are required for live scheduling. |
| Approved source retrieval | Implemented with provider configuration pending | WF-30 native Qdrant route and embedding node. Scope and result metadata validated by the backend. Live approved corpus ingestion and retrieval remain unverified. |
| Operational Digital Twin mapping | Implemented and locally tested | Evidence-checked crosswalk available. No verified customer dataset or external approval reference is supplied. Simulator results remain estimates. |
| Native release | In verification | No Docker runtime checks are part of acceptance. Existing Compose files preserved for optional deployment. |

Final verification completed with 183 passed, one existing warning, 31 native n8n imports and a smoke test of the extracted native candidate. The previously verified 28-workflow local release remains available unchanged.

## Website gap closure acceptance

- [x] Render 13 operator and eight customer destinations in the native preview.
- [x] Capture desktop operator and mobile customer screenshots.
- [x] Verify customer named sign-in, order scope, sign-out and private-link compatibility in Edge.
- [x] Run TypeScript, Vite and the complete local backend regression.
- [x] Create source-line master and Phase 17 workflow capability matrices.
- [ ] Verify all per-page business actions, charts, translations and route permissions.
- [ ] Verify live providers and individual schedules.
- [ ] Rebuild the final clean release, refresh the complete bilingual handover and deliver the standalone presentation.

- [x] Smoke-test the exact website preview candidate from an extracted ZIP.

- [x] Re-import all 31 exports and execute WF-21 and WF-22 against isolated native fixtures.

- [x] Verify customer checkpoint chart filtering and reset in Edge.
- [x] Inventory 16 n8n schedule triggers and distinguish settings from observed executions.
