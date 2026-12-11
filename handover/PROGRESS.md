# AutoraX progress

## Complete

- Inventoried the working directory and the adjacent recoverable ZIP baseline.
- Produced per-file mechanical audit results and workflow node inventory.
- Validated 167 workflow nodes against the target node names in their exports.
- Tested dry-run, quarantine and restoration on a disposable fixture. The live dry run selected zero files.
- TypeScript check passed. Docker Compose syntax and configuration passed with placeholder values. The actual local environment is missing WORKSPACE_PASSWORD.

## Blockers and open work

The current baseline did not finish. The backend diagnostic captured a stall inside the Windows native scikit-learn extension import. The static workflow checks progressed before that stall. The previous 171-test result and five isolated n8n runs predate this request and are not fresh results. Remote Drive parity, manual source and archive-content review, live provider tests and the bilingual PDF handover remain open. No application implementation was changed in this pass.

## Next implementation gate

Complete the baseline review and resolve the model import stall before changing the app. The first vertical slice starts by keeping the original delivery commitment independent of ETA. Then link overdue priority to the existing recovery case, isolate provider tests, connect approval and receipt evidence to the customer timeline, and verify the entire path through n8n. Extend intake formats and add the agents after that path is repeatable.

## Delivery commitment update

The new attachment was byte-for-byte identical to the prior master brief. The baseline runs completed after the previous status report. The targeted run passed 23 tests and the overlapping narrower run passed 8 tests.

Migration 019 preserves the first recorded delivery promise independently of the editable estimate. For existing records it uses the earliest notice, falling back to the stored estimate when no notice exists. The dispatch desk, customer tracking, and assistant now distinguish these dates. An order with a missed promise remains overdue after a later ETA is saved. Source changes are in backend/app/models.py, backend/app/tracking.py, database/migrations/019_delivery_commitment.py, frontend/src/pages/Tracking.tsx and the two regression test files.

Verification after the change: 13 tracking and migration tests passed, including legacy backfill and the revised-ETA regression. TypeScript and a separate production build passed. The running preview and its database were left in place. PostgreSQL runtime against a live server and the full n8n vertical slice remain unverified for this change.

ARCHIVE_PROJECT_REVIEW.csv records 358 archive members streamed and checked without extraction or execution. Another 136 sensitive candidates were recorded by metadata only. This extends the directory inventory. It does not establish semantic equivalence with the working project.

The next integration is to have n8n use the preserved promise for overdue priority decisions, then tie the resulting recovery case and receipt to the customer timeline.

## Operational priority milestone

Implemented migration 020 and retained migration 019. The commitment source is operator entry, earliest available notice, or stored estimate. Historical reconstruction is explicitly inferred, and no source is asserted to have independent verification.

The dispatch API and UI distinguish LOW, MEDIUM and HIGH operational priority from model risk. Rule overdue-v1 prioritizes commitments due within two hours or recently overdue as MEDIUM, and commitments missed by at least four hours as HIGH. WF-18's existing sweep creates one case per eligible order with a stable idempotency key and includes these orders in Telegram delivery. Case evidence reports the last checkpoint and asks the responsible team to verify the cause. It does not infer a cause from a location. The existing approval and sandbox handoff paths are used. Recording a simulated outcome now publishes a transactional customer notice for these cases without altering the shipment checkpoint.

Deployment: TypeScript and production build passed. The isolated n8n end-to-end rehearsal is running. No external provider has been contacted. A separate preview will use a fresh database rather than migrate an active preview in place.

Preview verification: the new workspace at http://127.0.0.1:63956 uses migrations 019 and 020 on a new local database. The browser handoff passed at mobile width with distinct operator and customer sessions. The previous preview database was not reused. The final targeted backend run passed 25 tests, including the operational priority thresholds, legacy commitments, tracking and recovery regressions.

## Integrated local rehearsal completed

All 24 exports imported. Manual n8n runs passed for WF-18, WF-21, WF-22, WF-23 and WF-13. An unscored overdue order opened a case and received a simulated Telegram confirmation. The test approved the case through the reviewer API. WF-21 acknowledged the sandbox handoff and the test submitted a simulated outcome. That outcome created a customer-board notice. WF-23 drained three messages and recorded simulated provider acceptance. An order-scoped question still returned the recorded Giza checkpoint. WF-13 exercised the existing digest and recent-change feed with simulated Gmail.

