# AutoraX baseline and implementation decisions

AutoraX supports shipment planners, exception reviewers and logistics managers. The commercial opportunity is reducing time from risk detection to a human decision and measuring whether a recovery action improved delivery. Historical labels demonstrate model performance. Savings and fulfillment effects require operational measurements.

## Existing architecture

React and TypeScript call FastAPI. SQLAlchemy persists events, model results, review decisions, queue entries, workflow runs and outcomes. Twelve migration scripts are present. Compose defines PostgreSQL, an API serving the built SPA, and optional n8n and Qdrant. The local tests use disposable SQLite. Policy retrieval supports a deterministic path. Real order execution requires a fulfillment integration.

The batch route reads a cursor and batch token, scores shipments using the versioned local model, records predictions, routes high risk to recommendation and alert processing, then advances the checkpoint. Review, strategy handoff and outcome capture have separate entry points. The fixture, benchmark and operational records carry distinct data classes.

## Workflow inventory and verification

Local JSON exports WF-1 through WF-5 cover replay pipeline, error handling, ingestion, policy indexing and replay control. WF-6 through WF-10 cover approval, disruption recommendation, high-risk monitoring, monitoring snapshots and outcomes. WF-11 through WF-15 cover approval backlog, automation health, email digest, strategy handoff and website test follow-up. WF-16 through WF-20 cover Telegram connection, persistent CSV batches, high-risk alerts, archive and review synchronization. RAG_autorax adds retrieval. All 21 parsed with zero dangling connection endpoints. Import, activation, credentials and delivery remain unverified in a running n8n instance.

## Priority findings and roadmap

1. Readiness currently probes the database even when model loading fails. Correct the API and sidebar and regression test the unavailable model case.
2. Batch contention protection uses a Python process lock. Before scaling to multiple workers, introduce an ownership lease on the replay cursor with fenced commits and test competing PostgreSQL workers and restart recovery.
3. The batch POST has no route-level authentication dependency. Map service and browser callers before introducing scoped operator and service identities. Require role tests at each mutation and distinguish replay from operational access.
4. Extend WF-11 with deadline and reviewer assignment, reminders and escalation. Extend WF-14 and WF-10 with a durable handoff receipt and observed outcomes. Extend WF-2 with bounded retries and operator reprocessing. Acceptance requires a single handoff per approved decision, recovery after an interrupted acknowledgement and no handoff following rejection.
5. Retain Dashboard, Orders and order detail, Recommendations, Strategies, Automation, Reports and Knowledge. Add queue age and escalation ownership to review, retries to Automation, and role-scoped administration. Use outcome-linked reports with handling time measured against an observed manual baseline.
6. Run the replay-to-outcome scenario in disposable infrastructure. Acceptance requires an actual approval, recorded delivery receipt in a test adapter, deduplicated retries and a correlated audit trail. Operational provider testing requires sandbox credentials. Production migrations require approval.

## Provisional judging baseline

Automation 18/25 (replay, checkpoint and follow-up exports), business 14/20 (clear planner workflow, limited evidence of realized savings), architecture 11/15 (layered API and migrations), innovation 10/15 (model, policy and twin), interface 6/10 (eight page modules, usability unverified), reliability 5/10 (tests and idempotency, unresolved concurrency and identity), presentation 4/5 (guides and tours). Total 68/100. This is a source-review estimate.

## Demonstration sequence

Replay one fixture batch. Open a high-risk order, inspect the prediction and policy, review the proposed action, compare a simulated recovery strategy, record a decision and inspect its timeline. Capture an outcome with its source identified. Show the checkpoint on repeated processing. Label simulated recovery costs and historical labels explicitly. Keep external recipients disabled.

## Implemented changes

