# AutoraX

For the December 13 submission, follow [Deploy AutoraX](DEPLOY_TONIGHT.md), [release status and coverage](docs/submission-audit.md), and the [trial execution plan](n8n/trial/TRIAL_BUDGET.md). The release workflow exports are under `n8n/trial/workflows`.

AI-assisted supply-chain exception management. AutoraX processes configured CSV test orders, assesses delivery risk,
and prepares policy-grounded recovery recommendations for human review. A separate Digital Twin simulates network
disruptions and compares recovery strategies. CSV test records and simulations are not current operational shipments;
approvals record planning decisions and do not execute shipment changes.

| Lane | Question | Data | Output label |
|---|---|---|---|
| A: order risk | Will this order be late, what should staff do? | Configured CSV test source | `benchmark_test` |
| B: digital twin | If a supplier/route/warehouse fails, which strategy recovers best? | data pack (mostly synthetic) | `simulation` |

The lanes share no keys and are never joined row by row.

## Layout
| Path | What |
|---|---|
| `backend/app/` | FastAPI service: events, CSV processing, prediction, recommendations, outcomes, digital twin, dashboard read models |
| `backend/app/twin/` | NetworkX network graph + daily inventory scenario engine (REF, STRAT-00..06) |
| `frontend/` | React + Vite + TypeScript dashboard (8 pages), Playwright E2E |
| `n8n/workflows/` | WF-1..WF-18 importable workflows, daily digest, and RAG_autorax |
| `ml/` | data audit, training (`python -m ml.train`), one-time final test (`python -m ml.final_test`) |
| `database/migrations/` | Versioned schema changes for events, reviews, the knowledge library, Digital Twin selections, replay, and the Telegram queue |
| `artifacts/late_delivery_v1/` | model, metadata, golden set, final evaluation |
| `config/` | tier thresholds, demo policy parameters |
| `knowledge/` | Late-Delivery Risk Response Policy v1.0 (RAG source) |
| `deploy/` | Docker Compose (Postgres + API serving the dashboard, optional n8n), smoke test |
| `docs/`, `reports/` | model card, provenance, evaluations, handover PDF |

## Run locally
Use Python 3.13, the same minor version used to train the shipped model.

```powershell
# From the project root
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt pytest
.venv\Scripts\python.exe backend\run_tests.py             # project-local temp directory; 240s suite timeout

# API (SQLite for local development)
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload   # http://localhost:8000/docs

# dashboard, from frontend/
npm ci
npm run dev            # http://localhost:5173 (proxies /v1 to :8000)
npm run build          # dist/ is then served by the API at http://localhost:8000/
npm run e2e            # Playwright against the real stack, uses installed Microsoft Edge
npm run gen:api        # regenerate src/api/schema.d.ts from openapi.json

# Full Docker stack from the repository root (requires the configured CSV and Digital Twin pack)
Copy-Item deploy/.env.example deploy/.env
# Edit deploy/.env: set POSTGRES_PASSWORD, ADMIN_TOKEN, QDRANT_API_KEY, and DAILY_DIGEST_TO.
npm --prefix frontend ci
npm --prefix frontend run build
docker compose -f deploy/compose.yaml --env-file deploy/.env --profile n8n up --build -d
python deploy/smoke_test.py http://localhost:8000
```
The browser tests use Edge by default. Set `AUTORAX_TEST_BROWSER=chrome` to use Chrome,
`AUTORAX_TEST_PYTHON` to use another Python executable, or `AUTORAX_TEST_PORT` if port 8010 is busy.

The optional n8n profile starts a local, API-key-protected Qdrant service. Configure the matching Qdrant credential
and Google Drive/OpenAI credentials in n8n before activating `RAG_autorax`.
Optional: `LLM_PROVIDER=openai` + `OPENAI_API_KEY` enable the LLM and embeddings; without them the BM25 retriever
and the deterministic policy fallback are used (always validated against the policy).

### Digital Twin data pack

