# AutoraX Final Technical Report

## Executive summary
AutoraX is a logistics control tower for operators, assigned reviewers, and customers. It combines shipment records, a late-delivery model, private tracking, approved knowledge, and supervised recovery planning. Delivery estimates, model scores, and simulation output carry distinct meanings. The pilot uses existing Vercel projects, an isolated schema in Supabase PostgreSQL, and operational workflows in n8n Cloud.

### الملخص التنفيذي
أوتوراكس منصة لمتابعة الشحنات وتقييم مخاطر التأخير. تعرض المنصة بيانات الشحنة وتاريخ التحديثات، وتساعد فريق التشغيل على مراجعة البدائل قبل اتخاذ القرار. تقرأ خدمة المعرفة السياسات المعتمدة من قاعدة البيانات، وتبقى قرارات التنفيذ بيد المراجع المخوّل. بيانات العرض مصطنعة، ونتائج المحاكاة تقديرات للتخطيط.

## Problem definition
In fragmented shipping operations, order intake, latest scans, carrier confirmations, customer promises, and approval decisions can sit in different systems. An operator needs to distinguish a missing scan from a proven delay and identify a decision owner before a commitment becomes infeasible. AutoraX stores evidence and routing decisions together so those distinctions remain available during handoff.

## Scope and roles
Operators work in the authenticated workspace. Customers use an authenticated account tied to specific orders or a private per-order tracking credential. Assigned reviewers decide on recommendations under the recovery service’s access checks. Digital Twin outcomes are planning estimates and delivery facts come from recorded checkpoints. A planning handoff records approval through a connector and requires separate evidence of any real operational execution.

## System requirements
The application accepts bounded CSV shipments, persists model outputs and evidence, limits customer access by ownership, and preserves an audit trail. Production requires authenticated workspace write access, distinct service credentials and approved workflow origins. Recovery must continue from durable pending state across Vercel invocations. Browser workflows require useful validation messages and access controls on both client and server.

## System architecture
The Vite React app communicates with FastAPI over HTTPS. FastAPI reads and writes the existing Supabase PostgreSQL schema through the Vercel-compatible pooler. The persisted ML artifact runs in the API process. Python uses pgvector for approved semantic retrieval and BM25 for lexical fallback. n8n Cloud routes operational webhooks, deadlines, provider notifications, and tracking-sheet updates.

Diagram: Browser → FastAPI → PostgreSQL → Shipment, approval, knowledge and delivery ledgers
Diagram: FastAPI → Persisted ML model | Python RAG → pgvector / BM25 | Approved human decisions
Diagram: n8n Cloud ↔ Authenticated FastAPI → Google Sheets / Gmail / Telegram

## Data engineering
Shipments use shipment_reference, order_datetime and the 20 model features from FeaturesV1. Optional business metadata is kept outside the model feature order. CSV import validates timestamps, typed numbers, required fields and duplicate references, and enforces a 100-row request bound. The demonstration dataset uses a dedicated dataset identifier and a synthetic data class. The generator chooses plausible input scenarios after running the shipped model; scores are never stored in the CSV as fabricated labels.

## Machine learning
The shipped lifecycle is documented by artifacts/late_delivery_v1/metadata.json, config/thresholds.yaml and artifacts/late_delivery_v1/test_eval.json. Inference uses the persisted preprocessing and classifier pipeline. The risk tier uses thresholds specific to the shipping mode; the output score is a model risk score with calibration limitations. Novel categories can generate warnings and out-of-range features can require manual review. The historical holdout and the 50 intentionally selected synthetic scenarios measure different things.

## Backend engineering
FastAPI validates requests with Pydantic and restricts provider clients to bounded calls. SQLAlchemy sessions scope application transactions. The hosted knowledge ingestion path persists normalized chunks in PostgreSQL. Duplicate shipment references and checkpoint source IDs are checked before recording a second operational event. The independent daily recovery callback reads saved job state using an authenticated Vercel request.

## Database design
The application stores events, predictions, recommendations, reviewer actions, order accounts, tracking state, source movements, notices, workflow executions, documents, and approved vectors. The vector table uses a chunk foreign key and a SHA-256 content hash; approval and audience metadata remain authoritative in the document record. Customer order links constrain named sessions to authorized orders. Migration 027 verifies or provisions pgvector with a lexical fallback for restricted deployments.

