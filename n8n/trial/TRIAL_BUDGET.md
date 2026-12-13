# 14-day execution plan

| Allocation | Starts |
|---|---:|
| AX-04/05/08/15 daily schedules (4 x 14) | 56 |
| Event-driven operations target (38 x 14) | 532 |
| Operational margin | 12 |
| Testing and demos | 300 |
| Emergency and recovery | 100 |
| Total | 1000 |

The target is 38 event-driven workflow starts per day across integrations. AX-14 claims one email per start. Four published daily schedules can consume up to 56 starts over a full 14 days. Deduct starts already used from their category, then schedule only the runs that occur before the actual expiry.

In production, `PUT /v1/automation/trial-budget` accepts an administrator’s snapshot of the Cloud counter and expiry. Backend-started webhook calls reserve two possible starts each, allowing for the primary workflow and its error workflow. The guard accounts for future scheduled starts and protects the unused emergency allocation. An absent or expired snapshot pauses backend dispatch. Reservations stay recorded after uncertain responses. Reconcile them only against known usage or confirmed non-execution. Manual starts and published schedules outside the backend must be captured in the Cloud reconciliation.

Browser refreshes, database reads, batch CSV scoring and direct Sheets updates consume no n8n runs. The notification worker checks the saved queue before requesting a workflow and leaves queued work in the database when dispatch pauses. AX-13 can send multiple individual alerts during a sweep. Count AX-14 separately per pending email.

Actual Cloud usage, remaining executions and trial expiry require the account’s authoritative values. Record the counter before and after the demonstration, and reconcile daily. The project has no live usage API configured.
