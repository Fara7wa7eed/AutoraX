# AutoraX workflow guide

This inventory describes the exported workflow graphs. Live activation and credentials are instance settings.

## RAG_autorax

Export: `RAG_autorax.json`

| Node | Type and version | Operation or next node |
|---|---|---|
| Google Drive Trigger | googleDriveTrigger v1 | Download file, Log ingestion started |
| Download file | googleDrive v3 | Validate and classify document |
| Qdrant Vector Store | vectorStoreQdrant v1.3 | Remove superseded Qdrant versions |
| Embeddings OpenAI | embeddingsOpenAi v1.2 | Qdrant Vector Store, Qdrant Vector Store1 |
| Default Data Loader | documentDefaultDataLoader v1.1 | Qdrant Vector Store |
| Webhook | webhook v2.2 | ChatBot · AI Agent |
| AI Agent | agent v3.1 | Respond to Webhook |
| OpenAI Chat Model | lmChatOpenAi v1.3 | AI Agent, Authorized Knowledge Agent |
| Qdrant Vector Store1 | vectorStoreQdrant v1.3 | AI Agent, Authorized Knowledge Agent |
| Respond to Webhook | respondToWebhook v1.5 |  |
| Google Drive file created | googleDriveTrigger v1 | Download file, Log ingestion started |
| Validate and classify document | code v2 | Qdrant Vector Store, Sync AutoraX Knowledge API |
| Sync AutoraX Knowledge API | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/knowledge/documents/upload · Wait for vector store and API sync |
| Remove superseded Qdrant versions | httpRequest v4.2 | ={{ $env.QDRANT_URL }}/collections/Autorax/points/delete?wait=true · Wait for vector store and API sync |
| Log ingestion started | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |
| Log ingestion success | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |
| Wait for vector store and API sync | merge v3 | Log ingestion success |
| Authorized Knowledge Webhook | webhook v2.2 | AutoraXOperations · Authorized Knowledge Agent |
| Authorized Knowledge Agent | agent v3.1 | Respond to Webhook |
| Lookup finalized operational reviews | httpRequestTool v4.2 | https://autorax.example.invalid/v1/operational-reviews/lookup · Authorized Knowledge Agent |

## WF-1 Replay pipeline

Export: `WF-1.json`

Five-minute historical replay only. It queues individual HIGH-risk notices and wakes WF-18; every order remains pending until Telegram confirms its message.

| Node | Type and version | Operation or next node |
|---|---|---|
| Every 5 minutes | scheduleTrigger v1.2 | {"interval": [{"field": "minutes", "minutesInterval": 5}]} · Use only in legacy replay mode |
| Use only in legacy replay mode | code v2 | Record replay run started |
| Record replay run started | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} · Run historical replay batch |
| Run historical replay batch | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/pipeline/run-batch · New high-risk alerts? |
| New high-risk alerts? | if v2 | Start individual Telegram delivery, Record replay run succeeded |
| Start individual Telegram delivery | httpRequest v4.2 | ={{ $env.AUTORAX_TELEGRAM_DISPATCH_WEBHOOK_URL }} · Record replay run succeeded |
| Record replay run succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-10 Outcome capture

Export: `WF-10.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Outcome submission | webhook v2 | autorax-outcome · Record outcome |
| Record outcome | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/outcomes · Respond |
| Respond | respondToWebhook v1.1 | Record workflow run succeeded |
| Record workflow run succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-11 Approval backlog monitor

Export: `WF-11.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Every 30 minutes | scheduleTrigger v1.2 | {"interval": [{"field": "minutes", "minutesInterval": 30}]} · Escalate overdue reviews |
| Escalate overdue reviews | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/recovery/sweep · Measure approval backlog |
| Measure approval backlog | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/approval-backlog · Record workflow run succeeded |
| Record workflow run succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-12 Automation health monitor

