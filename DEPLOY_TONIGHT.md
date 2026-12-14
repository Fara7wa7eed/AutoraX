# Deploy AutoraX

- Existing public fallback and submission URL until approval: https://project-574fr.vercel.app/
- Frontend preview: https://project-574fr-git-codex-autorax-submission-autorax.vercel.app/
- Production API on Vercel Hobby: https://project-ksmvb.vercel.app
- Readiness: https://project-ksmvb.vercel.app/ready
- Backend source branch: codex/autorax-vercel-backend. Frontend preview branch: codex/autorax-submission.
- Supabase project: ioafgkwacsoyrrycbsmi. Standard backend data is transaction-scoped to the autorax_backend schema.

The first Vercel backend commit verified against PostgreSQL was 9bed1f2. The daily recovery job, hosted persistence tests, and workflow activation have separate acceptance checks below.

## 1. Prepare locally

From `D:\documents\ChatGPT\autora x\AutoraX_Handover\autorax`, use Python 3.13, Node.js, npm, and Git. Install the dependencies and verify the build.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt pytest
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
Push-Location backend
..\.venv\Scripts\python.exe -m pytest -q
Pop-Location
.\.venv\Scripts\python.exe n8n/trial/check_exports.py
```

Use a new local database for the demonstration. In a fresh shell, set the following before starting the API. Remove the overrides by closing that shell. If `backend/.env` points at live services, use an isolated checkout without that file for the demonstration.

```powershell
$env:DATABASE_URL = 'sqlite:///./autorax_submission_local.db'
$env:AUTORAX_MODE = 'standard'
$env:REQUIRE_PRODUCTION_CONFIG = 'false'
$env:REPLAY_CSV = '../data/samples/dataco_fixture.csv'
$env:REPLAY_DATA_CLASS = 'synthetic_test'
$env:REPLAY_REMOVED_ROWS = ''
$env:TWIN_DATA_DIR = '../data/twin_pack'
Push-Location backend
..\.venv\Scripts\python.exe -m app.migrate upgrade
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/ready`. A local run returns `{"status":"ready","database":"sqlite"}`. Open `/import` for the order template and `/welcome` for the public landing page.

## 2. Vercel backend and Supabase

1. Use the existing Hobby backend project project-ksmvb. Vercel builds index.py as FastAPI with Python 3.13 and a 60-second function limit. Check /ready for status, PostgreSQL and commit after each deployment.
2. Keep DATABASE_URL, ADMIN_TOKEN, CHECKPOINT_SOURCE_TOKEN, N8N_WEBHOOK_TOKEN and N8N_AGENT_SECRET in the backend project’s Production environment only. Use distinct random application secrets. For DATABASE_URL use the Supabase pooler URI with its encoded password. The backend selects transaction pooling on Vercel, disables prepared statements and uses TLS. The app initializes migration 026 and earlier revisions through its lifespan in the isolated schema.
3. Add an independent CRON_SECRET with at least 32 random characters to the backend Production environment. Redeploy and confirm Cron Jobs logs show an authorized GET to /internal/recover-pending. The cron runs daily at 06:15 UTC, 08:15 Cairo during standard time, within Vercel Hobby’s hourly precision. It scans durable PostgreSQL alert and email queues and only invokes configured n8n webhooks for work that is due. A manual admin action can call the same endpoint with X-Admin-Token. The empty queue consumes zero n8n executions. Both callers share the existing leases and trial guard.
4. Verify the target project privately through Supabase SQL Editor: list tables in the autorax_backend schema and confirm the synthetic test rows there. Keep the demo schema and alias intact. Use a PostgreSQL backup for the hosted backend. Managed-file uploads and locally stored archive downloads return 503 on the hosted backend until durable object storage exists.
5. Approval deadlines are audited through the durable recovery records and AX-04. Telegram retries and mail leases stay in PostgreSQL. AX-10 stores its batch position in PostgreSQL. Missed review-sync hooks require an AX-07 reconciliation or retry. Sandbox fulfillment reconciliation and simulated feeds stay unpublished. The Vercel cron handles notification recovery. Existing approval, workflow and agent callbacks remain request-driven.

## 3. Frontend preview and demonstration accounts

1. In the existing frontend project project-574fr use VITE_API_BASE=https://project-ksmvb.vercel.app only for the codex/autorax-submission Preview branch, and rebuild that preview. The backend’s default CORS policy lists the preview branch alias. If using another preview domain, add that exact origin to the backend-only CORS_ORIGINS and redeploy. For approval-time cutover, add the public frontend origin to CORS_ORIGINS before promoting, then build with the Production VITE_API_BASE.
2. Securely provision the named operator using POST /v1/workspace/operators with X-Admin-Token and a generated password. Provision a customer using POST /v1/dispatch/customers. Assign the synthetic order using PUT /v1/dispatch/customers/{customer_id}/orders. Create a reviewer using POST /v1/recovery/reviewers with the intended region and policy role. Store the returned reviewer token privately.
3. Confirm the same synthetic order ID, ML prediction, owned customer parcel and scoped checkpoint are readable after a redeployment. Check wrong-scope requests and revoked sessions return 401. Time CSV and Digital Twin with representative test data. The CSV validator caps input at 250,000 characters and 100 records per request. Verify the selected workload within the 60-second function budget before increasing test size.
4. Keep the existing public demo until live preview checks finish and the user approves promotion.

## 4. Configure n8n Cloud

1. Read the actual Cloud execution counter and trial expiry before publication. Record used runs across operations, test/demo and emergency categories. Use the protected snapshot endpoint from a private admin client:

```http
PUT /v1/automation/trial-budget
X-Admin-Token: <private rotated admin token>
Content-Type: application/json

