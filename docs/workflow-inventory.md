# Workflow inventory

Local export topology, grouped by workflow. Arrows identify connections declared in the export. A workflow's runtime activation is specific to its n8n instance.

## WF-1 Replay pipeline

- Every 5 minutes (scheduleTrigger) → Use only in legacy replay mode
- Use only in legacy replay mode (code) → Record replay run started
- Record replay run started (httpRequest) → Run historical replay batch
- Run historical replay batch (httpRequest) → New high-risk alerts?
- New high-risk alerts? (if) → Start individual Telegram delivery, Record replay run succeeded
- Start individual Telegram delivery (httpRequest) → Record replay run succeeded
- Record replay run succeeded (httpRequest)

## WF-2 Error handler

- On workflow error (errorTrigger) → Log failure
- Log failure (httpRequest)

## WF-3 Event ingest

- Event webhook (webhook) → Ingest event
- Ingest event (httpRequest) → Respond
- Respond (respondToWebhook) → Record workflow run succeeded
- Record workflow run succeeded (httpRequest)

## WF-4 Knowledge ingestion and policy reindex

- Daily 02:00 (scheduleTrigger) → Reindex policy
- Reindex policy (httpRequest)
- Google Drive file created (googleDriveTrigger) → Log ingestion started, Download File
- Google Drive file updated (googleDriveTrigger) → Log ingestion started, Download File
- Log ingestion started (httpRequest)
- Download File (googleDrive) → Validate supported file and label
- Validate supported file and label (code) → Download and index document
- Download and index document (httpRequest) → Log ingestion success
- Log ingestion success (httpRequest)

## WF-5 Replay control

- Replay control (webhook) → Reset cursor
- Reset cursor (httpRequest) → Respond
- Respond (respondToWebhook) → Record workflow run succeeded
- Record workflow run succeeded (httpRequest)

## WF-6 Human approval

- Approval webhook (webhook) → Record decision
- Record decision (httpRequest) → Respond
- Respond (respondToWebhook) → Record workflow run succeeded
- Record workflow run succeeded (httpRequest)

## WF-7 Disruption recommendation

- Disruption scenario request (webhook) → Build explainable recommendation
- Build explainable recommendation (httpRequest) → Respond
- Respond (respondToWebhook) → Record workflow run succeeded
- Record workflow run succeeded (httpRequest)

## WF-8 HIGH-risk queue monitor

- Every 15 minutes (scheduleTrigger) → Fetch HIGH-risk queue
- Fetch HIGH-risk queue (httpRequest) → Summarize risk queue
- Summarize risk queue (code) → Record workflow run succeeded
- Record workflow run succeeded (httpRequest)

## WF-9 Daily monitoring snapshot

- Daily 06:00 (scheduleTrigger) → Fetch monitoring summary
- Fetch monitoring summary (httpRequest) → Record workflow run succeeded
- Record workflow run succeeded (httpRequest)

## WF-10 Outcome capture

- Outcome submission (webhook) → Record outcome
- Record outcome (httpRequest) → Respond
- Respond (respondToWebhook) → Record workflow run succeeded
- Record workflow run succeeded (httpRequest)

## WF-11 Approval backlog monitor

- Every 30 minutes (scheduleTrigger) → Escalate overdue reviews
- Escalate overdue reviews (httpRequest) → Measure approval backlog
- Measure approval backlog (httpRequest) → Record workflow run succeeded
- Record workflow run succeeded (httpRequest)

## WF-12 Automation health monitor

- Every 10 minutes (scheduleTrigger) → Fetch recent workflow runs
- Fetch recent workflow runs (httpRequest) → Summarize execution health
- Summarize execution health (code) → Record workflow run succeeded
- Record workflow run succeeded (httpRequest)

## AutoraX Daily Digest (Email)

- Daily 08:00 Africa/Cairo (scheduleTrigger) → Record digest run started
- Fetch automation impact (httpRequest) → Fetch order processing status
- Fetch order processing status (httpRequest) → Fetch recent order details
- Fetch knowledge health (httpRequest) → Fetch knowledge documents
- Fetch workflow activity (httpRequest) → Fetch strategy decisions
- Fetch strategy decisions (httpRequest) → Fetch all risk records
- Fetch all risk records (httpRequest) → Build daily digest
- Build daily digest (code) → Send daily digest (Gmail)
- Send daily digest (Gmail) (gmail) → Record digest run succeeded
- Record digest run started (httpRequest) → Fetch automation impact
- Record digest run succeeded (httpRequest)
- Fetch recent order details (httpRequest) → Fetch knowledge health
- Fetch knowledge documents (httpRequest) → Fetch workflow activity

## WF-14 Approved strategy planning handoff

- Approval follow-up webhook (webhook) → Prepare planning handoff
- Prepare planning handoff (code) → Record planning follow-up
- Record planning follow-up (httpRequest) → Respond with handoff status
- Respond with handoff status (respondToWebhook)

## WF-15 Website test-case follow-up

- Website order assessed (webhook) → Prepare order notification
- Prepare order notification (code) → Record order follow-up started
- Record order follow-up started (httpRequest) → HIGH delivery risk?
- HIGH delivery risk? (if) → Ensure one HIGH-risk notification exists, Record website follow-up outcome
- Ensure one HIGH-risk notification exists (httpRequest) → Eligible for immediate alert?
- Eligible for immediate alert? (if) → Wake Telegram delivery workflow, Record website follow-up outcome
- Wake Telegram delivery workflow (httpRequest) → Record website follow-up outcome
- Record website follow-up outcome (httpRequest)