Export: `WF-12.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Every 10 minutes | scheduleTrigger v1.2 | {"interval": [{"field": "minutes", "minutesInterval": 10}]} · Fetch recent workflow runs |
| Fetch recent workflow runs | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows · Summarize execution health |
| Summarize execution health | code v2 | Record workflow run succeeded |
| Record workflow run succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## AutoraX Daily Digest (Email)

Export: `WF-13-daily-digest-email.json`

Daily 08:00 Africa/Cairo manager briefing. Recipient is configurable through AUTORAX_DAILY_DIGEST_TO; adjust the schedule trigger hour/minute in n8n to change send time. Reporting window is configurable through AUTORAX_DAILY_DIGEST_DAYS. Uses persisted AutoraX records; the risk queue is paginated until exhausted. Report sends when no new orders exist. Approvals are not shipment execution.

| Node | Type and version | Operation or next node |
|---|---|---|
| Daily 08:00 Africa/Cairo | scheduleTrigger v1.2 | {"interval": [{"field": "days", "triggerAtHour": 8, "triggerAtMinute": 0}]} · Record digest run started |
| Fetch automation impact | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/automation/impact?days={{ Number($env.AUTORAX_DAILY_DIGEST_DAYS \|\| 1) }} · Fetch order processing status |
| Fetch order processing status | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/order-processing/status · Fetch recent order details |
| Fetch knowledge health | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/knowledge/health · Fetch knowledge documents |
| Fetch workflow activity | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows?limit=500 · Fetch strategy decisions |
| Fetch strategy decisions | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/recommendations?status=pending_review&limit=500 · Fetch all risk records |
| Fetch all risk records | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/risk-queue?limit=500&offset=0 · Fetch shipment changes |
| Build daily digest | code v2 | Send daily digest (Gmail) |
| Send daily digest (Gmail) | gmail v2.1 | Record digest run succeeded |
| Record digest run started | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} · Fetch automation impact |
| Record digest run succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |
| Fetch recent order details | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/events?limit=500&offset=0 · Fetch knowledge health |
| Fetch knowledge documents | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/knowledge/documents · Fetch workflow activity |
| Fetch shipment changes | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/dispatch/changes · Build daily digest |

## WF-14 Approved strategy planning handoff

Export: `WF-14.json`

Approval-triggered planning handoff only. No shipment, inventory, supplier, or carrier system is changed.

| Node | Type and version | Operation or next node |
|---|---|---|
| Approval follow-up webhook | webhook v2 | autorax-approved-planning-followup · Prepare planning handoff |
| Prepare planning handoff | code v2 | Record planning follow-up |
| Record planning follow-up | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/{{ $json.execution_id }} · Respond with handoff status |
| Respond with handoff status | respondToWebhook v1.1 |  |

## WF-15 Website test-case follow-up

Export: `WF-15.json`

Website order callback queues an idempotent HIGH-risk Telegram notice and wakes WF-18. It never sends directly or executes shipment changes.

| Node | Type and version | Operation or next node |
|---|---|---|
| Website order assessed | webhook v2 | autorax-operational-submission · Prepare order notification |
| Prepare order notification | code v2 | Record order follow-up started |
| Record order follow-up started | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} · HIGH delivery risk? |
| HIGH delivery risk? | if v2 | Ensure one HIGH-risk notification exists, Record website follow-up outcome |
| Ensure one HIGH-risk notification exists | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/alerts/telegram/queue · Eligible for immediate alert? |
| Eligible for immediate alert? | if v2 | Wake Telegram delivery workflow, Record website follow-up outcome |
| Wake Telegram delivery workflow | httpRequest v4.2 | ={{ $env.AUTORAX_TELEGRAM_DISPATCH_WEBHOOK_URL }} · Record website follow-up outcome |
| Record website follow-up outcome | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-16 Telegram connection test

Export: `WF-16.json`

Manual one-message connectivity check. It has no schedule and is inactive until explicitly run or activated.

| Node | Type and version | Operation or next node |
|---|---|---|
| Run Telegram connection test manually | manualTrigger v1 | Send Telegram test message |
| Send Telegram test message | telegram v1.2 | Record Telegram test succeeded |
| Record Telegram test succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-17 Persistent CSV order processing

Export: `WF-17.json`

The webhook runs one batch on demand. The optional schedule is disabled by default. The API owns the saved cursor and CSV reads. WF-18 picks up queued alerts.

| Node | Type and version | Operation or next node |
|---|---|---|
| Process incoming orders | webhook v2 | autorax-process-orders · Read CSV progress |
| Check CSV every minute | scheduleTrigger v1.2 | {"interval": [{"field": "minutes", "minutesInterval": 1}]} · Read CSV progress |
| Read CSV progress | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/order-processing/status · Skip completed or active batches, Send Telegram failure alert |
| Skip completed or active batches | code v2 | Record order processing started, Send Telegram failure alert |
| Record order processing started | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} · Predict and recommend claimed batch, Send Telegram failure alert |
| Predict and recommend claimed batch | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/pipeline/run-batch · Record order-batch outcome, Record batch failure |
| Record order-batch outcome | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} · Send Telegram failure alert |
| Record batch failure | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} · Send Telegram failure alert |
| Send Telegram failure alert | telegram v1.2 | Mark execution failed |
| Mark execution failed | stopAndError v1 |  |

## WF-18 HIGH-risk Telegram review alerts

Export: `WF-18.json`

Every eligible HIGH-risk order is sent as an individual Telegram message. The one-minute sweep creates unreviewed reminders using TELEGRAM_REMINDER_INTERVAL_HOURS; claim checks the latest review immediately before sending. Pending alerts retry indefinitely with backoff and provider Retry-After. No daily cap.

| Node | Type and version | Operation or next node |
|---|---|---|
| Check outstanding orders every minute | scheduleTrigger v1.2 | {"interval": [{"field": "minutes", "minutesInterval": 1}]} · Record Telegram sweep started |
| Immediate Telegram dispatch | webhook v2 | autorax-telegram-dispatch · Record Telegram sweep started |
| Record Telegram sweep started | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} · Queue new alerts and due reminders |
| Queue new alerts and due reminders | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/alerts/telegram/sweep · Record Telegram sweep outcome |
| Record Telegram sweep outcome | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} · Fetch due order alerts |
| Fetch due order alerts | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/alerts/telegram/due · Create one item per order alert |
| Create one item per order alert | code v2 | Loop through due order alerts |
| Loop through due order alerts | splitInBatches v3 | Record Telegram delivery finished, Respect Telegram send pace |
| Respect Telegram send pace | wait v1.1 | Recheck review status and claim alert |
| Recheck review status and claim alert | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/alerts/{{ $json.alert_id }}/telegram/claim · Order still needs review? |
| Order still needs review? | if v2 | Send individual Telegram alert, Loop through due order alerts |
| Send individual Telegram alert | telegram v1.2 | Record provider-confirmed delivery, Keep failed delivery queued |
| Record provider-confirmed delivery | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/alerts/{{ $("Recheck review status and claim alert").item.json.alert_id }}/telegram/confirmed · Loop through due order alerts |
| Keep failed delivery queued | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/alerts/{{ $("Recheck review status and claim alert").item.json.alert_id }}/telegram/failed · Loop through due order alerts |
| Record Telegram delivery finished | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-19 Results archive

Export: `WF-19.json`

Saves all AutoraX database records to an administrator-only local ZIP. Runs daily or manually.

| Node | Type and version | Operation or next node |
|---|---|---|
| Daily at 00:10 | scheduleTrigger v1.2 | {"interval": [{"field": "days", "triggerAtHour": 0, "triggerAtMinute": 10}]} · Save complete results archive |
| Save results now | manualTrigger v1 | Save complete results archive |
| Save complete results archive | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/results/archives · Record archive saved |
| Record archive saved | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-2 Error handler

Export: `WF-2.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| On workflow error | errorTrigger v1 | Log failure |
| Log failure | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $json.execution.id }} |

