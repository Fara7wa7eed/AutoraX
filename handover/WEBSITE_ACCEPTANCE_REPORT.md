# AutoraX website acceptance

The updated native Windows preview is http://127.0.0.1:60126/. It uses a fresh sample SQLite database and a separate frontend build. The previous preview and native candidate ZIP were preserved. Docker runtime is excluded.

## Verified

- TypeScript compilation and Vite build passed.
- Backend regression passed with 183 tests and one existing Pydantic schema warning.
- Edge opened the 13 operator destinations at 1440 pixels and the eight customer destinations at 390 pixels. Screenshots are in `website-acceptance/`.
- Operator and administrator credentials unlocked the applicable pages. The browser did not submit production mutations.
- Customer account sign-in displayed only the two authorized sample orders. Sign-out worked, and a private link still opened a different sample order while preserving the selected tracking view. Arabic switched the customer interface to right-to-left.
- Existing dispatch remains at `/operator`. All Orders, Priority Center, Supply Chain, AI Copilot, Communications and Incident Center have their own routes. The customer portal uses persistent view URLs within an active session.

## Open acceptance

The screenshots establish navigation, page rendering and the interactions listed above. Full page-by-page functional acceptance still needs order mutations, recovery decisions and execution receipts, support escalation, persistent notification read state, complete account controls and operator localization. AI, Gmail, Telegram, Qdrant and Google Sheets need provider-backed verification. The current preview runs with external AI disabled and does not verify n8n schedules. The final ZIP, refreshed bilingual handover and standalone presentation are pending. See the master requirements and workflow capability matrices for traceability.

## Candidate package

The separate AutoraX-2-website-preview.zip contains the updated site, the 22 browser screenshots, the audit matrices and 31 workflow exports. The exact ZIP passed extraction, native startup, authenticated route and JavaScript asset checks, and a sample order API request. All packaged workflow exports matched their source files byte for byte.

Additional Edge interactions passed for order search, overdue filtering, checkpoint filtering, email reconciliation panel access, session notification read state, the customer assistant response path, and creation of a local support ticket.

## Customer checkpoint chart and workflow evidence

The current preview is http://127.0.0.1:64804/. Edge passed all 21 destination checks again and verified that selecting the Shipping bar filters only the signed-in account’s displayed orders, with Clear filter restoring the account list. TypeScript and Vite passed. The chart and navigation work in the customer’s English and Arabic layouts.

Native n8n imported all 31 exports and completed WF-21 and WF-22 manually against isolated fixtures. N8N_SCHEDULE_ACCEPTANCE.csv inventories 16 schedule triggers and separates settings, manual executions and observed schedules. WF-13 has 08:00 Africa/Cairo configured. Actual scheduled firing and Gmail delivery remain open.