Pending: actual AI investigation and both n8n agents, operator selection among multiple evaluated strategies, integration-driven execution and outcome evidence, shipment movement feeds, fuller operational dashboard metrics, provider failure reconciliation, hosted schedules, full cleanup and final bilingual handover. The new preview is a locally running frontend/backend with a fresh sample database. Its n8n rehearsal was isolated.

## Native AI and recovery selection

Implemented WF-24 and WF-25 with n8n Agent, Chat Model and scoped HTTP tool nodes. FastAPI signs an expiring authorization for the current customer order or an operator-selected order. The customer path retains the deterministic fallback. The operator UI offers an AI investigation and displays model output as advisory. Model and webhook credentials are not configured in the local preview. Native workflow import succeeded for all 26 exports. Agent model execution and live delivery remain unverified.

Operators can now choose the exact recovery action before approval. FastAPI checks the selected action's reviewer role and records the action in the existing durable sandbox handoff. The order receipt view shows the recorded action. The integrated rehearsal is verifying selection of the second proposed option.

Verification completed. The final targeted run passed 26 tests and the frontend build passed. The selected-strategy n8n rehearsal passed with option two persisted as the approved action, a sandbox receipt, a published customer notice, and simulated email confirmation. The first rehearsal fixture accidentally submitted the default option and failed the selection assertion. The corrected explicit action_index=1 fixture passed. The new preview at http://127.0.0.1:61229 passed browser verification of the operator investigation control, customer tracking and provider-unavailable behavior. The workflow import proves the new exports load, while actual AI model execution requires configured credentials.

## Source checkpoint integration

Implemented migration 021, the source_movement ledger and WF-26. Trusted adapters can send validated factory, warehouse, carrier or market checkpoints for orders with established tracking. Source identity and checkpoint permissions are checked. Source plus external ID deduplicates retries. Stale and conflicting records are rejected. A single transaction advances tracking, stores the source evidence and writes the customer notice. The original promise remains the input to overdue classification when a source sends a new ETA. WF-25 can retrieve the independent accepted records under its existing order scope.

Dispatch desk gained source-backed account counts and shipment search. The customer view has a light mobile palette. The frontend was rebuilt and a refreshed preview runs at port 54455 with new local access credentials. Existing preview databases were preserved. The prior 61229 preview was retired and the browser run checks that it is offline. Previously exposed older local sessions were not audited.

Verification: 27 targeted backend tests passed, including migration and case regressions and the new authorization, duplicate, stale, customer timeline and scoped operator evidence test. TypeScript and production build passed. The isolated n8n run uses a manual fixture in place of WF-26 webhook input with the actual API node unchanged. The deployed source webhook has not been exercised with an authenticated external sender.

Cleanup applied: one regenerable n8n Python cache file (53,189 bytes) was moved into the sibling _TO_DELETE directory. The manifest preserves its original path. Restore dry-run passed. Browser verification passed and confirmed the previous 61229 preview is offline. Credentials are omitted from this report.

Source integration rehearsal passed in n8n. All 27 exported workflows imported into the disposable instance. Two WF-26 executions submitted the same warehouse checkpoint and produced one movement and one customer update. The verified assertions then covered the overdue alert, second strategy selection, sandbox receipt, customer outcome notice, outbox drain and order-scoped answer. WF-13 generated the morning report in a manual run. Gmail and Telegram were simulated. This was a manual checkpoint fixture, not an authenticated external sender test. The original 61229 preview is offline and the current preview remains available on 54455.

## Coordinated local milestones