{"expires_at":"<provider expiry as timezone-aware ISO 8601>","operations":0,"testing":0,"emergency":0,"scheduled_remaining":56,"reconciled_reservations":0}
```

Use the workspace values in place of the example counts. Set `scheduled_remaining` to the number of future starts for the schedules you actually plan to publish. Reconcile only reservations you can tie to observed activity or establish were unused. The Automation page distinguishes the last reported Cloud counter from backend reservations. [n8n trial limits](https://docs.n8n.io/deploy/use-n8n-cloud/start-your-free-trial.md)

2. From the repository root, use `python n8n/trial/configure_urls.py https://project-ksmvb.vercel.app` and import only the configured exports under `n8n/trial/configured`. Back up superseded workflows and deactivate conflicting triggers. Rebind **AutoraX Backend Admin Header** (`X-Admin-Token`), **AutoraX Inbound Webhook Header** (`X-AutoraX-Webhook-Token`), and **AutoraX Approved Retrieval Header** (`X-AutoraX-Agent`, value `N8N_AGENT_SECRET`, restricted to AX-18). AX-03 also requires a backend-issued individual reviewer token on each request. Keep secret values in n8n credentials.
3. Reconnect Gmail OAuth in AX-14/15, Telegram bot in AX-07/13, Google Sheets OAuth in AX-12, OpenAI in AX-16/17/18 and Qdrant in AX-18. Complete OAuth from the selected n8n workspace with the callback displayed by its credential editor. Choose the actual tracking document and tab in AX-12. Check the Qdrant collections `autorax_approved_customer` and `autorax_approved_operator` against the embedding node’s model and dimensions, and verify approved metadata on each test point. Populate `AUTORAX_TELEGRAM_CHAT_ID`, `AUTORAX_DAILY_DIGEST_TO`, `AUTORAX_DAILY_DIGEST_DAYS=1`, `AUTORAX_WEBSITE_URL` and `AUTORAX_CSV_WORKFLOW=AX-10` in supported n8n configuration. Use designated demo recipients.
4. Start with AX-01 and set it as the error workflow for eligible exports. Test AX-02, AX-10, AX-13, AX-09, AX-14, AX-03 and AX-06 with synthetic inputs. Test AX-18 audience isolation before AX-16/17. Import AX-07/11/12 for controlled use. Publish after verifying test results and the real workflow URLs. Keep AX-19/20 unpublished in production.
5. Set backend webhook variables to the exact production URL from n8n. The suffixes below come from the supplied exports and can also be printed by `check_exports.py`. For direct invites, uploads and alerts use the specific authorized caller. The general webhook credential must stay server-side.