Diagram: events → predictions → recommendations → action reviews and planning handoffs
Diagram: tracking → source movements and notices | customers → authorized order links
Diagram: documents → approved_knowledge_vectors | workflow executions → trial accounting

## Frontend engineering
The protected website loads workspace configuration and stores a valid operator authorization intended for the current session. Operator and customer entry pages use explicit labels, feedback while signing in, a password visibility toggle, focus indicators and distinct portal links. The knowledge UI displays source names and versions. The Strategies view shows selected stored order evidence beside the existing scenario catalog.

## Operator portal
Sign in to the workspace, open Orders and filter by tier or search a shipment reference. The order detail shows assessed features, model risk, recommendations, review history where supported, and action links. The Dispatch desk uses a separate backend credential for privileged operations. Never distribute that credential as the general operator password. Knowledge and Automation show answers with citations and workflow evidence, respectively.

## Customer portal
Open the tracking route, sign in or use an authorized private order key, then select a visible shipment. The order page shows location, milestone history, messages, recorded promise and estimated delivery. The customer assistant works on authorized order data; lexical policies remain available when generation is disabled. Mail notifications depend on a configured dispatch integration and an intended recipient. Demonstration fixtures use the message board.

## Digital Twin
The Strategies workspace distinguishes stored order evidence from synthetic network simulation. It compares a baseline with supported actions such as alternate sourcing, expedite and extra buffer. Simulated means and costs are planning quantities from the data pack. A model score on an order does not by itself select a network scenario. Confirm the explicit product, location, route, and supply crosswalk before interpreting a scenario for a real order. A missing crosswalk keeps that decision conditional. In the hosted benchmark, CASE-001 ran with four replications, returned seven ranked interventions and ranked STRAT-04 first. A real stored synthetic order, AX-SYNTH-035, had a risk score of 0.83273 and a recorded recommendation. The test deliberately treated that order evidence and CASE-001 as separate inputs.

## Incident Response
Operational incident views group affected orders by verified scope and recorded movement evidence. Reports should record confirmed facts, hypotheses, missing evidence, and investigation ownership separately. The operator can use risk, delays and route observations to prioritize review. Shared disruption evidence can justify investigating a group; it does not establish root cause without a recorded observation or operator confirmation.

## Recommendation and human approval
High-risk predictions can produce a structured policy recommendation and recovery case. The review endpoint preserves reviewer authorization and persists reasons and decisions. A planning handoff must read authoritative approval before forwarding recommendations. For synthetic examples, all downstream effects remain safe for a demonstration and provider delivery or fulfillment requires separate evidence. AX-SYNTH-035 rejected an unauthorized approval with HTTP 401 and accepted the designated reviewer’s approval with HTTP 201. The authoritative planning API returned 200. Workflow follow-up was unavailable and the decision recorded execution_performed=false.

## Python RAG
An uploaded source is normalized and chunked. A versioned chunk becomes retrievable when an authorized approval establishes audience and provenance. PostgreSQL filters active rows before approved vectors or excerpts can contribute to an answer. Exact cosine distance uses a 3,072-dimensional vector for the configured embedding model. BM25 provides approved excerpts when semantic evidence or the embedding provider is unavailable. Revocation takes effect at the authoritative row check before asynchronous deletion.

Diagram: Original policy → normalize → persist version → approve by audience → durable embedding job → pgvector
Diagram: Authorized question → audience filter → cosine search or BM25 → cited excerpts → optional model answer

## AI assistants
Customer questions use scoped order access, latest recorded status, estimates, checkpoints and customer policies. Operator investigation draws on order, prediction, recommendation, incident and eligible simulation evidence. The assistant separates assumptions from facts and never makes the approval decision. A provider failure preserves recorded facts or approved excerpts when those are available. The ordinary Python answer path does not call n8n.

## Automation architecture
Workflow HTTP Request nodes that read or write FastAPI use the backend header type. Inbound webhook gates use a separate shared token. Provider authorization comes from the configured Google, Gmail and Telegram credentials. PostgreSQL tracks receipts and pending work where the workflow supports safe recovery. Logs and exports omit credential values.

## Workflow inventory
The following workflow pages are built from the 20 repository exports. Publication is the state observed in the new workspace at audit time. A published workflow is only an activation status. Live execution and provider acceptance require separate evidence.