## WF-20 Review Decisions & Operational RAG Sync

Export: `WF-20.json`

Bind Header Auth to the webhook and HTTP node. Backfill/reconciliation includes only finalized database records.

| Node | Type and version | Operation or next node |
|---|---|---|
| Finalized review saved | webhook v2 | autorax-operational-review-sync · Read synchronization scope |
| Reconcile every 15 minutes | scheduleTrigger v1.2 | {"interval": [{"field": "minutes", "minutesInterval": 15}]} · Read synchronization scope |
| Backfill existing reviews | manualTrigger v1 | Read synchronization scope |
| Read synchronization scope | code v2 | Synchronize authoritative review data, Send Telegram failure alert |
| Synchronize authoritative review data | httpRequest v4.2 | https://autorax.example.invalid/v1/operational-reviews/sync · More records to backfill?, Send Telegram failure alert |
| More records to backfill? | if v2.2 | Synchronize authoritative review data, Send Telegram failure alert |
| Send Telegram failure alert | telegram v1.2 | Mark execution failed |
| Mark execution failed | stopAndError v1 |  |

## WF-21 Sandbox fulfillment reconciliation

Export: `WF-21.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Run sandbox reconciliation | manualTrigger v1 | Release due sandbox retries |
| Every minute | scheduleTrigger v1.2 | {"interval": [{"field": "minutes", "minutesInterval": 1}]} · Release due sandbox retries |
| Release due sandbox retries | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/recovery/retry-due · Read queued sandbox interventions |
| Read queued sandbox interventions | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/recovery/sandbox-pending · Acknowledge sandbox intervention |
| Acknowledge sandbox intervention | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/recovery/handoffs/{{ $json.intervention_id }}/sandbox-ack |

## WF-22 Shared fulfillment exposure

Export: `WF-22.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Inspect shared exposure | manualTrigger v1 | Read open exposure groups |
| Every fifteen minutes | scheduleTrigger v1.2 | {"interval": [{"field": "minutes", "minutesInterval": 15}]} · Read open exposure groups |
| Read open exposure groups | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/recovery/exposure-groups · Record workflow run succeeded |
| Record workflow run succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-23 Customer delivery updates

