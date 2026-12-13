# AutoraX | Competition and buyer pilot

## Competition walkthrough

Open the competition dashboard, choose Open simulation and enter the local demo credential shown by the launcher. The prepared incident links two sample shipments at DEMO-17 to two downstream shipments. Start with a 48-hour disruption and a 12-hour buffer per step. The modeled delays are 48, 48, 36 and 24 hours.

1. Set the budget to $100 with two available slots at $100 each. The plan can use one slot and saves 24 simulated shipment-hours.
2. Raise the budget to $200. The plan uses both slots and saves 48 shipment-hours. Explain the assumption that expediting changes final delivery independently for each shipment.
3. Choose planner, select Escalate, record a decision note and save. Refresh to show the recorded history. Resolution requires a receipt.

The demo uses fictional orders. It neither measures realized savings nor confirms carrier availability. The local preview starts the website and API. It does not activate n8n schedules.

## Buyer evaluation

Use a fresh pilot preview for each evaluation. Upload Shipment-example.json with Assess and save. The example contains two fictional orders. The current benchmark model ranks the First Class shipment High and the Standard Class shipment Medium. Check the unseen-category warning. Expand the recommendation, review the rationale, and export the page. Re-uploading identical rows preserves the two records. A changed payload using an existing reference should return a conflict.

The pilot accepts an object or an array of 1 to 100 objects up to 2 MB through the browser. A successful row persists independently. Save the per-row messages before leaving the page. The queue export includes only the visible page, up to 20 shipments. Pending recommendations remain advisory. Record buyer decisions in the buyer's existing system during evaluation.

## Local restart on the prepared Windows computer

From the AutoraX project folder, run one command in each PowerShell window. The built frontend and Python environment are already present.

    .\.venv\Scripts\python.exe deploy\local_preview.py competition
    .\.venv\Scripts\python.exe deploy\local_preview.py pilot

Each process prints its own local URL and credentials. Close it with Ctrl+C. Each launch creates a fresh SQLite database under tmp. Prior files remain on disk. Use fictional or approved de-identified evaluation records only. These previews are for local evaluation.

## Before a paid production rollout

- Use a separate database, deployment, managed knowledge storage and distinct generated credentials for each buyer. The pilot profile requires AUTORAX_MODE=pilot, WORKSPACE_PASSWORD and ADMIN_TOKEN of at least 32 characters each, local BM25 retrieval, LLM_PROVIDER=none and blank operational submission and review sync webhook URLs. Run behind HTTPS. Verify database restore and retention controls with the buyer.
- Confirm the buyer's ERP or transport system, shipment identifiers, timestamps, data dictionary, approved integration paths and test environment. Validate import reconciliation and late-arriving corrections. The current pilot reads JSON, with no carrier write-back.
- Compare the benchmark model against the buyer's historical outcomes using a time-separated test set. Agree on high-risk precision, missed delays, alert volume and tolerable review workload. The score is a ranking signal. Collect actual delivery outcomes before reporting savings.
- Establish individual identity, revocation, least-privilege access, audit retention, incident response and support ownership. The current buyer pilot uses a shared operator login in a dedicated deployment.
- Verify recovery, notification and escalation automation against approved test endpoints, including outages, retries, duplicate messages and manual overrides. Require customer sign-off before enabling external actions. The full n8n suite and the updated staged retry flow still need an end-to-end rehearsal.
