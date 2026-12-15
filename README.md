# AutoraX

**A supply-chain control tower for spotting late shipments, comparing recovery options, and keeping customers informed.**

[Open the public demo](https://project-574fr.vercel.app/) · [Operator Control Tower](https://project-574fr.vercel.app/operator) · [Customer tracking](https://project-574fr.vercel.app/track) · [Technical report](https://github.com/Fara7wa7eed/AutoraX/blob/codex/autorax-vercel-backend/docs/AutoraX_Final_Technical_Report.pdf)

## Try it as a public reviewer

The public competition demo opens directly and uses synthetic shipments. **Username and password are both unnecessary** for its operator and customer portals.

| Portal | Start here | What to try |
| --- | --- | --- |
| Operator | [Control Tower](https://project-574fr.vercel.app/operator) | Open an order, inspect its risk and recorded evidence, then compare recovery strategies in Digital Twin. |
| Customer | [Customer tracking](https://project-574fr.vercel.app/track) | Open a sample shipment to see its stage, last recorded location, delivery estimate, and messages. |
## 🚀 Live Demo — AutoraX

**AI-Powered Supply Chain Control Tower**

**Website:** https://project-574fr.vercel.app/

### 🖥️ Operator Portal

**Access:** https://project-574fr.vercel.app/operator

| Field | Credentials |
|---|---|
| Username | `demo.operator.291a607e` |
| Password | `zrZNdrGWVr6aP6PmZAFGm6NcG0Rz2cGMGji57A` |

### 📦 Customer Portal

**Access:** https://project-574fr.vercel.app/track

| Field | Credentials |
|---|---|
| Username | `demo.customer.291a607e` |
| Password | `oiepdyNm4lP4jgOvy_xThLuLEaGG-87S` |

### 🔐 Additional Operator Access

Additional privileged operator credentials =  7027449be258a7865a841fb63eba3f3ba1544856ae6a0b84ac09c1ba1c2be72a.

### 📚 Project Resources

- **Live Website:** https://project-574fr.vercel.app/
- **GitHub Repository:** https://github.com/Fara7wa7eed/AutoraX
- **Project Documentation:** https://drive.google.com/file/d/1DtP42sWRp0yAMeEpbXxDlQbPoD2DvjA-/view
- **Backend API:** https://project-ksmvb.vercel.app/docs
- **Backend Health Check:** https://project-ksmvb.vercel.app/ready


For authorized testing on the newer release, use the [protected operator preview](https://project-574fr-git-codex-autorax-submission-autorax.vercel.app/) or the [protected customer preview](https://project-574fr-git-codex-autorax-submission-autorax.vercel.app/track). The project owner supplies the named operator, assigned customer, and reviewer credentials through the private handover. The Dispatch Desk has its own administrative authorization.

## From shipment to decision

1. **Assess delivery risk.** Import orders or open a stored shipment. The shipped model assigns a risk tier and flags inputs that need manual review.
2. **Compare recovery options.** Review recorded checkpoints and policy guidance, then use the Digital Twin to compare modeled outcomes and costs.
3. **Record a human decision.** An authorized reviewer approves or rejects a recommendation. The system retains the decision and can prepare a planning handoff.
4. **Share shipment updates.** The customer portal shows assigned orders, milestone history, and delivery estimates. Sheets, Telegram, and Gmail workflows support configured operational updates.

The Digital Twin reports simulated outcomes. Recommendations and approvals record planning decisions. Live shipment execution requires a verified fulfillment integration.

## Verified results

| Area | Result |
| --- | --- |
| Hosted demonstration dataset | 50 synthetic orders persisted after redeployment. The deployed model assigned **25 high**, **15 medium**, and **10 low** risk. |
| Tracking | 66 synthetic checkpoint submissions were verified through the backend adapter. |
| Knowledge | 20 approved demonstration policies. Hosted BM25 retrieval returned source citations and enforced audience boundaries in the customer tests. |
| Access | Two synthetic customer accounts could read their own orders. Cross-account requests returned 404. |
| Automated checks | 186 backend tests and 8 browser tests passed, with 7 backend skips and 1 browser skip. |

The [acceptance matrix](https://github.com/Fara7wa7eed/AutoraX/blob/codex/autorax-vercel-backend/docs/FINAL_ACCEPTANCE.md) records provider and integration limitations. Live OpenAI embeddings, external notification receipts, and the full Sheets-to-tracking flow still require verification. The public competition demo and the protected deployment use separate access paths.

## Architecture and source

**React + TypeScript → FastAPI → Supabase PostgreSQL.** FastAPI runs the shipped ML model, Python policy retrieval, and recovery logic. Approved knowledge uses pgvector where available and BM25 for lexical retrieval. Vercel hosts the frontend and API. n8n coordinates operational workflows.

| Resource | Location |
| --- | --- |
| Frontend and Playwright tests | [Frontend branch](https://github.com/Fara7wa7eed/AutoraX/tree/codex/autorax-submission/frontend) |
| API, database migrations, ML artifacts | [Backend branch](https://github.com/Fara7wa7eed/AutoraX/tree/codex/autorax-vercel-backend) |
| 20 maintained n8n workflows | [Release exports](https://github.com/Fara7wa7eed/AutoraX/tree/codex/autorax-vercel-backend/n8n/trial/workflows) |
| Downloaded live AX-12 copy | [Sanitized n8n download](https://github.com/Fara7wa7eed/AutoraX/tree/codex/autorax-vercel-backend/n8n/trial/downloaded) |
| Synthetic orders and checkpoint templates | [Demo inputs](https://github.com/Fara7wa7eed/AutoraX/tree/codex/autorax-vercel-backend/data/demonstration) |
| Synthetic policies | [Policy library](https://github.com/Fara7wa7eed/AutoraX/tree/codex/autorax-vercel-backend/knowledge/demonstration) |
| Deployment and workflow setup | [Deployment guide](https://github.com/Fara7wa7eed/AutoraX/blob/codex/autorax-vercel-backend/DEPLOY_TONIGHT.md) · [Activation matrix](https://github.com/Fara7wa7eed/AutoraX/blob/codex/autorax-vercel-backend/docs/workflow-production-matrix.md) |
| Hosted backend | [Readiness endpoint](https://project-ksmvb.vercel.app/ready) |

## Run locally

Use Python 3.13 and Node.js. Check out the backend and frontend release branches in separate directories to use the latest code from both.

**Backend** · From the backend release checkout, run:

```powershell
py -3.13 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt pytest
Set-Location backend
& ..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

**Frontend** · From the frontend release checkout, in a second terminal:

```powershell
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open [localhost:5173](http://localhost:5173/). Vite proxies API calls to port 8000 for local development. For a hosted frontend, configure `VITE_API_BASE` for that environment. The API uses SQLite by default for a local run. Deployment-specific configuration, secret names, and validation steps are in the deployment guide.
