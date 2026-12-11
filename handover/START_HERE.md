# AutoraX start here

AutoraX is a shipment operations workspace. It connects order intake, reported shipment movements, overdue classification, recovery approval, customer notices and management reporting.

## Start the Windows preview

Open PowerShell in the extracted autorax directory. Use Python 3.13 and the supplied dependency manifest.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe deploy\local_preview.py --sandbox-source
```

The source package includes the verified frontend build. For a source rebuild, install frontend dependencies from package-lock.json and run npm run build inside frontend. Open the URL printed by the launcher. Use the operator username and credentials in that same private terminal. Open /track from a separate browser session with a generated sample tracking code.

The preview creates a fresh SQLite database. It uses synthetic sample orders and synthetic data fixtures when the larger benchmark packs are absent. Real integrations require owner approval, credentials and mapped source records. Refer to docs/sandbox-source.md for a native scheduled source demonstration.

## Demonstrate the lifecycle

1. Start at Welcome and enter Dispatch. Filter by overdue priority and open a shipment.
2. Run WF-27 with the sandbox feed and watch the same checkpoint change in both the dispatch and customer screens. Explain that the original promise is retained when the estimate changes.
3. Open Recommendations and compare the Digital Twin alternatives. The table reports simulation costs and outcomes. Select an eligible operational strategy and approve it with an authorized reviewer credential. The action is stored in the handoff processed by WF-21.
4. Record the sandbox outcome and check the customer notice. Inspect the email outbox and show how an uncertain provider result is held for human reconciliation. Consult the isolated rehearsal evidence before discussing verification.
5. Open the customer view in Arabic, ask about the current checkpoint, and send a support request. Open the support queue in Recommendations and acknowledge the request.
6. Close with the 08:00 Africa/Cairo briefing and its delivery dependencies. Explain which provider and on-site integration steps still need credentials.

## Guides

- FULL_PROJECT_HANDOVER.md explains architecture and operating boundaries.
- WEBSITE_USER_GUIDE.md covers the main views in English and Egyptian Arabic.
- WORKFLOW_GUIDE.md and WORKFLOW_INVENTORY.csv list the actual exports and connections.
- API_REFERENCE.csv indexes declared API handlers.
- IMPLEMENTATION_CHECKLIST.md and PROGRESS.md distinguish tested local features, sandbox rehearsals, deployment, and remaining work.
