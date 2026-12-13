# AutoraX submission handover

This release builds on the checked-out AutoraX application and the supplied 20 workflow exports. The active delivery instructions are in [DEPLOY_TONIGHT.md](../DEPLOY_TONIGHT.md). The template [patch report](../n8n/trial/PATCH_REPORT.txt) records the archive’s original claims. Release changes are recorded here.

## Verification and deployment state

- The existing Vercel demo returned HTTP 200 from both readiness and workspace discovery. Readiness reported PostgreSQL and workspace discovery reported `competition_demo`. Those probes establish availability of the existing demo on December 13 in Cairo. The new standard build has separate deployment steps. [Existing demo](https://project-574fr.vercel.app/) · [readiness](https://project-574fr.vercel.app/ready)
- GitHub confirmed that Vercel built the submitted revision. The deployment details require project access. [Vercel deployment](https://vercel.com/autorax/project-574fr/CBKR2hmprZVDtVtsmLkZ2Uy4qYcE)
- Local production build and TypeScript checks passed. Chrome passed eight standard browser tests and the separate competition portal test, including direct navigation and Arabic RTL in the demo.
- The clean release checkout passed 180 backend tests. Seven tests for legacy workflow exports were skipped because those exports are kept in the original workspace. The ML suite passed nine tests and skipped one data-dependent test.
- Offline workflow checks covered all 20 configured exports and the four Cairo schedules. The Apps Script passed JavaScript syntax validation. Render and Compose YAML parsed.
- An isolated FastAPI process restart on SQLite preserved an imported order, its ML prediction, a customer assignment, and the latest checkpoint. The checkpoint API required the scoped credential and treated an exact duplicate as a replay.
- Authenticated Render, Vercel, Supabase and n8n administration, production credential rotation, a hosted database restart with release data, approved Qdrant indexing, and live provider tests still require account access. Live usage and remaining trial days are unverified. The checks in this release did not start a live n8n workflow.

## Audit

| Scope inspected | Finding and release work |
|---|---|
| `backend/app/config.py`, `main.py`, `db.py`, `migrate.py`, `models.py`, `database/migrations` | The local fallback can start on SQLite. Production now checks PostgreSQL and distinct secrets before migration. Migration 025 persists the trial ledger. |
| `workspace_access.py`, `customer_accounts.py`, `tracking.py`, `recovery.py`, `routers/events.py`, `routers/twin.py` | The operator portal used a shared HTTP workspace credential. The web app now has a sign-in form and clears the credential on logout. Customer passwords are scrypt-hashed and tracked orders have explicit ownership. Production approval accepts a reviewer credential and planning export AX-06 reads the persisted approval. |
| `frontend/src/pages`, `App.tsx`, `api/client.ts`, `hooks.ts` | Added the sign-in path, CSV intake preview and trial snapshot display within the existing pages. The customer tracking page already refreshed from the API. Existing English/Arabic customer content and RTL layout are retained. |
| `routers/pipeline.py`, `replay.py`, `predictor.py`, `schemas.py`, `artifacts/late_delivery_v1`, `data/samples`, `ml` | Configured-data replay already used leased batches. Added operational CSV preview/save to the website using the same validated record structure and scorer as JSON intake. Sample operational input has a timezone-aware timestamp. Invalid records can be corrected in the editable preview and resubmitted. The trained model was reused. |
| `source_sync.py`, `customer_mail.py`, `deploy/google-sheets-checkpoints.gs` | Added a checkpoint-only secret and an edit-trigger adapter for the existing source movement route. The backend deduplicates stable IDs, retains history and rejects stale scans and conflicting ID reuse. |
| `approval_followup.py`, `operational_followup.py`, `review_sync.py`, `agent_tools.py`, `notification_dispatch.py` | Aligned outgoing webhook headers, constrained AX-18 to a dedicated server-to-server credential, and added a database-backed reservation guard. Notification dispatch uses existing durable alerts, notices and leases. Timeout or quota refusal leaves business records available. |
| `backend/requirements.txt`, `backend/Dockerfile`, `render.yaml`, `deploy/compose.yaml`, `frontend/package.json`, `frontend/vercel.json`, `.env.example` | Render builds from the repository root so migrations, model artifacts and simulation data travel with the backend. Production replay defaults to the synthetic fixture. Vercel uses the existing SPA rewrite. |
| `n8n/trial/workflows`, `configure_urls.py`, archive instructions and budget | All 20 are present and inactive. The offline checker verifies connections, enabled schedules, webhook authentication, route-origin placeholders and obvious literal headers. AX-03 forwards a reviewer credential and disables saved execution data. AX-06 retrieves authoritative approved status. AX-18 uses a dedicated credential. |

Security review covered the two local commits and the release paths. Legacy workflows are retained locally for reference. Publish the sanitized trial exports and use a fresh admin credential because the previous token was reported exposed. Customer registration remains administrator-provisioned. Password reset and email verification are pending. Named operator accounts, role-specific operator permissions and application rate limits are pending. The current shared operator login gives workspace access, while administrator API actions still require the private admin token.

## Feature coverage

| Feature and website | Backend and persistence | Trigger and output | State |
|---|---|---|---|
| Operator workspace and administrator controls | `workspace_access`, `/v1/workspace/operator-session`, admin token and reviewer records | Operator signs in, reviewer or administrator presents their own additional credential for restricted actions | Shared operator login, production browser sign-in pending |
| Customer Portal and My Orders | `customer_accounts`, `tracking`, `/v1/customer/session`, `/v1/customer/orders`, customer accounts, ownership and sessions | Provision, sign in, fetch owned orders and revoke session | Local tests; hosted accounts pending |
| Orders, Import Orders and Risk Queue | `events`, `predictor`, `pipeline`, `/v1/shipments/import-csv`, event, prediction and replay cursor tables | Website CSV preview or approved integration event (AX-02), configured batch via AX-10, saved predictions | Operational CSV and server-side score; full Excel order import and durable staging of invalid rows pending |
| Missing and invalid fields | CSV preview and model schema validation | Row-level errors, edit CSV in preview, then save valid rows | Absent optional metadata stays nullable; dedicated bulk field editor and staged-import history pending |
| Dashboard and Reports | `dashboard`, `model_monitoring`, predictions, events and reviews | API queries render recorded metrics | Local checks; hosted dataset and reporting verification pending |
| Shipment tracking and Dispatch | `tracking`, `source_sync`, `/v1/dispatch/source-movements`, tracking, notices and source movements | Scoped direct Sheets update or AX-09/11/12; duplicate-safe checkpoint and customer message | Local checks; spreadsheet trigger and provider test pending |
| High-risk alerts and email | `ops`, `customer_mail`, `notification_dispatch`, alerts, notices and worker leases | Queue-aware dispatch through AX-13 or AX-14 | Provider acceptance pending; email one per run |
| Digital Twin and Strategy Lab | `routers/twin`, `twin/*`, scenario runs and disruption recommendations | Browser initiates simulation; scores reflect modeled assumptions | Local simulation, no carrier execution |
| Incident and shared disruption | `recovery_incidents`, `command`, recovery cases and evidence | Recorded operational evidence; AX-08 reads open exposure groups | Local fixtures; hosted operational validation pending |
| Approval, handoff and outcomes | `recovery`, `events`, `twin`, action reviews, handoffs, outcomes | Website or AX-03 records human review. AX-06 reports planning confirmation. AX-04 reconciles deadlines. AX-19/20 remain sandbox. | Local coverage; external workflow verification pending |
| Finalized review sync and knowledge | `operational_reviews`, existing RAG layer and review snapshots | AX-07 syncs eligible records; AX-18 retrieves scoped policy/resolved-case evidence | Full Qdrant indexing and revocation proof pending |
| Customer and operator assistants | `agent_tools`, short-lived order scopes and tracking evidence | Explicit user question invokes AX-16 or AX-17 | Local contracts/mocks; OpenAI and Qdrant live behavior pending |
| Automation health, budget and reports | `ops`, `automation_budget`, WorkflowExecution and trial ledger | AX-01 failures, AX-05 health, AX-15 digest, admin Cloud snapshot | Guard simulated locally; Cloud billing, provider and digest pending |

## Workflow readiness

All exports passed offline structural checks. Every provider-backed test and production activation requires account configuration.

| AX | Trigger and responsibility | Specific pending verification |
|---|---|---|
| 01 | Error trigger, log workflow failure | Configure Error Workflow per export and confirm redacted errors |
| 02 | Authenticated order event webhook | Verify deduplication and downstream processing with a representative request |
| 03 | Authenticated human approval webhook | Verify forwarding of the reviewer credential and rejection of replay |
| 04 | 07:00 Cairo approval-deadline sweep | Verify escalation behavior and synchronous deadline enforcement for production policy |
| 05 | 07:15 Cairo workflow health | Compare records to real n8n executions |
| 06 | Approved planning webhook | Verify authoritative lookup and one planning record on retry |
| 07 | Finalized review webhook and manual backfill | Exercise the backend’s 200-record limit and bounded continuation. Verify approved indexing separately. |
| 08 | 07:30 Cairo and manual exposure read | Compare against known incident fixtures and live data |
| 09 | Authenticated checkpoint webhook | Test recorded, duplicate, conflicting and stale scans |
| 10 | Authenticated persisted replay batch | Test overlapping starts, recovery across restart and batch sizing |
| 11 | Authenticated checkpoint CSV/XLSX upload | Verify both formats, incomplete rows and row-level errors in the installed n8n version |
| 12 | Manual reconciliation of selected Sheets tab | Bind the actual document and tab. Prefer direct edit trigger for routine changes. |
| 13 | Batched Telegram sweep and manual trigger | Verify two individual alerts, skipped reviewed orders and draining beyond one page |
| 14 | Authenticated customer-email dispatch or manual claim | Verify one intended recipient, provider acceptance and uncertain-delivery quarantine |
| 15 | 08:00 Cairo Gmail digest | Confirm recipients, real counts and single daily delivery |
| 16 | Customer AI webhook | Verify own-order evidence, language and graceful fallback |
| 17 | Operator AI webhook | Verify order scope, incident grounding and simulation output |
| 18 | Dedicated authenticated retrieval webhook | Check both collections, metadata, embeddings and citation links |
| 19 | Manual sandbox reconciliation | Verify sandbox isolation. Keep unpublished in production. |
| 20 | Manual sandbox checkpoint feed | Provide the designated local feed and verify synthetic-only scope. Keep unpublished in production. |

Read the [trial budget](../n8n/trial/TRIAL_BUDGET.md) for the 600/300/100 allocation, and use the [demonstration sequence](../DEPLOY_TONIGHT.md#6-demonstrate-and-submit) to record actual outcomes. Enter provider-confirmed URLs and usage only after testing against the respective account.