## Google Sheets tracking
AX-12 has a native Google Sheets Trigger and a manual reconciliation path. The export watches appended rows every five minutes. A row carries a source, external ID, event ID, timestamp, stage and location with optional inventory or delivery context. The adapter validates source/stage compatibility and rejects stale or conflicting records. A changed observation uses a new external ID and a later timestamp. The trigger and manual reader both need access to the intended workbook and worksheet.

## Telegram and Gmail
Telegram notifications are eligible for selected unreviewed high-risk operational orders; individual delivery receipts require an actual provider response. Gmail customer updates claim durable pending messages and persist provider acceptance or uncertain-delivery state. A management digest is separate from milestone mail. Use controlled recipients during acceptance. The synthetic bulk seeding path does not invoke n8n or send messages.

## Security architecture
The backend verifies workspace sessions, administrator headers, assigned reviewer credentials and order ownership separately. Secret values are held in deployment and connector credential stores. Service scope must match the route. API origin checks apply to authenticated browser writes. Reviewed, active, audience-scoped documents are eligible for retrieval; embedded text is treated as evidence rather than instructions.

## Deployment and hosting
The public frontend remains the rollback reference until the updated preview meets acceptance. The frontend preview targets an existing Vercel backend. Supabase uses PostgreSQL pooling and an isolated schema. The Vercel Hobby recovery cron sends an authenticated daily request. An app deployment may pass its build while a hosted startup migration still requires a readiness check.

Diagram: GitHub preview branch → protected Vercel frontend → Vercel FastAPI → Supabase PostgreSQL
Diagram: GitHub backend branch → Vercel FastAPI → authenticated daily recovery → durable application queues

## Testing and quality assurance
Local backend tests run in isolated SQLite databases. The Playwright suite uses a fresh local database and the compiled dashboard. Hosted verification must separately cover readiness, authentication, persistence, model output, cited retrieval, external notifications, and actual n8n executions. A successful mocked notification or a disabled workflow does not establish delivery.

## Performance and execution optimization
Batch CSV import and checkpoint reconciliation bound the volume per call. Daily maintenance schedules and the native Sheets trigger preserve trial capacity compared with frequent broad polling. Local risk scoring and Python knowledge lookup do not start cloud workflows. The original 1,000-execution allocation reserves 600 operations, 300 testing and demos, and 100 emergency recovery. Reconcile these allocations against the live tenant counter and exact subscription expiry before scheduling around a deadline.

## Demonstration scenario
Open the protected preview as an operator, locate an AX-SYNTH shipment and inspect its model score. Compare the stored guidance with the available network scenarios, explain evidence gaps, and obtain assigned reviewer approval only where authorization and eligibility apply. Append a checkpoint through the approved connector or use the provided direct API acceptance inputs. Verify customer-owned order state, then ask a policy question and inspect its citations. Only demonstrate live provider delivery when a verified test receipt exists.

## Project contributions and technology stack
The project contains data engineering, model training and evaluation, a FastAPI service, a React application, named session controls, migrations, workflows, and hosting configuration. Data model and evaluation artifacts are versioned alongside code. This report does not assign individual authorship without verified contribution records.

## Limitations and future improvements
Synthetic observations do not validate real Egyptian lane performance. Model warnings should accompany unseen categories and uncalibrated scores. Scenario decisions remain conditional without an explicit order-to-network mapping. OpenAI quota can limit generated answers and embedding indexing. Cloud OAuth access, recipient binding, webhook authentication, and published workflow configuration require live verification. Superseded AI workflows and sandbox flows are retained as references.

## Conclusion
AutoraX brings together recorded shipment evidence, model risk tiers, supervised recommendations, approved Python retrieval, and operational automation. The release record and acceptance matrix are the authority for which features were verified on the deployed system. Production promotion remains subject to successful complete acceptance.

## Appendix A — Endpoints and operator runbook
GET /ready verifies database dialect, retrieval mode and build commit. POST /v1/shipments/import-csv previews or ingests a bounded CSV file and accepts the admin-gated demonstration mode. POST /v1/dispatch/source-movements submits a source checkpoint. POST /v1/knowledge/chat requires operator authorization. GET /v1/automation/trial-budget shows the recorded reconciliation state.

## Appendix B — Data dictionaries and references
The data/demonstration directory contains a repeatable generator, the 50 orders in CSV and XLSX, the source checkpoint list, and a blank workbook. knowledge/demonstration contains the 20 synthetic policies as individual Markdown files. DEPLOY_TONIGHT.md and docs/workflow-production-matrix.md describe setup, verification and activation. No private credential appears in the public handover.