- WF-25 now has two additional order-scoped tools. The policy tool reads the indexed local draft reference with version and rule evidence. The Digital Twin tool lists declared simulation scenarios and compares bounded four-replication alternatives. It explicitly marks the lack of a verified operational-order mapping. Qdrant as the primary knowledge backend is pending.
- The Recommendations view has an eight-replication, operator-selected Digital Twin comparison and a support queue. The existing approval form still selects the exact operational action that enters fulfillment. Simulation results do not create an execution request.
- Migration 023 stores customer-confirmed support requests. A private order code is required, repeated submissions of the same message are deduplicated, and a dispatch credential is required to acknowledge the request.
- Targeted agent, twin and migration verification passed 20 tests. Generated API and workflow references are available in outputs. Full integration and frontend verification are in progress.

## Release verification and external blockers

- Full backend regression completed with 179 passed and one existing Pydantic warning. The final production TypeScript check and build passed. Browser verification on port 58211 covered Welcome, interactive overdue filter, shipment search, communications panel, multi-code customer view, session read indicators, support ticket receipt and 390-pixel Arabic RTL. The previous port 54455 is offline and its database was retained.
- WF-26 was published to a disposable n8n instance with Header Auth. A wrong credential was rejected, a valid checkpoint was applied, and replay returned duplicate with a single customer update. The fixture was corrected to wait for webhook registration after process health.
- WF-27 ran on its actual one-minute schedule in disposable n8n and moved an independently generated sample order from Factory to Storage in. The customer timeline and operator state agreed. The adapter restart preserved its source identifier.
- WF-23 was tested with an ambiguous simulated provider failure. It entered reconciliation and the next n8n run did not resend. The complete manual sandbox run with the updated exports also passed the selected action, receipt and simulated delivery assertions.
- A clean extracted package passed readiness, packaged frontend, synthetic Digital Twin and sandbox order checks using the existing Python installation. The browser screenshots and handover omit credentials. Two empty temporary artifacts were moved to the existing _TO_DELETE quarantine after matching references were ruled out. Restore dry-run lists them.
- Docker Desktop's Linux engine is unavailable. PostgreSQL and Qdrant in Compose were not started. Approved AI credentials, approved Gmail and Telegram recipients, live source feeds, hosted schedules, a full operational-to-twin identifier mapping, Qdrant-primary policy ingestion, named customer accounts, cross-device read history and full RTL coverage outside the customer portal remain open. Clock-driven 08:00 production email has not been observed.

Compose validated with placeholder values in the supplied template. The Docker Linux daemon was unavailable for a live multi-service check. The Recommendations browser check displayed multiple real simulator rows for delivery coverage, estimated cost, recovery days and unmet units. The first browser selector timed out despite a successful API response; the corrected check asserted both the API ranking and rendered rows. The result is captured in AutoraX-Strategy-Comparison.png.

## Recorded performance

Added an authenticated operational performance endpoint and Control Tower panel. The panel charts 14 days of intake from event timestamps, pending operational approvals, first recorded Delivered timing versus operator-entered commitments, and the latest reported location per source and order. Reconstructed promises are excluded from timing comparisons and counted as insufficient evidence. The targeted tests cover authorization, exclusion of replay data and late delivery. Browser verification confirmed the API-backed chart and interactive daily detail.

## Final verification

The last full backend run passed 180 tests with one existing warning. An earlier attempt used a protected legacy pytest temporary folder and also caught a missing import in the new performance route. The corrected run used a fresh disposable directory. TypeScript, the production build and the final browser suite passed on port 51016. The retired previews on 54455 and 58211 are offline. Their databases were preserved.

Both published native AI Agent workflows executed with a local synthetic chat model. Verified HTTP calls to the real backend order-scope tools returned customer and operator checkpoint records. This test caught an incorrect regular HTTP node type; the generated exports now use the n8n HTTP Request Tool variant. Model-backed policy and Digital Twin tool calls through n8n, Qdrant, and actual provider credentials remain unverified. The policy and simulation APIs passed their own scope and computational tests.

The checkpoint CSV adapter is available under deploy/upload_checkpoints.py. Dry-run checks passed for a valid row and rejection of an invalid timezone. CSV inputs can flow through the existing authenticated WF-26 endpoint when configured. Excel and Sheets mappings are pending. No live shipments or real recipients were used.

The CSV adapter also passed a loopback HTTP test with header authentication and a recorded acceptance response. The final release excludes the larger commercial and historical datasets, private stores, cached dependencies and the quarantine. It includes the necessary synthetic fixtures and a built site. The final bilingual PDF was rendered and inspected, including the Arabic page and the actual dashboard screenshot.

