# n8n production verification matrix

Webhook paths below are relative to https://farry21.app.n8n.cloud. Bind credentials in n8n before activation. None of these rows has passed a live production run.

Estimated cost counts one start per workflow, including one per AX-14 email. Count retries, child workflows and AX-01 separately. Backend guard reservations and actual Cloud usage are separate counters.

## Seven skipped legacy tests

The seven tests in `backend/tests/test_automation_workflows.py` expect the old `n8n/workflows/WF-*` exports. That directory is outside the public release. The presence test and assertions about the five-minute replay, per-minute polling, the old Gmail credential ID, and the combined `RAG_autorax` file are obsolete for this deployment. Backend dispatch and AX-10/13 replace those scheduled polling paths. The intent tests for durable order batching, individual alerts with a review recheck, and workflow outcome logging remain relevant to AX-10/13 and the new delivery paths. Structural validation alone does not establish their live equivalence. The old combined operational-review agent topology has no one-for-one live parity result, and AX-07 synchronization and AX-18 approved retrieval still require separate live checks.

| Workflow | Webhook | Referenced backend routes | Credential bindings | Nonsecret variables | Trigger and activation | Run cost | Status |
|---|---|---|---|---|---|---:|---|
| AX-01 Error Handler | — | /v1/workflows/n8n | AutoraX Backend Admin Header | — | Error hook; assign in settings where appropriate | 1 base | Offline structure only |
| AX-02 Order Event Intake | /webhook/32679c06-21cd-4808-814d-f1e0001f1825 | /v1/events, /v1/workflows/n8n | AutoraX Backend Admin Header, AutoraX Inbound Webhook Header | — | Authenticated webhook; publish after controlled test | 1 base | Offline structure only |
| AX-03 Human Approval | /webhook/8035f175-ddf8-41b9-8294-79fb35d485ec | /v1/recommendations/, /v1/workflows/n8n | AutoraX Backend Admin Header, AutoraX Inbound Webhook Header | — | Authenticated webhook; publish after controlled test | 1 base | Offline structure only |
| AX-04 Approval Deadline Monitor | — | /v1/approval-backlog, /v1/recovery/sweep, /v1/workflows/n8n | AutoraX Backend Admin Header | — | Daily 07:00 Africa/Cairo; publish after controlled test | 1 base | Offline structure only |
| AX-05 Automation Health | — | /v1/workflows, /v1/workflows/n8n | AutoraX Backend Admin Header | — | Daily 07:15 Africa/Cairo; publish after controlled test | 1 base | Offline structure only |
| AX-06 Approved Planning Handoff | /webhook/7bbda6c3-c679-49e0-8a8f-ca0868a20c82 | /v1/automation/approved-planning/, /v1/workflows/ | AutoraX Backend Admin Header, AutoraX Inbound Webhook Header | — | Authenticated webhook; publish after controlled test | 1 base | Offline structure only |
| AX-07 Review Reconciliation | /webhook/a8fbbd5a-cc28-4c11-88ba-fce981ebd4fc | /v1/operational-reviews/sync | AutoraX Backend Admin Header, AutoraX Inbound Webhook Header, AutoraX Telegram | AUTORAX_TELEGRAM_CHAT_ID | Authenticated webhook; publish after controlled test | 1 base | Offline structure only |
| AX-08 Shared Disruption Exposure | — | /v1/recovery/exposure-groups, /v1/workflows/n8n | AutoraX Backend Admin Header | — | Daily 07:30 Africa/Cairo; publish after controlled test | 1 base | Offline structure only |
| AX-09 Logistics Checkpoint Intake | /webhook/55590d85-299e-4b04-a24e-74e05e6fe52f | /v1/dispatch/source-movements | AutoraX Backend Admin Header, AutoraX Inbound Webhook Header | — | Authenticated webhook; publish after controlled test | 1 base | Offline structure only |
| AX-10 Persistent Order CSV Intake | /webhook/f0b38de2-1200-41f5-9228-ebd3ae8d94cc | /v1/order-processing/status, /v1/pipeline/run-batch, /v1/workflows/n8n | AutoraX Backend Admin Header, AutoraX Inbound Webhook Header, AutoraX Telegram | AUTORAX_CSV_WORKFLOW, AUTORAX_TELEGRAM_CHAT_ID | Authenticated webhook; publish after controlled test | 1 base | Offline structure only |
| AX-11 CSV and Excel Checkpoint Upload | /webhook/9fe46c07-f045-4090-9f0c-3b94deae884c | /v1/dispatch/source-movements | AutoraX Backend Admin Header, AutoraX Inbound Webhook Header | — | Authenticated webhook; publish after controlled test | 1 base | Offline structure only |
| AX-12 Google Sheets Checkpoint Intake | — | /v1/dispatch/source-movements | AutoraX Backend Admin Header, AutoraX Google Sheets | — | Native row-added trigger every five minutes; manual reconciliation retained | 1 base | Offline structure only |
| AX-13 High Priority Telegram Alerts | /webhook/a67d0827-88db-4e5f-bb40-ce09f1310b2b | /v1/alerts/, /v1/alerts/telegram/due, /v1/alerts/telegram/sweep, /v1/workflows/n8n | AutoraX Backend Admin Header, AutoraX Inbound Webhook Header, AutoraX Telegram | AUTORAX_TELEGRAM_CHAT_ID | Authenticated webhook; publish after controlled test | 1 base | Offline structure only |
| AX-14 Customer Email Updates | /webhook/autorax-customer-email-dispatch | /v1/dispatch/mail/, /v1/dispatch/mail/claim | AutoraX Backend Admin Header, AutoraX Gmail, AutoraX Inbound Webhook Header | — | Authenticated webhook; publish after controlled test | 1 base | Offline structure only |
| AX-15 Cairo Morning Gmail Digest | — | /v1/automation/impact, /v1/dispatch/changes, /v1/events, /v1/knowledge/documents, /v1/knowledge/health, /v1/order-processing/status, /v1/recommendations, /v1/risk-queue, /v1/workflows, /v1/workflows/n8n | AutoraX Backend Admin Header, AutoraX Gmail | AUTORAX_DAILY_DIGEST_DAYS, AUTORAX_DAILY_DIGEST_TO, AUTORAX_WEBSITE_URL | Daily 08:00 Africa/Cairo; publish after controlled test | 1 base | Offline structure only |
| AX-16 Customer AI Agent | — | — | — | — | Historical export only; leave unpublished | 0 planned | Python replacement |
| AX-17 Operator AI Agent | — | — | — | — | Historical export only; leave unpublished | 0 planned | Python replacement |
| AX-18 Approved Qdrant Retrieval | — | — | — | — | Historical export only; leave unpublished | 0 planned | Python replacement |
| AX-19 Sandbox Fulfillment Reconciliation | — | /v1/recovery/handoffs/, /v1/recovery/retry-due, /v1/recovery/sandbox-pending | AutoraX Backend Admin Header | — | Manual sandbox only; leave unpublished in production | 1 base | Offline structure only |
| AX-20 Sandbox Checkpoint Feed | — | /v1/dispatch/orders, /v1/dispatch/source-movements, /v1/workspace | AutoraX Backend Admin Header | AUTORAX_SANDBOX_FEED_URL | Manual sandbox only; leave unpublished in production | 1 base | Offline structure only |

AX-07 reconciles reviews through FastAPI. Review completion does not approve or index a knowledge document automatically.
Python AI, embedding and retrieval use no n8n webhooks. PostgreSQL provides pgvector and approved BM25 fallback. Confirm the actual usage and expiry in the n8n workspace before activating schedules.
Preserve 600 operations, 300 testing and demonstration, and 100 emergency executions within the actual remaining allocation.

## Workspace audit on 14 December 2026

The live workspace at diva6.app.n8n.cloud showed one published copy of each AX-01 through AX-15. The native Sheets workflow was labeled “AX-12 Google Sheets Checkpoint Intake - Live.” Duplicate AX-01 and AX-07 drafts were left in place. AX-16/17/19/20 were unpublished and AX-18 was absent from the observed list. The tenant banner reported 0 of 1,000 executions used and 14 days left. The backend trial snapshot was unconfigured. Provider receipts and credential compatibility remain separate acceptance checks.
