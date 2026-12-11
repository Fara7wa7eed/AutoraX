# AutoraX shipment recovery handover

## What an operator can demonstrate

Open a high-risk shipment, inspect its policy actions, identify the assigned reviewer and deadline, approve the first action, reconcile its sandbox receipt twice, and inspect a single acknowledgement in the timeline. Reports shows observed decision time and separately labelled sandbox execution and outcome counts. An unsuccessful sandbox outcome can open a fresh review for the next unused action. A new intervention requires a new approval.

## Architecture

```mermaid
flowchart LR
    A[Shipment intake or replay] --> B[FastAPI and trained risk model]
    B --> C[Policy recommendation]
    C --> D[Recovery case and assignment]
    W[WF-11 scheduled sweep] --> D
    D --> E[Authenticated reviewer decision]
    E --> F[Transactional sandbox handoff]
    T[WF-21 scheduled reconciliation] --> F
    F --> G[Stable receipt]
    G --> H[Evidence and simulated outcome]
    H -->|Failed and alternatives remain| D
    H --> R[Reports and closed timeline]
    F -->|Transient error| Q[Retry or incident queue]
    Q --> T
```

n8n schedules work. FastAPI owns credential checks, database state transitions, model inference, duplicate detection and measurements. A successful decision commits its case update, decision audit record and handoff together. Replaying an acknowledgement uses the existing intervention ID. Workers compete for expiring cursor ownership in the database. The existing digital twin provides simulated strategy comparisons. Current fallback uses the ordering of approved policy recommendations and excludes previously attempted action types; it does not infer carrier availability or cost.

## Database and upgrades

| Migration | Persistent state |
|---|---|
| 013 | Cursor, worker identity and lease expiry. Conditional claims and owner-checked renewal and release. |
| 014 | Reviewer credential hashes, assignments, deadlines, intervention IDs, sandbox receipts, outcome evidence and case history. |
| 015 | Reviewer roles and availability. Older enrollments inherit logistics planner availability. |
| 016 | Dispatch failures, retry deadlines and attempt identities. Replayed failure reports return the original attempt number. |

All four migrations are additive. The FastAPI lifespan applies pending migrations at startup. Point DATABASE_URL at a disposable database before launching a demonstration. New operational recommendations create cases immediately. WF-11 adopts up to 100 existing pending operational recommendations per sweep, starts their tracking deadlines at adoption and logs that event. A pending recommendation may also be adopted during its first authenticated decision. Existing decided recommendations do not create retrospective fulfillment requests.

## Credentials and deployment

Use the configuration template under deploy. Keep a strong ADMIN_TOKEN on the server and in the designated administrator's credential store. The default change-me token is refused. Configure a separate BATCH_OPERATOR_TOKEN for manual batch operators and supply it as X-Operator-Token. Local n8n HTTP nodes use AUTORAX_API and a server-side AUTORAX_ADMIN_TOKEN. Never embed either credential in a compiled site. Use TLS for any non-loopback credential transport.

An administrator enrolls a reviewer with POST /v1/recovery/reviewers using X-Admin-Token. Supply reviewer_id, region (or *), role and availability. The response returns the generated reviewer token once. Deliver it privately. The database stores its SHA-256 digest. Role values correspond to the policy action's approver_role. Missing role on an existing action defaults to logistics_planner. Operational decisions use X-Reviewer-Token and attribute the action to its authenticated owner. Historical demonstration reviews retain their older reviewer-name behavior.

Use Administration to change availability. Updating a profile re-evaluates its open assignments. WF-11 checks deadlines and creates deduplicated in-app reminders. The configured approval window defaults to four hours, the reminder window to 60 minutes and the intervention cap to two. The sweep runs every 30 minutes; observed reminder timing depends on that schedule.

Build the frontend with the existing TypeScript and Vite scripts. Start PostgreSQL and FastAPI against the disposable database. Import the local exports into an isolated n8n project. Bind the API base and credential variables and select the instance's WF-2 error workflow by its assigned n8n ID. Enable only the sandbox workflows needed for the demo. Keep Gmail, Telegram and external fulfillment destinations disconnected for testing. WF-13 retains the 08:00 Africa/Cairo schedule.

## API surfaces

| Task | Endpoint |
|---|---|
| Review management | POST /v1/recovery/reviewers, PUT /v1/recovery/reviewers/{id}/profile, GET /v1/recovery/administration |
| Case and assignment | GET /v1/recovery/cases/{rid}, POST /v1/recovery/cases/{rid}/assign |
| Decision | POST /v1/recommendations/{rid}/reviews |
| Scheduler | POST /v1/recovery/sweep, POST /v1/recovery/retry-due, GET /v1/recovery/sandbox-pending |
| Sandbox fulfillment | POST /v1/recovery/handoffs/{iid}/sandbox-ack, /sandbox-failure, /sandbox-outcome |
| Incidents | GET /v1/recovery/incidents, POST /v1/recovery/handoffs/{iid}/retry |
| Reporting | GET /v1/recovery/summary, GET /v1/recovery/report?days=30&format=csv |

