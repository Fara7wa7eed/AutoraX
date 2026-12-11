# Finalized reviews in the AutoraX Knowledge assistant

AutoraX saves each human decision in `action_reviews` and updates the recommendation in the same database transaction.
After a successful save, it notifies WF-20 in the background. WF-20 reconciles the operational knowledge table, keyed by
event ID. The manual backfill recovers missed requests and processes 200 records per request until
the backlog clears. Changed decisions, status changes and new outcomes are picked up automatically. A recommendation
returned to pending is removed from the synchronized store.

The authorized n8n chatbot has the existing Qdrant policy tool and one read-only HTTP tool for operational reviews.
Exact order lookups and aggregates query the current database state, so no stale synchronized copy can override a
decision. For explanations, the agent interprets retrieved review reasons and recommendations in the requested cohort.
The operational implementation does not create a separate vector index. CSV replay rows use their recorded provenance.
New orders can include supplier and order identity in the optional top-level `order_metadata` object. Missing supplier and order identities remain missing. A workflow status or recorded test outcome is not proof of fulfillment.

## Install and activate

1. Start the updated AutoraX backend so migration 012 runs. Set a unique, non-default `ADMIN_TOKEN` in
   `backend/.env`; only authorized administrators should receive it. Restart the tunnel gateway after changing
   this setting, so it forwards the same token to the backend as before. Keep the local gateway bound to loopback.
2. Import `../workflows/WF-20.json` into n8n. Replace `https://autorax.example.invalid` on the HTTP Request node
   with the authenticated AutoraX gateway URL and select the existing gateway Header Auth credential. Configure
   the finalized-review webhook with Header Auth and assign WF-2 as its error handler if WF-2 is installed.
3. Import the updated `../workflows/RAG_autorax.json` as a draft or update a copy of the existing workflow.
   Bind its existing OpenAI, Qdrant and Google Drive credentials. For **Lookup finalized operational reviews**,
   set the same authenticated gateway URL and credential. For **Authorized Knowledge Webhook**, select a
   Header Auth credential with name `X-Admin-Token`. Disable the old copy before publishing the replacement if
   both use the same `ChatBot` production path. Preserve the approved Drive folder and Qdrant collection.
4. Configure these values on the AutoraX backend and restart it:

   ```dotenv
   N8N_REVIEW_SYNC_WEBHOOK_URL=https://your-workspace.app.n8n.cloud/webhook/autorax-operational-review-sync
   N8N_OPERATIONAL_CHAT_WEBHOOK_URL=https://your-workspace.app.n8n.cloud/webhook/AutoraXOperations
   N8N_OPERATIONAL_TOKEN_FILE=../tmp/cloud-tunnel/gateway-token.txt
   ```

   Copy the actual production URLs from the Webhook nodes because n8n can assign a different path on import.
   Both new webhooks must accept the token contained in that file, which can be the existing n8n gateway
   token for this trusted pair of services. Never commit the token. Keep the existing
   `N8N_KNOWLEDGE_WEBHOOK_URL` pointing to the general `ChatBot` webhook. In Docker, pass the same variables to
   the backend container and mount the credential file read-only at the configured absolute path.
5. In WF-20, use **Backfill existing reviews** once. Compare approved and rejected totals to the dashboard,
   then run it again to confirm no duplicate records are created. Publish it for review-triggered sync. Leave the optional schedule disabled to avoid recurring cloud executions.
   In Knowledge, expand **Operational review access** and enter the AutoraX administrator
   token. The token stays in page memory for the current visit.

## Examples for verification

- `What happened to order ORD-1025?` → An exact lookup returns the latest human decision and separately
  lists recorded processing status and outcomes. An existing pending order returns “This order does not have
  a finalized human review decision yet.”
- `هل تمت الموافقة على الطلب ORD-1025؟` → The authenticated agent answers in Arabic using the same lookup.
- `What percentage of reviewed orders from supplier s-1 were rejected?` → The tool returns the finalized
  denominator and rejection rate. If the name matches multiple supplier identities, it asks for an ID.
- `Who can approve a faster shipping method?` → The agent uses the existing policy document tool.

Do not publish the new operational branch until you have tested both access modes with an isolated order.

## Files changed

- Backend: `app/models.py`, `app/config.py`, `app/main.py`, `app/schemas.py`, `app/events_service.py`, `app/review_sync.py`, `app/cloud_gateway.py`,
  and `app/routers/events.py`, `outcomes.py`, `rag.py` and `operational_reviews.py` under `backend/`.
- Database: `database/migrations/012_operational_reviews.py` and `database/migrations/009_operational_input_class.py`.
- Website: `frontend/src/pages/Knowledge.tsx`.
- n8n: `n8n/build_workflows.py`, `n8n/workflows/WF-20.json`, `n8n/workflows/RAG_autorax.json`.
- Deployment: `deploy/compose.yaml` and this guide.
- Tests: `backend/tests/conftest.py`, `backend/tests/test_migrations.py`, and `backend/tests/test_operational_reviews.py`.