The readiness probe now checks the configured predictor and database. A scoring failure returns HTTP 503 with a sanitized error; liveness remains available. The sidebar prioritizes a failed poll over stale data. WF-11 and the sidebar now read GET /v1/approval-backlog, which counts all pending shipment recommendations and returns the earliest creation timestamp, or null for an empty queue. The previous readers capped counts at 100 and 500. WF-11 remains disabled on import. Deploy API before updating frontend assets and importing the matching workflow. The local n8n HTTP node requires AUTORAX_API pointing to the API. The new aggregate can be retried without changing queue state. The existing success-recording node records the n8n execution ID. No schema migration is required for these changes.

## Proposed signature workflows

| Priority | Extension | Business impact | Complexity | Automation depth | Innovation | Effort | Demo value |
|---|---|---|---|---|---|---|---|
| 1 | WF-11 approval deadlines and escalation | High | Medium | High | Medium | Medium | High |
| 2 | WF-14 approved handoff and WF-10 outcome reconciliation | High | High | High | High | High | High |
| 3 | WF-2 failed delivery recovery | High | Medium | High | Medium | Medium | High |

### WF-11 deadline management

A scheduled n8n trigger calls an authenticated API to claim due reviews. The API validates tenant, current status and UTC deadline, and resolves the reviewer through a versioned assignment policy. An IF node distinguishes reminder from escalation. An HTTP Request node submits a notification carrying a stable review-and-deadline key. A second API call records delivery or schedules the next attempt. The approval page should show owner, deadline and decision history. Recheck current status at claim and dispatch. Exercise simultaneous claims, empty queues, reviewer absence, revoked access and approval immediately before dispatch. Output includes review ID, deadline, owner, escalation level and receipt. Requires a configured service identity and a sandbox notification destination.

### WF-14 handoff and WF-10 outcome reconciliation

A finalized decision emits an event in the decision transaction. A scheduled recovery sweep handles missed webhook wakeups. An HTTP Request node claims the event. A Switch node closes rejected cases or routes approvals to the configured fulfillment adapter. The adapter accepts the stable decision ID as an idempotency key. Record its acknowledgement before enabling outcome lookup. WF-10 accepts a verified carrier or operator outcome, matches it to the event and reports elapsed time with source and confidence. The order detail should distinguish approved, acknowledged and observed. An ambiguous timeout requires a lookup by idempotency key before retry. Demonstrate duplicate approval, lost receipt, later outcome and contradictory carrier data. Requires a scoped fulfillment sandbox account and a documented receipt contract. Output includes decision ID, external reference, acknowledgement time and observed result.

### WF-2 failed delivery recovery

An Error Trigger records a redacted failure with the business event ID. A Schedule Trigger claims retryable records with a lease. A Switch node separates transient failures, invalid business input and ambiguous external writes. Retry transient failures with bounded backoff and jitter, send invalid records to operator review, and reconcile ambiguous writes before replay. The Automation page should show attempts, next retry and resolution. Persist a manual retry reason and the authenticated operator identity. Keys and recipient data stay out of workflow histories. Exercise worker interruption, retry exhaustion, duplicate failure reports and concurrent manual replay. Output includes incident ID, state, attempt and business event reference. Depends on endpoint-specific idempotency and service credentials.

## Production decision required

Persistent identities, role assignments, leases and a transactional handoff queue introduce new shared database state. Prepare and rehearse the migration on a disposable PostgreSQL database, compare before-and-after row counts, rehearse rollback and request owner approval before applying to a deployed database. Measure realized benefit as observed handling minutes saved per comparable case and separately track observed on-time outcomes. A model score, a simulation and an approved action each measure different stages.
## Verification record

The full backend suite passed 158 tests on disposable SQLite, with one Pydantic alias warning. The ML suite passed nine tests and skipped one. TypeScript and the Vite production build succeeded. The new tests cover 501 pending reviews plus an approved row, scoring readiness failure, sanitized error output and continued liveness. Docker CLI could not connect to the Docker Desktop Linux engine. Local workflow import, PostgreSQL worker contention and external delivery remain unverified. Browser startup failed in Edge and was retried in Chrome.