## Native Windows production candidate

Migration 024 adds named customer accounts, exclusive tracked-order ownership, scrypt password hashes and revocable eight-hour sessions. Administration can create accounts and assign tracked orders. The customer portal lists assigned orders and preserves private links. Backend tests deny cross-customer reads, AI questions and support requests. The browser test exposed a same-tab hash-navigation defect, which was fixed and retested. The named account portal and original private-link flow passed.

WF-28 accepts authenticated raw CSV and XLSX uploads, uses native parsers and reports per-row results through the idempotent checkpoint API. The first run exposed that Extract From File does not allow expression-selected operations. A native IF and two static extraction nodes fixed the failure. The published n8n workflow passed both formats, authentication and duplicate replay.

WF-29 polls a bounded Google Sheets tab every five minutes. Its row processing ran twice through n8n using a fixture and generated a single movement. Read-only Google OAuth and an authorized spreadsheet are required for a real scheduled polling test.

WF-30 provides native n8n Qdrant retrieval for a configured approved corpus. Customer-facing policies and operator references use separate collections. Backend tools filter approval status, citation provenance, visibility, and resolved-case verification references. Operator draft search remains an explicitly labeled fallback. Native Qdrant and embedding credentials and approved source records are still required to verify retrieval and ingestion. No Qdrant server or approved corpus was configured during these tests.

The Digital Twin agent tool can validate a privately configured crosswalk against a tracked operational order, recorded product ID, accepted checkpoint, simulated product, facility, route, and affected scenario. No operational-to-simulation associations ship by default. The synthetic crosswalk test passed and reports observed inventory alongside separate simulator assumptions.

All 31 exports imported into a fresh native n8n instance. One full suite passed 181 tests before the new knowledge and crosswalk tests. A later full suite stalled and reported a failure in the pre-existing pipeline retry test. That test passed immediately in isolation. A fresh full regression of the final code is running from a separate temporary directory. Docker is excluded by the current request. The previous verified local release ZIP is preserved.

Final native regression: 183 tests passed with one existing Pydantic warning. The isolated pipeline retry test passed, and the clean full run supersedes the failed slow run. Production TypeScript and frontend build passed. The exact extracted native candidate booted with its packaged synthetic Twin data, and the browser verified named sign-in, two assigned orders, logout and private-link compatibility. The previous verified release is unchanged.

WF-29 processing was verified against an isolated model of the Sheets response. No Google request was sent. WF-30 imported with the rest of the workflows. The backend approval/visibility filter and evidence-checked synthetic crosswalk passed. Live Qdrant indexing and the complete WF-30 retrieval chain require an approved corpus and provider credentials. Individual hosted schedules and the 08:00 Cairo provider receipt remain unverified. Docker execution was excluded.

## Website gap closure

- Implemented and deployed locally: dedicated operator routes and customer views covering 21 requested destinations. Preserved the existing dispatch route and previous candidate ZIP.
- Tested: TypeScript, Vite, 183 backend tests, Edge navigation/screenshots, named customer account scope, Arabic direction and private tracking links.
- Pending: full page-action acceptance, provider-backed workflow runs, operator bilingual navigation, final release archive and delivery materials.
- Evidence: WEBSITE_ACCEPTANCE_REPORT.md, MASTER_REQUIREMENTS_MATRIX.csv and WORKFLOW_CAPABILITY_MATRIX.csv.

- Packaged and smoke-tested the exact website preview ZIP on native Windows. The final release remains open.

## Native workflow execution

- Tested in an isolated native Windows n8n database: all 31 exports imported, WF-21 ran against approved fixture orders and cleared the sandbox reconciliation queue, and WF-22 executed successfully against the fixture workspace.
- Open: individual schedule verification, live integration delivery and operational outcomes from external providers.

- Implemented and verified the customer checkpoint chart and filtering, and published the revised native preview.
- Audited all 16 configured schedule triggers. Reported runtime evidence separately in N8N_SCHEDULE_ACCEPTANCE.csv.