Export: `WF-23.json`

Connect Gmail. Send only once per lease. Reconcile unknown provider acceptance before retrying. Local preview never releases mail.

| Node | Type and version | Operation or next node |
|---|---|---|
| Check customer outbox | manualTrigger v1 | Reserve next update |
| Every minute | scheduleTrigger v1.2 | {"interval": [{"field": "minutes", "minutesInterval": 1}]} · Reserve next update |
| Reserve next update | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/dispatch/mail/claim · Email customer |
| Email customer | gmail v2.1 | Record provider acceptance, Quarantine uncertain email |
| Record provider acceptance | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/dispatch/mail/{{ $('Reserve next update').first().json.id }}/confirm |
| Quarantine uncertain email | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/dispatch/mail/{{ $('Reserve next update').first().json.id }}/uncertain |

## WF-24 Customer order agent

Export: `WF-24.json`

Bind Header Auth and OpenAI credentials. Read-only, short-lived order scope.

| Node | Type and version | Operation or next node |
|---|---|---|
| Authenticated agent request | webhook v2 | autorax-agent-customer · Customer order agent |
| Customer order agent | agent v2.2 |  |
| OpenAI chat model | lmChatOpenAi v1.2 | Customer order agent |
| Read authorized order evidence | httpRequestTool v4.2 | ={{ $env.AUTORAX_API }}/v1/agent-tools/customer · Customer order agent |
| Search published customer policy | httpRequestTool v4.2 | ={{ $env.AUTORAX_API }}/v1/agent-tools/customer/policy · Customer order agent |

## WF-25 Order investigation agent

Export: `WF-25.json`

Bind Header Auth and OpenAI credentials. Read-only, short-lived order scope.

| Node | Type and version | Operation or next node |
|---|---|---|
| Authenticated agent request | webhook v2 | autorax-agent-operator · Order investigation agent |
| Order investigation agent | agent v2.2 |  |
| OpenAI chat model | lmChatOpenAi v1.2 | Order investigation agent |
| Read authorized order evidence | httpRequestTool v4.2 | ={{ $env.AUTORAX_API }}/v1/agent-tools/operator · Order investigation agent |
| Search local reference policy | httpRequestTool v4.2 | ={{ $env.AUTORAX_API }}/v1/agent-tools/operator/policy · Order investigation agent |
| Compare Digital Twin simulations | httpRequestTool v4.2 | ={{ $env.AUTORAX_API }}/v1/agent-tools/operator/twin · Order investigation agent |

## WF-26 Source checkpoint synchronization

Export: `WF-26.json`

Bind a dedicated Header Auth credential. Trust only registered adapter senders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Authenticated source checkpoint | webhook v2 | autorax-source-checkpoint · Apply source checkpoint |
| Apply source checkpoint | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/dispatch/source-movements |

## WF-27 Scheduled sandbox source synchronization

Export: `WF-27.json`

Synthetic only. Polls the independent loopback adapter for one released checkpoint on a dedicated sandbox order.

| Node | Type and version | Operation or next node |
|---|---|---|
| Poll sandbox logistics feed each minute | scheduleTrigger v1.2 | {"interval": [{"field": "minutes", "minutesInterval": 1}]} · Read Authenticated workspace mode |
| Run a sandbox checkpoint now | manualTrigger v1 | Read Authenticated workspace mode |
| Read Authenticated workspace mode | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workspace · Require local workspace and loopback feed |
| Require local workspace and loopback feed | code v2 | Read independent sandbox feed |
| Read independent sandbox feed | httpRequest v4.2 | ={{ $env.AUTORAX_SANDBOX_FEED_URL }} · Read tracked orders |
| Read tracked orders | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/dispatch/orders · Select the next released checkpoint |
| Select the next released checkpoint | code v2 | Apply idempotent source checkpoint |
| Apply idempotent source checkpoint | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/dispatch/source-movements |

## WF-28 Checkpoint spreadsheet intake

Export: `WF-28.json`

Bind dedicated Header Auth. Upload a raw CSV or XLSX with a format query parameter.

| Node | Type and version | Operation or next node |
|---|---|---|
| Authenticated spreadsheet upload | webhook v1 | autorax-checkpoint-file · Validate file format |
| Validate file format | code v2 | CSV file? |
| CSV file? | if v2.2 | Extract CSV checkpoints, Extract Excel checkpoints |
| Extract CSV checkpoints | extractFromFile v1.1 | Normalize checkpoint fields |
| Extract Excel checkpoints | extractFromFile v1.1 | Normalize checkpoint fields |
| Normalize checkpoint fields | code v2 | Submit each checkpoint |
| Submit each checkpoint | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/dispatch/source-movements · Return per-row outcomes |
| Return per-row outcomes | code v2 |  |