The Digital Twin requires the complete AutoraX Data Layer v1.1 `data` directory at
`data/pack/autorax_data_layer_v1_1/data` (the `data/pack/` directory is git-ignored because the pack is supplied
separately). The Docker API service mounts the repository's `data/` directory read-only at `/data` and uses
`TWIN_DATA_DIR=/data/pack/autorax_data_layer_v1_1/data`. If the pack is missing or incomplete, the Twin endpoints
return `twin_data_unavailable`; copy the full v1.1 `data` folder to the path above before starting the stack.

The optional ML de-duplication test and training scripts also require the original prepared file
`data/pack/autorax_data_layer_v1_1/data/real_ml/DataCo_clean_ml_dataset.csv`. The included
`data/person1_handoff/02_DataCo_clean_deduplicated.csv` is the historical replay input.

## Endpoints (v1)
| Area | Endpoints |
|---|---|
| Ops | `GET /health`, `GET /ready` |
| Events | `POST/GET /v1/events`, `GET /v1/events/{id}`, `PATCH /v1/events/{id}/status`, `POST /v1/events/{id}/predictions`, `POST /v1/events/{id}/recommendations` |
| Replay | `GET /v1/sim/next-batch`, `POST /v1/sim/commit`, `GET /v1/sim/cursor`, `POST /v1/sim/reset` (admin) |
| Pipeline | `POST /v1/pipeline/run-batch`: replay → predict → recommend (HIGH) → queue eligible alerts without a daily cap → commit |
| Model | `POST /v1/predict/late-delivery`, `GET /v1/models`, `GET /v1/models/evaluation` |
| Policy RAG | `POST /v1/rag/reindex` (admin), `POST /v1/rag/search`, `POST /v1/chat` |
| Knowledge library | `GET /v1/knowledge/documents`; `POST /v1/knowledge/documents/upload?filename=...&category=...` (admin; raw file bytes); `DELETE /v1/knowledge/documents/{doc_id}` (archive); `POST /v1/knowledge/documents/{doc_id}/restore` (admin) |
| Knowledge operations | `POST /v1/knowledge/answer`, `GET /v1/knowledge/health`, `GET /v1/knowledge/documents/{doc_id}/versions`, `POST /v1/knowledge/conflicts/{conflict_id}/review` (admin) |
| Recommendations | `POST /v1/recommendations/generate`, `GET /v1/recommendations?status=`, `POST/GET /v1/recommendations/{id}/reviews` |
| Follow-up | `POST /v1/outcomes` (LD-7, HIGH only, one per event), `GET /v1/events/{id}/outcome` |
| Monitoring | `GET /v1/monitoring/summary`, `GET /v1/risk-queue`, `PUT/GET /v1/workflows`, `POST /v1/alerts` |
| Digital twin | `GET /v1/twin/graph`, `POST /v1/twin/impact`, `GET /v1/scenarios`, `POST /v1/scenarios/run`, `PUT /v1/scenarios/selection`, `POST /v1/disruptions/recommend`, `GET /v1/disruptions/recommendations`, `POST /v1/disruptions/recommendations/{id}/review`, `GET /v1/scenarios/{id}`, `POST /v1/chat/alternates` |

After a CSV edit, reset the affected replay cursor before processing it again. A modified row
receives a stable revision ID, and the original event keeps its existing prediction and review history.

Errors always look like `{"error": {"code", "message", "details"}}`. The historical label is stored for offline
evaluation and never returned per event.

### Managed knowledge documents

The upload endpoint accepts raw bytes (`Content-Type: application/octet-stream`) and `X-Admin-Token`. Supported
extensions are PDF, DOCX, TXT, CSV and Markdown; files are limited to 20 MB. Choose one of the categories shown by
the Knowledge page. A stable source/name identifier and SHA-256 content version prevent duplicate chunk creation.
Replacement chunks become active only after extraction and optional embedding succeeds. Prior source files and
inactive chunks are retained; archive removes a document from retrieval without deleting its bytes. A failed attempt
is visible in the document list and can be retried by uploading the source again. PDF text extraction uses `pypdf`.

The existing `/v1/chat` assistant and Lane A recommendation generator remain scoped to `late_delivery_policy.md`.
`POST /v1/knowledge/answer` searches the broader library and returns evidence excerpts with document/rule/version
citations; it abstains when retrieval has no evidence. Conflict candidates are heuristic flags only and require a
person to mark the source pair as a conflict or non-conflict. The Digital Twin recommendation endpoint combines a
persisted simulation with retrieved excerpts, stores a `pending_review` record, and never executes the strategy.

