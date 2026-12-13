# Deploy AutoraX

## Current deployment handoff

| Action | Status |
|---|---|
| Competition fallback | Existing public site preserved. Verify through [public readiness](https://project-574fr.vercel.app/ready). |
| Vercel release preview | The build for `0e012e6` showed Ready but its homepage returned 404. The repository root now declares the frontend build and output. The production alias still serves the competition demo. [Release preview alias](https://project-574fr-git-codex-autorax-submission-autorax.vercel.app/) |
| Render | The authenticated workspace had no services. The form for a new Free Python service was prepared with the release branch, commands and name `autorax-backend`. Deployment still needs the secret configuration and creation below. |
| Supabase | Located the existing `autorax-demo` organization's project `ioafgkwacsoyrrycbsmi`. Its session-pooler database password requires private entry before deployment. [Project](https://supabase.com/dashboard/project/ioafgkwacsoyrrycbsmi) |
| n8n Cloud | The identified workspace requires sign-in. After signing in, record exact usage and expiry, then bind credentials and test all enabled workflows. [n8n workspace](https://farry21.app.n8n.cloud/) · [20-workflow matrix](docs/workflow-production-matrix.md) |
| Hosted verification | Work through the live checks in section 6 after the service is available. CSV staging, Excel order import, and live provider tests remain open. |

Local release checks passed 181 backend tests and nine browser tests using the same benchmark and competition fixtures as the previous release. Seven legacy workflow tests were skipped. See the workflow matrix for the difference between replaced topology checks and missing live evidence.

Use the existing GitHub repository, Render service, Vercel project and Supabase database if they are already assigned to AutoraX. Complete the security and readiness checks before sharing a public URL.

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

## 2. Back up Supabase and rotate credentials

1. In the Supabase dashboard, open project ioafgkwacsoyrrycbsmi in the autorax-demo organization. Verify the target database before migration. Save a backup before migration.
2. Choose **Connect → Session pooler** for Render’s persistent IPv4-capable connection. Copy the URI into Render’s secret `DATABASE_URL`. Use `postgresql+psycopg://` or `postgresql://`, the pooler username from Supabase, and `?sslmode=require`. Percent-encode any special characters in the database password. [Supabase connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)
3. Using a permitted PostgreSQL client and the libpq connection URI privately, create a backup with `pg_dump --format=custom --file=autorax-before-release.dump "$env:AUTORAX_PG_URI"` and inspect it with `pg_restore --list autorax-before-release.dump`. Restore first to a separate empty database using `pg_restore --exit-on-error --no-owner --no-privileges --dbname="$env:AUTORAX_RESTORE_URI" autorax-before-release.dump` and verify the restored records before any production recovery.
4. Rotate the previously exposed admin token. Use distinct random secrets of at least 32 characters for `ADMIN_TOKEN`, `CHECKPOINT_SOURCE_TOKEN`, `N8N_WEBHOOK_TOKEN`, and `N8N_AGENT_SECRET`. Use a separate `BATCH_OPERATOR_TOKEN` for AX-10 operators. Put these in secret settings.
5. Startup runs migrations in order. To migrate explicitly from a trusted shell, set `DATABASE_URL` to the verified target and run `python -m app.migrate upgrade` then `python -m app.migrate status` from `backend`. Expect the current sequence through `026`. Retain the backup and avoid reset or schema replacement.

## 3. Connect GitHub, Render and Vercel

1. Review `git status --short`, `git diff --check`, and `git diff --cached --name-only`. Use a release branch with the public repository’s existing history. Confirm the branch includes the backend, frontend, artifacts, synthetic sample data, migrations, and `n8n/trial/workflows`. Keep real environment files, access tokens, raw customer data and diagnostic captures out of Git. Push and merge through the normal GitHub review flow. [AutoraX on GitHub](https://github.com/Fara7wa7eed/AutoraX)
2. On Render, use the existing AutoraX web service or connect the repository as a free Python web service. Leave **Root Directory** empty so the app sees artifacts, migration and data folders. Build with `pip install -r backend/requirements.txt`. Start with `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Use `/ready` for the health check. Apply environment settings from `render.yaml`; set `PUBLIC_WEB_URL` and `CORS_ORIGINS` to the actual HTTPS frontend origin once known. Keep `AUTORAX_MODE=standard` and `REQUIRE_PRODUCTION_CONFIG=true`. A successful service responds to `/ready` with PostgreSQL and a loadable model. Inspect Render for out-of-memory exits and record observed memory. Free services sleep after idle periods and use ephemeral disks. [Render free-service limits](https://render.com/docs/free)
3. On Vercel, select **Root Directory** `frontend`, **Framework** Vite, **Install** `npm ci`, **Build** `npm run build` and **Output** `dist`. Set the public build variable `VITE_API_BASE` to the real HTTPS Render origin, with no path. Redeploy. Set Render’s CORS list to the exact Vercel origins you intend to use. The bundled rewrite supports direct navigation. Change Preview environment settings first, using the verified Render HTTPS URL in `VITE_API_BASE`. Compare the commit in Render `/ready` with the final GitHub commit, and keep the production alias on the fallback demo until the preview passes section 6. Verify `/welcome`, `/operator`, `/import` and `/track` and check the network panel for successful requests to Render. [Vite deployment on Vercel](https://vercel.com/docs/frameworks/frontend/vite)
4. Create a named operator using `POST /v1/workspace/operators` with `X-Admin-Token` and JSON `{"login":"submission.operator","password":"<private value>"}`. Sign in with those credentials. The most recent login replaces the previous session, and logout revokes it. For a customer, as admin create a username and password at `POST /v1/dispatch/customers` with `{"login":"submission.customer","password":"<private value>"}`; create a tracking record in Dispatch, then assign it with `PUT /v1/dispatch/customers/{customer_id}/orders`, body `{"event_ids":["<event id>"]}`. Both provisioning calls require the admin header and should run from a private client. Provision an active reviewer from `POST /v1/recovery/reviewers`, with `reviewer_id`, `region`, `role` and `available`. Give the returned reviewer token only to its intended reviewer.
5. Create synthetic-only demonstration data. Verify a customer sees only the assigned orders. Restart or redeploy Render and sign in again. Compare the same saved event ID, prediction, tracking history, customer ownership and pending notifications before and after restart.

## 4. Configure n8n Cloud

1. Read the actual Cloud execution counter and trial expiry before publication. Record used runs across operations, test/demo and emergency categories. Use the protected snapshot endpoint from a private admin client:

```http
PUT /v1/automation/trial-budget
X-Admin-Token: <private rotated admin token>
Content-Type: application/json

{"expires_at":"<provider expiry as timezone-aware ISO 8601>","operations":0,"testing":0,"emergency":0,"scheduled_remaining":56,"reconciled_reservations":0}
```

Use the workspace values in place of the example counts. Set `scheduled_remaining` to the number of future starts for the schedules you actually plan to publish. Reconcile only reservations you can tie to observed activity or establish were unused. The Automation page distinguishes the last reported Cloud counter from backend reservations. [n8n trial limits](https://docs.n8n.io/deploy/use-n8n-cloud/start-your-free-trial.md)

2. From the repository root, use `python n8n/trial/configure_urls.py https://YOUR-ACTUAL-RENDER-ORIGIN` and import only the configured exports under `n8n/trial/configured`. Back up superseded workflows and deactivate conflicting triggers. Rebind **AutoraX Backend Admin Header** (`X-Admin-Token`), **AutoraX Inbound Webhook Header** (`X-AutoraX-Webhook-Token`), and **AutoraX Approved Retrieval Header** (`X-AutoraX-Agent`, value `N8N_AGENT_SECRET`, restricted to AX-18). AX-03 also requires a backend-issued individual reviewer token on each request. Keep secret values in n8n credentials.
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

6. Enable only the required daily schedules after checking usage. The complete set is AX-04 at 07:00, AX-05 at 07:15, AX-08 at 07:30 and AX-15 at 08:00 Africa/Cairo. AX-07/10/12/13/14/19/20 have their polling nodes disabled. When configured, the running backend checks its durable notification queues every minute and skips empty queues. A database lease throttles each dispatch stream and the budget guard pauses starts when quota is unavailable. A sleeping service resumes these checks when it wakes. Manual drains must be counted separately. Reconcile uncertain email before retrying.

## 5. Install Google Sheets tracking

1. Use a tracking tab with the header in [shipment_checkpoints.csv](data/samples/shipment_checkpoints.csv). Format IDs and timestamp strings as plain text or use correctly typed spreadsheet dates. Use the same `external_id` only when replaying the exact same checkpoint. For a corrected observation, keep the old evidence and submit a new source ID and a later observation time. Stale and conflicting updates are rejected.
2. Put the [Apps Script](deploy/google-sheets-checkpoints.gs) in a standalone Apps Script project controlled by the integration owner. Keeping it standalone prevents ordinary spreadsheet editors from accessing the script and its credentials. Set the script properties `AUTORAX_API_ORIGIN`, `AUTORAX_CHECKPOINT_TOKEN` and `AUTORAX_CHECKPOINT_TAB`. The token must match Render’s `CHECKPOINT_SOURCE_TOKEN`.
3. In the script project, install an **On edit** trigger for `onCheckpointEdit` from the intended spreadsheet. For a standalone script, use the editor to run a temporary one-time setup function with `ScriptApp.newTrigger('onCheckpointEdit').forSpreadsheet('<spreadsheet id>').onEdit().create()`. The owner must authorize spreadsheet and outbound requests. Test with a staff editor and grant only the project access Google requires for their trigger to run. Remove the temporary setup function after installation. [Google Apps Script installable triggers](https://developers.google.com/apps-script/guides/triggers/installable)
4. For API-written rows, use controlled AX-12 with the specific source tab or the adapter from a trusted editor in an isolated test sheet. `reconcileSelectedCheckpointRows` uses the active selection and requires a spreadsheet-bound context. Keep that project restricted if the scoped credential is stored there.
5. Test a new synthetic checkpoint against an existing tracked order. Repeat the same row to verify deduplication, then attempt a conflicting ID and an older scan. On the customer page, wait for the ordinary refresh and verify the timestamp and message correspond to the latest recorded checkpoint.

## 6. Demonstrate and submit

1. Record the website URL, backend health URL, provider-confirmed date and starting usage. Verify operator and customer sign-in in separate browser profiles. Share demo credentials privately.
2. In `/import`, upload the [sample order CSV](frontend/public/samples/operational_shipments.csv). Try a copy with a blank required feature and a duplicate reference, inspect the preview, fix the data, then save valid rows. Verify risk scoring and find the record in Orders. Refresh the dashboard and confirm the n8n counter is unaffected.
3. Where the imported order warrants it, review its incident evidence and Digital Twin estimates, then approve a planning recommendation with the authorized reviewer. Verify approval, handoff and any sandbox outcome separately.
4. Update a synthetic checkpoint through Sheets and verify operator and customer views. Drain AX-13 and AX-14 with designated recipients. Capture provider acceptance and the queue state. Verify customer AI evidence uses the signed-in order and that an unavailable model displays the tracking fallback.
5. Check the final counter, pending queue, failed workflows and trial expiry. Restart Render and verify persistence. Share the confirmed URLs and the steps actually demonstrated.

Before expiry, export the n8n workflows and back up PostgreSQL and the n8n persistent volume. For self-hosting, use `deploy/compose.yaml` on a persistent server, keep the n8n encryption key stable, recreate provider credentials and Google OAuth callbacks, and update the production webhook URLs. Reconcile queued and uncertain jobs before re-enabling dispatch. Confirm application health, database access, queued work, failures, trial usage and reserve each day.