## WF-29 Poll checkpoint Google Sheet

Export: `WF-29.json`

Bind read-only Google Sheets credentials. Use a bounded Checkpoints tab with ISO timestamps entered as text.

| Node | Type and version | Operation or next node |
|---|---|---|
| Poll intake sheet every five minutes | scheduleTrigger v1.2 | {"interval": [{"field": "minutes", "minutesInterval": 5}]} · Read configured checkpoint sheet |
| Read checkpoint sheet now | manualTrigger v1 | Read configured checkpoint sheet |
| Read configured checkpoint sheet | googleSheets v4.7 | Normalize checkpoint fields |
| Normalize checkpoint fields | code v2 | Submit each checkpoint |
| Submit each checkpoint | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/dispatch/source-movements · Return per-row outcomes |
| Return per-row outcomes | code v2 |  |

## WF-3 Event ingest

Export: `WF-3.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Event webhook | webhook v2 | autorax-events · Ingest event |
| Ingest event | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/events · Respond |
| Respond | respondToWebhook v1.1 | Record workflow run succeeded |
| Record workflow run succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-30 Approved knowledge retrieval

Export: `WF-30.json`

Bind Header Auth, Qdrant and embeddings. Keep client-safe approved policies in a separate collection.

| Node | Type and version | Operation or next node |
|---|---|---|
| Authorized knowledge lookup | webhook v2 | autorax-approved-knowledge · Select an approved collection |
| Select an approved collection | code v2 | Retrieve approved evidence |
| Retrieve approved evidence | vectorStoreQdrant v1.3 |  |
| Embed policy query | embeddingsOpenAi v1.2 | Retrieve approved evidence |

## WF-4 Knowledge ingestion and policy reindex

Export: `WF-4.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Daily 02:00 | scheduleTrigger v1.2 | {"interval": [{"field": "days", "triggerAtHour": 2}]} · Reindex policy |
| Reindex policy | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/rag/reindex |
| Google Drive file created | googleDriveTrigger v1 | Log ingestion started, Download File |
| Google Drive file updated | googleDriveTrigger v1 | Log ingestion started, Download File |
| Log ingestion started | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |
| Download File | googleDrive v3 | Validate supported file and label |
| Validate supported file and label | code v2 | Download and index document |
| Download and index document | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/knowledge/documents/upload · Log ingestion success |
| Log ingestion success | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-5 Replay control

Export: `WF-5.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Replay control | webhook v2 | autorax-replay-reset · Reset cursor |
| Reset cursor | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/sim/reset · Respond |
| Respond | respondToWebhook v1.1 | Record workflow run succeeded |
| Record workflow run succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-6 Human approval

Export: `WF-6.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Approval webhook | webhook v2 | autorax-review · Record decision |
| Record decision | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/recommendations/{{ $json.body.recommendation_id }}/reviews · Respond |
| Respond | respondToWebhook v1.1 | Record workflow run succeeded |
| Record workflow run succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-7 Disruption recommendation

Export: `WF-7.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Disruption scenario request | webhook v2 | autorax-disruption-simulation · Build explainable recommendation |
| Build explainable recommendation | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/disruptions/recommend · Respond |
| Respond | respondToWebhook v1.1 | Record workflow run succeeded |
| Record workflow run succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-8 HIGH-risk queue monitor

Export: `WF-8.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Every 15 minutes | scheduleTrigger v1.2 | {"interval": [{"field": "minutes", "minutesInterval": 15}]} · Fetch HIGH-risk queue |
| Fetch HIGH-risk queue | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/risk-queue · Summarize risk queue |
| Summarize risk queue | code v2 | Record workflow run succeeded |
| Record workflow run succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |

## WF-9 Daily monitoring snapshot

Export: `WF-9.json`

AutoraX: historical replay; nothing executes against real orders.

| Node | Type and version | Operation or next node |
|---|---|---|
| Daily 06:00 | scheduleTrigger v1.2 | {"interval": [{"field": "days", "triggerAtHour": 6}]} · Fetch monitoring summary |
| Fetch monitoring summary | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/monitoring/summary · Record workflow run succeeded |
| Record workflow run succeeded | httpRequest v4.2 | ={{ $env.AUTORAX_API }}/v1/workflows/n8n:{{ $execution.id }} |