| AX | URL path suffix | Backend mapping or caller |
|---|---|---|
| 02 | `32679c06-21cd-4808-814d-f1e0001f1825` | Integration event intake. The browser batch CSV uses FastAPI. |
| 03 | `8035f175-ddf8-41b9-8294-79fb35d485ec` | Authorized reviewer integration with `X-Reviewer-Token`. The website uses FastAPI. |
| 06 | `7bbda6c3-c679-49e0-8a8f-ca0868a20c82` | `N8N_APPROVAL_FOLLOWUP_WEBHOOK_URL` |
| 07 | `a8fbbd5a-cc28-4c11-88ba-fce981ebd4fc` | `N8N_REVIEW_SYNC_WEBHOOK_URL` |
| 09 | `55590d85-299e-4b04-a24e-74e05e6fe52f` | Authenticated source integration. Sheets can call FastAPI directly. |
| 10 | `f0b38de2-1200-41f5-9228-ebd3ae8d94cc` | `N8N_ORDER_PROCESSING_WEBHOOK_URL`, configured replay batches |
| 11 | `9fe46c07-f045-4090-9f0c-3b94deae884c` | Authenticated checkpoint file integration |
| 13 | `a67d0827-88db-4e5f-bb40-ce09f1310b2b` | `N8N_TELEGRAM_DISPATCH_WEBHOOK_URL` |
| 14 | `autorax-customer-email-dispatch` | `N8N_CUSTOMER_EMAIL_WEBHOOK_URL`, one email per workflow start |
| 16 | `e88dabaf-ba0e-4e98-8f07-d918190646cf` | `N8N_CUSTOMER_AGENT_WEBHOOK_URL` |
| 17 | `7fc64512-62c9-4e35-b17d-04d24b6d9a94` | `N8N_OPERATOR_AGENT_WEBHOOK_URL` |
| 18 | `4d42ee39-41d8-4e7a-a7c3-48cd05fe2f1c` | `N8N_APPROVED_KNOWLEDGE_WEBHOOK_URL`, using the dedicated retrieval credential |

6. Enable only the required daily schedules after checking usage. The complete set is AX-04 at 07:00, AX-05 at 07:15, AX-08 at 07:30 and AX-15 at 08:00 Africa/Cairo. AX-07/10/12/13/14/19/20 have their polling nodes disabled. When configured, the running backend checks its durable notification queues every minute and skips empty queues. A database lease throttles each dispatch stream and the budget guard pauses starts when quota is unavailable. On Vercel, the authenticated daily recovery job checks the saved queues instead. The continuous worker is disabled. Manual drains must be counted separately. Reconcile uncertain email before retrying.

## 5. Install Google Sheets tracking

