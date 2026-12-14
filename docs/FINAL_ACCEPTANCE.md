# Live acceptance record

Observed 14 December 2026, Cairo. The backend candidate served commit `11aeb2cd130671d834aedf6b9277884715c4a488`. Frontend preview source `39a5b7ce191f87e7fbd995687611da6cbfe4b1ac` was pushed and its operator and customer form changes were observed through the preview. The public site is the previous release.

| Check | Expected | Actual | Result |
|---|---|---|---|
| Vercel readiness | Ready with PostgreSQL and pgvector | HTTP 200 at the backend SHA above | Passed |
| Operator preview sign-in | Named credential form with feedback and reveal control | Live operator form rendered, password toggled, invalid login showed a visible error | Passed |
| Operator API session | Authentication and revocation | Rotated demonstration credential authenticated, then logged-out session returned 401 | Passed |
| Customer preview | Named login and operator navigation | Live customer form rendered, reveal and operator portal controls were present, and the card fit a 390 px viewport | Passed |
| Customer ownership | Two actual synthetic accounts cannot read the other account’s order | Both own requests passed; both cross-account requests returned 404, both logged-out requests returned 401 | Passed |
| Synthetic order intake | Exactly 50 distinct, labeled fixtures | 50 stored, all present in live dispatch list, five replayed as already saved | Passed |
| Real model scoring | Risk distribution computed by the hosted artifact | 25 high, 15 medium, 10 low | Passed |
| Source checkpoint intake | 66 normalized fixture checkpoints through the supported HTTPS adapter | 66 accepted or already recorded; two customer histories each contained the initial event and a checkpoint | Passed |
| Synthetic knowledge approval | 20 approved demonstration policies | 17 operator policies and 3 customer policies, ingested through the API | Passed |
| Document retrieval and citations | Approved, relevant excerpts when available | Supplier switching, high-risk escalation, expedited shipping and checkpoint questions returned citations. Unsupported question returned no citations. | Passed |
| Audience isolation | Customer policy citations contain only eligible customer sources | Tested through each synthetic customer session; both cited the customer compensation policy | Passed |
| Vector provider | Live embeddings and semantic query | pgvector present; OpenAI readiness HTTP 503. Previous provider log showed HTTP 429. | Blocked |
| Scenario and incident endpoints | Authorized read and bounded simulation | Both returned HTTP 200. HOSTED CASE-001 ran at four replications, ranked seven strategies, and returned STRAT-04 as the best simulated outcome. | Passed |
| Review decision | Assigned reviewer approval and authoritative handoff read | AX-SYNTH-035 scored 0.83273. Missing reviewer token returned 401; authenticated approval returned 201 and `execution_performed=false`. Approved planning returned 200, while external follow-up reported unavailable. | Partial |
| Order-specific simulation and decision | Verified order-to-scenario crosswalk | Order evidence UI added. CASE-001 is a benchmark comparison with no approved crosswalk to AX-SYNTH-035. | Blocked |
| Invalid CSV | Missing required columns rejected | Hosted CSV preview returned HTTP 422 | Passed |
| Native Sheets integration | Correct worksheet, credentials, append-only intake and provider evidence | Published native workflow observed; target and live movement from Sheets not proven. The final export uses row-added mode and five-minute checks. | Blocked |
| Gmail and Telegram | Controlled recipient, provider receipt and persisted delivery | Published workflows observed; verified controlled provider receipts unavailable | Blocked |
| n8n ledger | Current executions and expiry reconciled | Workspace banner showed 0/1,000 used and 14 days left; backend guard showed no authoritative saved snapshot | Partial |
| Backend automated suite | Backend regression checks | 186 passed, 7 skipped, one existing Pydantic warning | Passed with skips |
| Browser regression suite | Local Chromium checks | 8 passed, 1 competition-profile test skipped | Passed with skips |
| Production promotion | Required live acceptance green | Public site preserved as rollback; remaining dependencies above prevent promotion | Blocked |

## Workspace activation observed

The workspace list showed published AX-01 through AX-15, with AX-12 labeled “Google Sheets Checkpoint Intake - Live.” Unpublished duplicate drafts of AX-01 and AX-07 also appeared. AX-16, AX-17, AX-19, and AX-20 appeared unpublished. AX-18 was absent from the observed list and is included only as an archival export. Publication does not establish correctly bound credentials or successful delivery.

## Operator handover

Open the protected preview for named operator or customer access. The rotated operator password and two limited synthetic customer logins are in the local private handover file. Assign each judge the minimum role required. The dispatch desk’s separate privileged token must stay with authorized administrators. Never include any secret in the public delivery package.