`n8n/workflows/RAG_autorax.json` is based on the supplied workflow and preserves its Google Drive source, Qdrant
collection `Autorax`, OpenAI embeddings, policy chatbot webhook, AI Agent, Qdrant retrieval tool, and response node.
It now watches for both new and updated files, validates supported types, classifies category-prefixed filenames,
adds stable Drive identity and provenance metadata to Qdrant documents, syncs raw files with the AutoraX Knowledge
API for hash-based deduplication and version history, and removes superseded Qdrant versions only after replacement
insertion succeeds. `WF-4` retains its scheduled approved-policy reindex role; it no longer duplicates Drive ingestion.

Before activating `RAG_autorax`, configure Google OAuth on both Drive triggers and Download File, select the approved
folder on both triggers, bind Qdrant credentials to both vector-store nodes, and bind OpenAI credentials to the
embedding and chat nodes. Set `QDRANT_URL` and `QDRANT_API_KEY` for the version-cleanup request, plus `AUTORAX_API`
and `AUTORAX_ADMIN_TOKEN` for document-library sync. Prefix filenames with a category such as
`[recovery_procedures]`; otherwise the workflow marks them `unclassified`. Google Docs export as DOCX and Sheets as
CSV. In the n8n editor, assign `WF-2 Error handler` as this workflow's error workflow to record failed executions.
The chatbot request path and `{ "Response": ... }` webhook response contract remain intact. `RAG_autorax` and the
existing workflows are exported inactive until credentials and endpoints are configured.

The web Knowledge assistant sends questions exclusively to the n8n ChatBot webhook. For a Windows local run with n8n at http://localhost/assistant, AutoraX defaults to http://localhost/webhook/ChatBot. The editor URL and the production webhook serve different routes.
Set `N8N_KNOWLEDGE_WEBHOOK_URL=http://n8n:5678/webhook/ChatBot` for the Docker stack after activating
RAG_autorax and populating its Qdrant collection. The policy engine used for order recovery remains available internally.
`pypdf` is declared in `backend/requirements.txt` for PDF extraction. WF-7 calls
`POST /v1/disruptions/recommend` and returns a pending-review recommendation; consequential actions still require
human approval.

## Results (all from scripts in this repo)
- Model (HistGradientBoosting): validation ROC-AUC 0.749 / AP 0.800; **test (used once) ROC-AUC 0.764 / AP 0.819**,
  Brier 0.186 vs 0.247 base rate. Within-mode skill only for Same Day; see `docs/model_card.md`.
- RAG: 30-question tuned set hit@4 0.85; **15-question held-out set hit@4 0.92, top-1 0.85, abstain 0.93**.
- Twin: affected-product counts match the data pack's definitions in all 24 scenarios (supplier and warehouse
  scenarios derived from the network; demand-spike and shortage sets take the busiest N products, N from the pack).
- Run backend tests with `backend/run_tests.py`, ML checks with `python -m pytest tests/ml` from the project root, and browser tests with `npm run e2e` from `frontend/`.

## Known limits
- Cost ratio, review hours and approval amounts are demo values (`config/`), not team-approved.
- No OpenAI key was available: the LLM path is tested with mocks only.
- Twin engine (`twin-engine-1`) is our own simplified daily simulation; the data team's results are shown beside
  it (`GET /v1/scenarios/{id}` → `data_pack_reference`), and the two are not expected to match exactly.
- Event IDs use `dataco:row:NNNNNN` (Person 1 contract); the brief's `ev_<sha1>` exists in `ml/event_ids.py`.
- Live Telegram and Gmail delivery requires valid n8n credentials; the exported Telegram test flow is manual-only.


## n8n automation workflows

