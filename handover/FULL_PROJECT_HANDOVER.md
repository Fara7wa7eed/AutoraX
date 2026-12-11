# AutoraX architecture and operational handover

AutoraX helps dispatch teams identify missed delivery commitments, prioritize recovery, and communicate recorded changes. The platform compares estimated strategies separately from measured shipment outcomes.

```mermaid
flowchart LR
  Intake[Operational intake] --> API[FastAPI]
  API --> DB[(Shipment, recovery and notice records)]
  DB --> UI[Operator Control Tower]
  DB --> Portal[Private Customer Portal]
  Source[Source adapter] --> WF26[WF-26 checkpoint]
  WF26 --> API
  WF27[WF-27 sandbox schedule] --> API
  WF18[WF-18 escalation sweep] --> API
  WF18 --> Telegram[Telegram]
  UI --> Approval[Reviewer approval]
  Approval --> DB
  WF21[WF-21 fulfillment] --> API
  WF23[WF-23 delivery outbox] --> Gmail[Gmail]
  WF13[WF-13 morning digest] --> Gmail
  UI --> WF25[WF-25 investigation agent]
  Portal --> WF24[WF-24 customer agent]
  WF24 --> API
  WF25 --> API
  WF25 --> Twin[Digital Twin simulation]
```

## Workflow and data boundaries

- FastAPI authenticates users and integrations, validates movement ordering, records idempotent transitions and runs the model and the Digital Twin.
- n8n owns scheduled polling, workflow routing, AI agent calls, Telegram, Gmail and fulfillment orchestration.
- SQLite is used for isolated local rehearsals. PostgreSQL is the Compose deployment database.
- The committed delivery timestamp determines operational lateness. The current ETA is editable. A reconstructed commitment is labeled inferred.
- WF-24 uses a short-lived authorization for the chosen customer order. WF-25 uses an operator scope for the selected operational order, local draft policy and a bounded simulation. The workflow model cannot decide access permissions.
- An authenticated upstream checkpoint is evidence of a reported movement. A sandbox receipt remains a simulated outcome. The benchmark model ranks risk. Its scores and Digital Twin estimates are not measured shipment outcomes.

## Website guide

| Page | Main actions | Record source |
| --- | --- | --- |
| Welcome | Open dispatch operations or track an order | Navigation |
| Dashboard | Review performance and the outstanding workload | Workflow, recovery and benchmark summaries |
| Dispatch desk | Search by reference, location or stage, inspect operational priority, edit tracking and investigate | Operational orders and source movements |
| Import orders | Validate and score operational JSON rows | Shipment ingestion and model |
| Orders | Browse scored shipments and open order history | Prediction and recommendation records |
| Recommendations | Compare a simulation, choose an operational action, approve or reject, acknowledge customer support | Reviews, handoffs, twin scenario runs and support tickets |
| Strategies | Run and compare Digital Twin scenarios | Synthetic scenario pack and persisted simulation results |
| Automation | Inspect workflow inventory and execution status | n8n exports and recorded executions |
| Reports | Inspect model evaluation and recovery results | Provenance-aware model and recovery reports |
| Knowledge | Inspect the local policy collection | Indexed reference documents |
| Incidents | Assign and escalate shared disruption cases | Recovery cases and exposure groups |
| Customer Portal | Unlock an order, review location, ETA and notices, ask about it, send a support request | Order-scoped tracking records |

## Database milestones

| Migration | Purpose |
| --- | --- |
| 019 | Preserve the original delivery commitment apart from the ETA |
| 020 | Label how the original promise was recorded or reconstructed |
| 021 | Record idempotent upstream movements |
| 022 | Persist customer mail ownership, attempts and reconciliation state |
| 023 | Persist scoped and deduplicated customer support requests |

## التشغيل وشرح الموقع بالمصري

أوتوراكس بيساعد فريق التشغيل يعرف مين من الطلبات اتأخّر، ويختار طريقة يتعامل بيها مع التأخير، ويبلغ العميل بآخر معلومة متسجلة. في شاشة التشغيل تقدر تبحث عن طلب وتشوف أولويته التشغيلية ودرجة المخاطر من الموديل. المراجع يختار الإجراء ويوافق عليه أو يرفضه. صفحة الطلب بتعرض نتيجة التنفيذ التجريبي والإيصال لو اتسجّل.

صفحة العميل فيها تتبّع بكود خاص بكل طلب. العميل يقدر يشوف ميعاد التسليم الأصلي، وميعاد الوصول المتوقع، وآخر مكان متسجل، والرسائل، ويبعت طلب مساعدة. شاشة التوصيات فيها قائمة لطلبات المساعدة علشان فريق التشغيل يراجعها.

مسارات n8n بتتابع الحالات اللي محتاجة تدخل وبترسل الإشعارات لما حسابات الخدمة تكون متفعّلة. المحاكاة بتوضح تكلفة ووقت تقريبيين، ونتايجها بتظهر كأرقام تجريبية. لو خدمة الذكاء الاصطناعي مش متاحة، مساعد العميل المحلي بيرجع للمعلومات المسجّلة.

## Setup and evidence

Run the Windows launcher using the project's Python environment. It prints a local URL and one-time sample access details. Preview credentials are omitted from this handover. Open the checklist for agent credentials and the source feed setup. Use the node inventory and API reference for implementation details.

Live AI, Gmail, Telegram and external logistics feeds require approved credentials and destinations. The local workflow tests use synthetic records. The current policy is a draft. Qdrant-primary orchestration, verified operational mapping to the twin, and a full independent facility-data rollout remain incomplete.
