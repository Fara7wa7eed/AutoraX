# AutoraX deployment and credentials

## Local release

Use START_HERE.md. The launcher initializes a new SQLite database each time. It prints workspace access, dispatch access, the reviewer credential, and per-order tracking codes to its private terminal. Keep that output out of reports. The local preview uses no live AI or messaging provider.

To preserve an active local database, use SQLite's backup API or stop the process before copying its run directory. Restore to a fresh preview or a supported SQLite instance and run the migrations against the restored copy before switching traffic. The standard launcher seeds a fresh database.

## Hosted setup

Build frontend/dist with npm ci and npm run build using the supplied lockfile. Copy deploy/.env.example to a private deploy/.env. Generate distinct workspace and service credentials. Configure the Compose database, API, n8n and Qdrant volumes and keep the database, vector store and workflow-runner network private. Place the deployment behind HTTPS. Check /health and /ready before enabling external connections.

| Setting or credential | Used by |
|---|---|
| WORKSPACE_PASSWORD, ADMIN_TOKEN | Protected operator workspace and privileged service calls |
| POSTGRES_PASSWORD | Compose database |
| AUTORAX_API, AUTORAX_ADMIN_TOKEN, AUTORAX_WEBSITE_URL | n8n API access and website links |
| N8N_AGENT_SECRET | Backend signing and n8n agent webhook Header Auth |
| N8N_CUSTOMER_AGENT_WEBHOOK_URL, N8N_OPERATOR_AGENT_WEBHOOK_URL | Configured WF-24 and WF-25 production webhook URLs |
| OpenAI chat model credential | Native n8n AI agents |
| QDRANT_API_KEY and authorized embedding credential | Existing Qdrant RAG workflow |
| Gmail OAuth credential and AUTORAX_DAILY_DIGEST_TO | WF-13 and WF-23 |
| Telegram credential and AUTORAX_TELEGRAM_CHAT_ID | WF-18 |
| Dedicated Header Auth binding | WF-26 trusted upstream adapter |
| AUTORAX_SANDBOX_FEED_URL | Local-only WF-27 feed |

Import all JSON exports. Bind error-workflow references to the imported instance IDs where applicable. Configure the expected recipients and verify workflow activation. The 08:00 schedule uses Africa/Cairo. A manual run does not validate the wall-clock schedule.

Back up PostgreSQL with pg_dump and preserve n8n's encryption key alongside its data-volume backup. Retain Qdrant snapshots and an approved policy source inventory. Restore into an isolated instance before any production cutover. Disable external sends during restoration and reconcile any uncertain mail claims before reenabling deliveries.

## بالمصري

ابدأ بنسخة محلية ومعاها بيانات تجريبية. بيانات الدخول وكود كل طلب بيظهروا في التيرمنال، خليه بعيد عن مشاركة الشاشة. في الاستضافة، فعّل HTTPS واستخدم بيانات دخول مختلفة لكل خدمة. اربط حسابات البريد وتيليجرام والذكاء الاصطناعي بالمصادر والمستلمين المعتمدين. اختبر الاسترجاع على نسخة منفصلة قبل نقل التشغيل عليها.