Import the exports under `n8n/workflows/` in the n8n editor, including `WF-13-daily-digest-email.json` and `RAG_autorax.json`. Set the editor timezone to `Africa/Cairo`, bind the Gmail and Telegram credentials, configure Google Drive, Qdrant, and OpenAI credentials for `RAG_autorax`, and assign `WF-2 Error handler` as the error workflow where supported. Activate scheduled workflows after credentials and API URLs are verified. WF-13 is scheduled for 08:00 Africa/Cairo; its recipient comes from `DAILY_DIGEST_TO`. When active, WF-17 checks every minute and processes up to 500 rows from the configured CSV. Progress resumes from the database and newly appended rows are picked up automatically. Both replay workflows can be imported. The default `AUTORAX_CSV_WORKFLOW=WF-17` skips WF-1 runs, and legacy mode `AUTORAX_CSV_WORKFLOW=WF-1` skips WF-17 runs. Import the updated exports before publishing both. WF-18 checks outstanding HIGH-risk orders every minute, rechecks review status before sending, retries provider failures, and sends reminders at `TELEGRAM_REMINDER_INTERVAL_HOURS`; there is no daily alert cap. Only provider-confirmed Telegram sends count as delivered. WF-16 remains a manual Telegram connection check. Approval records a planning decision and does not execute shipment changes.

Set `AUTORAX_API`, `AUTORAX_ADMIN_TOKEN`, and `TELEGRAM_CHAT_ID` in `deploy/.env`; bind the Telegram credential to WF-18 and WF-16 in n8n. After activating WF-15 and WF-17, set `N8N_OPERATIONAL_SUBMISSION_WEBHOOK_URL` and
`N8N_ORDER_PROCESSING_WEBHOOK_URL` to enable their dashboard triggers. Set `N8N_TELEGRAM_DISPATCH_WEBHOOK_URL` for immediate dispatch and `TELEGRAM_REMINDER_INTERVAL_HOURS` for reminder cadence. `PUBLIC_WEB_URL` is used in order-review links. Set `DAILY_DIGEST_TO` to an authorized recipient and verify the existing Gmail OAuth credential in n8n before enabling WF-13. Set `N8N_APPROVAL_FOLLOWUP_WEBHOOK_URL` to trigger WF-14 after approval. The n8n container mounts the host `data/` directory read-only at `/data`; CSV progress is stored in Postgres and survives restarts. No workflow executes supplier orders, changes inventory, or alters shipments.

The current backend does not expose a true SLA clock, inventory replenishment command, supplier-order execution, or autonomous recovery execution endpoint. Those capabilities are deliberately not simulated by n8n.

### Results archive (WF-19)

Import and publish `n8n/workflows/WF-19.json` to save a ZIP daily at 00:10 Africa/Cairo.
Use the workflow's manual trigger to save on demand. Each ZIP includes every record in the AutoraX application tables,
with one JSON Lines file per table and a manifest with row counts. This includes orders, predictions, recommendations,
approval decisions, outcomes, alerts, workflow records, knowledge metadata and simulations.

Local ZIPs are stored in `output/results/`. Docker stores them in the `results_archives` named volume.
An administrator can download the ZIP at the `download_path` returned by the archive step with the `X-Admin-Token` header.
The ZIP contains database results only. n8n execution payloads, Qdrant storage, and original uploaded files are stored separately.

## Shipment recovery operations

[Recovery setup, credentials, API and demonstrations](docs/phase2-handover.md) · [Workflow inventory](docs/workflow-inventory.md) · [Audit](docs/platform-audit.md)

## Competition review

- [Current public demonstration](https://project-574fr.vercel.app/)
- [Protected operator preview](https://project-574fr-git-codex-autorax-submission-autorax.vercel.app/)
- [Protected preview customer portal](https://project-574fr-git-codex-autorax-submission-autorax.vercel.app/track)
- [Backend readiness](https://project-ksmvb.vercel.app/ready)
- [Acceptance record](docs/FINAL_ACCEPTANCE.md) and [deployment guide](DEPLOY_TONIGHT.md)
- [Synthetic orders and tracking inputs](data/demonstration/) and [demonstration policies](knowledge/demonstration/)

A named operator signs in to the protected workspace. A limited customer account can view its assigned orders, such as AX-SYNTH-001 or AX-SYNTH-002. Assigned reviewers receive their verification material through the project owner. The dispatch desk requires a separate privileged credential. Credentials are provided only in the private handover.