1. Use a tracking tab with the header in [shipment_checkpoints.csv](data/samples/shipment_checkpoints.csv). Format IDs and timestamp strings as plain text or use correctly typed spreadsheet dates. Use the same `external_id` only when replaying the exact same checkpoint. For a corrected observation, keep the old evidence and submit a new source ID and a later observation time. Stale and conflicting updates are rejected.
2. Put the [Apps Script](deploy/google-sheets-checkpoints.gs) in a standalone Apps Script project controlled by the integration owner. Keeping it standalone prevents ordinary spreadsheet editors from accessing the script and its credentials. Set the script properties `AUTORAX_API_ORIGIN`, `AUTORAX_CHECKPOINT_TOKEN` and `AUTORAX_CHECKPOINT_TAB`. The token must match the backend’s `CHECKPOINT_SOURCE_TOKEN`.
3. In the script project, install an **On edit** trigger for `onCheckpointEdit` from the intended spreadsheet. For a standalone script, use the editor to run a temporary one-time setup function with `ScriptApp.newTrigger('onCheckpointEdit').forSpreadsheet('<spreadsheet id>').onEdit().create()`. The owner must authorize spreadsheet and outbound requests. Test with a staff editor and grant only the project access Google requires for their trigger to run. Remove the temporary setup function after installation. [Google Apps Script installable triggers](https://developers.google.com/apps-script/guides/triggers/installable)
4. For API-written rows, use controlled AX-12 with the specific source tab or the adapter from a trusted editor in an isolated test sheet. `reconcileSelectedCheckpointRows` uses the active selection and requires a spreadsheet-bound context. Keep that project restricted if the scoped credential is stored there.
5. Test a new synthetic checkpoint against an existing tracked order. Repeat the same row to verify deduplication, then attempt a conflicting ID and an older scan. On the customer page, wait for the ordinary refresh and verify the timestamp and message correspond to the latest recorded checkpoint.

## 6. Demonstrate and submit

1. Record the website URL, backend health URL, provider-confirmed date and starting usage. Verify operator and customer sign-in in separate browser profiles. Share demo credentials privately.
2. In `/import`, upload the [sample order CSV](frontend/public/samples/operational_shipments.csv). Try a copy with a blank required feature and a duplicate reference, inspect the preview, fix the data, then save valid rows. Verify risk scoring and find the record in Orders. Refresh the dashboard and confirm the n8n counter is unaffected.
3. Where the imported order warrants it, review its incident evidence and Digital Twin estimates, then approve a planning recommendation with the authorized reviewer. Verify approval, handoff and any sandbox outcome separately.
4. Update a synthetic checkpoint through Sheets and verify operator and customer views. Drain AX-13 and AX-14 with designated recipients. Capture provider acceptance and the queue state. Verify customer AI evidence uses the signed-in order and that an unavailable model displays the tracking fallback.
5. Check the final counter, pending queue, failed workflows and trial expiry. Redeploy the backend and verify persistence. Share the confirmed URLs and the steps actually demonstrated.

Before expiry, export the n8n workflows and back up PostgreSQL and the n8n persistent volume. For self-hosting, use `deploy/compose.yaml` on a persistent server, keep the n8n encryption key stable, recreate provider credentials and Google OAuth callbacks, and update the production webhook URLs. Reconcile queued and uncertain jobs before re-enabling dispatch. Confirm application health, database access, queued work, failures, trial usage and reserve each day.

## Python AI and approved knowledge cutover

Configure the existing backend project's production settings with `QDRANT_URL` (HTTPS origin),
`QDRANT_API_KEY`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `LLM_MODEL`,
`EMBEDDING_MODEL=text-embedding-3-large` and initially `PYTHON_RAG_ENABLED=false`.
The two default collection names are `autorax_approved_customer` and `autorax_approved_operator`.
Keep the existing Supabase and recovery credentials. Keep credentials in Vercel, outside Git and front-end builds.

1. After deployment, check `/ready` and use an admin token on `GET /v1/knowledge/vector-health`.
   It checks availability and vector configuration in both collections and probes actual embedding dimensions.
   Confirm provider access and credits before further calls.
2. Upload clearly labeled synthetic policies through the existing document manager. Approve each active version
   through `PUT /v1/knowledge/documents/{doc_id}/approval` with its audience, version and approval reference.
   Drain up to four chunks per call with `POST /v1/knowledge/index/{audience}`. The existing authenticated
   recovery job can resume pending work. Existing legacy points stay intact and cannot authorize Python retrieval.
3. Use admin-only `POST /v1/knowledge/verify-python` with `audience`, `question` and
   `expected_document_id` to exercise retrieval and generation while the existing AI remains live.
   Check positive citations for both audiences and negative isolation, wrong-owner and revoked-document cases.
4. With the existing fallback available, change `PYTHON_RAG_ENABLED` only after controlled provider
   verification. Check customer sessions, operator investigation with incident and Twin evidence, Arabic and
   English responses, and the frontend preview. Roll back by disabling the flag and redeploying.
   Verify the n8n execution ledger before and after the checks. Keep AX-16 through AX-18 available for rollback
   until direct Python routing is verified. Frontend promotion requires separate approval.

PostgreSQL stores extracted hosted knowledge, approvals, per-chunk jobs and revocations. Qdrant stores
vectors with stable identifiers. Every matched point is reauthorized against the current PostgreSQL record.
The browser and n8n workflows use the same existing backend origin. Python AI and n8n trial usage are measured separately.