## WF-16 Telegram connection test

- Run Telegram connection test manually (manualTrigger) → Send Telegram test message
- Send Telegram test message (telegram) → Record Telegram test succeeded
- Record Telegram test succeeded (httpRequest)

## WF-17 Persistent CSV order processing

- Process incoming orders (webhook) → Read CSV progress
- Check CSV every minute (scheduleTrigger) → Read CSV progress
- Read CSV progress (httpRequest) → Skip completed or active batches, Send Telegram failure alert
- Skip completed or active batches (code) → Record order processing started, Send Telegram failure alert
- Record order processing started (httpRequest) → Predict and recommend claimed batch, Send Telegram failure alert
- Predict and recommend claimed batch (httpRequest) → Record order-batch outcome, Record batch failure
- Record order-batch outcome (httpRequest) → Send Telegram failure alert
- Record batch failure (httpRequest) → Send Telegram failure alert
- Send Telegram failure alert (telegram) → Mark execution failed
- Mark execution failed (stopAndError)

## WF-18 HIGH-risk Telegram review alerts

- Check outstanding orders every minute (scheduleTrigger) → Record Telegram sweep started
- Immediate Telegram dispatch (webhook) → Record Telegram sweep started
- Record Telegram sweep started (httpRequest) → Queue new alerts and due reminders
- Queue new alerts and due reminders (httpRequest) → Record Telegram sweep outcome
- Record Telegram sweep outcome (httpRequest) → Fetch due order alerts
- Fetch due order alerts (httpRequest) → Create one item per order alert
- Create one item per order alert (code) → Loop through due order alerts
- Loop through due order alerts (splitInBatches) → Record Telegram delivery finished, Respect Telegram send pace
- Respect Telegram send pace (wait) → Recheck review status and claim alert
- Recheck review status and claim alert (httpRequest) → Order still needs review?
- Order still needs review? (if) → Send individual Telegram alert, Loop through due order alerts
- Send individual Telegram alert (telegram) → Record provider-confirmed delivery, Keep failed delivery queued
- Record provider-confirmed delivery (httpRequest) → Loop through due order alerts
- Keep failed delivery queued (httpRequest) → Loop through due order alerts
- Record Telegram delivery finished (httpRequest)

## WF-19 Results archive

- Daily at 00:10 (scheduleTrigger) → Save complete results archive
- Save results now (manualTrigger) → Save complete results archive
- Save complete results archive (httpRequest) → Record archive saved
- Record archive saved (httpRequest)

## WF-20 Review Decisions & Operational RAG Sync

- Finalized review saved (webhook) → Read synchronization scope
- Reconcile every 15 minutes (scheduleTrigger) → Read synchronization scope
- Backfill existing reviews (manualTrigger) → Read synchronization scope
- Read synchronization scope (code) → Synchronize authoritative review data, Send Telegram failure alert
- Synchronize authoritative review data (httpRequest) → More records to backfill?, Send Telegram failure alert
- More records to backfill? (if) → Synchronize authoritative review data, Send Telegram failure alert
- Send Telegram failure alert (telegram) → Mark execution failed
- Mark execution failed (stopAndError)

## WF-21 Sandbox fulfillment reconciliation

- Run sandbox reconciliation (manualTrigger) → Release due sandbox retries
- Every minute (scheduleTrigger) → Release due sandbox retries
- Release due sandbox retries (httpRequest) → Read queued sandbox interventions
- Read queued sandbox interventions (httpRequest) → Acknowledge sandbox intervention
- Acknowledge sandbox intervention (httpRequest)

## RAG_autorax

- Google Drive Trigger (googleDriveTrigger) → Download file, Log ingestion started
- Download file (googleDrive) → Validate and classify document
- Qdrant Vector Store (vectorStoreQdrant) → Remove superseded Qdrant versions
- Embeddings OpenAI (embeddingsOpenAi) → Qdrant Vector Store, Qdrant Vector Store1
- Default Data Loader (documentDefaultDataLoader) → Qdrant Vector Store
- Webhook (webhook) → AI Agent
- AI Agent (agent) → Respond to Webhook
- OpenAI Chat Model (lmChatOpenAi) → AI Agent, Authorized Knowledge Agent
- Qdrant Vector Store1 (vectorStoreQdrant) → AI Agent, Authorized Knowledge Agent
- Respond to Webhook (respondToWebhook)
- Google Drive file created (googleDriveTrigger) → Download file, Log ingestion started
- Validate and classify document (code) → Qdrant Vector Store, Sync AutoraX Knowledge API
- Sync AutoraX Knowledge API (httpRequest) → Wait for vector store and API sync
- Remove superseded Qdrant versions (httpRequest) → Wait for vector store and API sync
- Log ingestion started (httpRequest)
- Log ingestion success (httpRequest)
- Wait for vector store and API sync (merge) → Log ingestion success
- Authorized Knowledge Webhook (webhook) → Authorized Knowledge Agent
- Authorized Knowledge Agent (agent) → Respond to Webhook
- Lookup finalized operational reviews (httpRequestTool) → Authorized Knowledge Agent