Temporary sandbox failures become eligible after one, two and four minutes. The fourth temporary failure or an invalid request enters the dead-letter state. A missing acknowledgement enters reconciliation and blocks manual redispatch. The administrator can queue eligible cases again. These APIs exercise a controlled sandbox adapter. No physical fulfillment or verified carrier receipt is represented.

## Competition scripts

1. **Approval through reconciliation.** Run frontend/e2e/recovery.spec.ts in the disposable browser harness. It obtains compatible shipment features from the bundled replay dataset, ingests an operational-format demonstration order, enrolls an eligible reviewer, uses the website to approve, submits the same sandbox acknowledgement twice and records an evidenced sandbox result. Open the order timeline and show the single receipt. Open Reports and download the cohort CSV.
2. **Controlled fallback.** Run backend/tests/test_recovery_case.py, case test_failed_sandbox_intervention_requires_new_decision. Fail the first acknowledged action with sandbox evidence. Inspect the fresh pending review, approve the remaining option and fail it as well. Inspect the terminal audit event documenting exhaustion. The system retains both interventions.
3. **Worker and transport failure.** Run backend/tests/test_worker_lease.py and test_failure_replay_cannot_duplicate_or_redispatch_ambiguous_handoff. The first exercises competing workers and takeover. The second exercises a scheduled retry, dead-letter handling, manual retry, duplicate failure callback and reconciliation.

## Reproducing the checks

Run the backend project test runner and the existing ML pytest suite. For PostgreSQL, set AUTORAX_TEST_POSTGRES_URL to a disposable PostgreSQL database and run python -m scripts.check_recovery_postgres from backend. The script creates a unique schema, migrates it, exercises concurrency and the receipt lifecycle, then removes only that schema. Browser tests use a disposable database, disabled provider connections and Chrome or Edge. The matching machine-readable API contract is frontend/openapi.json.

## Operational limits

The site has reviewer credentials and server-side role checks for operational shipment reviews. A full tenant identity provider, credential rotation UI, a comprehensive permissions audit of legacy APIs, verified carrier evidence and production dispatch remain outstanding. A sandbox success is never counted as a verified operational recovery. Reported SLA percentages cover completed decisions in the case-opened cohort. No money saved, cost or recovered revenue is inferred. Substantial remaining work includes carrier status ingestion, prospective calibration of model-monitoring alert thresholds, Excel quarantine and reprocessing, and cross-system activation telemetry. A missed carrier acknowledgement needs a real provider lookup contract before live fulfillment can be enabled.

## Operational model monitoring

Reports compares the current and preceding 30-day prediction cohorts for the same model version. GET /v1/models/drift accepts a seven-to-180-day window and returns five score bins, shipping-mode frequencies, and false-positive and false-negative counts using operator-recorded delivery labels. Both cohorts need at least 30 labels before an increased-error warning can appear. The warning requires the lower Wilson 95% error-rate bound of the current cohort to exceed the upper bound of the prior cohort. This is a screening signal subject to selection bias in which shipments receive labels.

## Phase 2 evidence and competition assessment

The current implementation demonstrates a reviewer-approved recovery case, durable sandbox dispatch, receipt reconciliation and evidence-labelled closure. Two additional demonstrations exercise a fresh approval after a failed action and a retry that preserves intervention identity. The operational dashboard, shipment timeline, reviewer administration, incident queue and recovery reports share the same ledger.

Provisional competition assessment is 81/100. Automation earns 22/25 for the scheduled SLA sweep, persistent retries and fallback. Business value earns 16/20 for a complete sandbox intervention and measured review timings. Architecture earns 13/15 for additive migrations and independently tested PostgreSQL leases. Innovation earns 12/15 for policy-grounded fallback and reconciliation. UI earns 8/10 for the tested approval and administration flows. Reliability earns 6/10 with live carrier integration and tenant-wide authorization pending. Presentation earns 4/5 for repeatable demonstrations and screenshots.

The imported n8n 2.47.7 database contained 22 workflows with inactive status. PostgreSQL 16.16 passed fresh migrations, a no-op rerun, six competing lease owners, expiry takeover and stale-owner protection, authenticated review, duplicate receipt and closure. Native PostgreSQL supplied the isolated test database while Docker Desktop's Linux engine was unavailable.

The native n8n CLI accepted all 22 workflow files during import. The initial WF-21 execution stopped before calling FastAPI because the parallel Windows package installation rolled back dependencies. The handoff remained queued. An isolated runtime harness is available in backend/scripts/check_sandbox_n8n.py for a fully installed n8n 2.47.7 CLI. Gmail and Telegram schedules and carrier delivery remain outside this execution check.

The final backend suite passed 165 tests with one Pydantic warning. Chrome passed all eight end-to-end tests. ML passed nine tests with one skipped. TypeScript compilation and the Vite production build passed.
