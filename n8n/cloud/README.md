# AutoraX on n8n Cloud

WF-17 runs CSV batches and WF-19 saves results on the AutoraX backend. These imports use n8n HTTP Header Auth credentials and have no dependency on self-hosted n8n environment variables.

Replace `https://autorax.example.invalid` in the HTTP Request nodes with the approved AutoraX HTTPS API URL. Select a Header Auth credential named for AutoraX with header `X-Admin-Token` and the backend's configured token. Restrict network access at the API gateway as well. Some AutoraX routes currently accept requests without an application token, so forwarding the entire localhost service directly would expose order data and controls.

Keep the local WF-17 paused when Cloud WF-17 takes over. For the Automation page button, set `N8N_ORDER_PROCESSING_WEBHOOK_URL` on the backend to the published Cloud production webhook. Before enabling the schedule, verify that a Cloud archive run works and that the CSV cursor is the expected one.

The archive stays on the AutoraX backend. The other workflow exports remain in `../workflows/` and need separate migration for settings and credentials such as Telegram, Gmail, Google Drive, OpenAI, and Qdrant.
