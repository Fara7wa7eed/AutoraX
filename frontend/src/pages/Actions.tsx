import SupportQueue from "./SupportQueue";
import StrategyLab from "./StrategyLab";
import { useContext, useState } from "react";
import { ReviewerCredentialRequired } from "../demo";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError, type Recommendation, type RecommendationRow } from "../api/client";
import { PageHeader, View, fmtDate, orderName } from "../components";
import { useApi } from "../hooks";
import { RecommendationCard } from "./EventDetail";

interface TwinStrategy { strategy_id: string; service_level_pct_mean: number; total_cost_usd_mean: number;
  unmet_units_mean: number; service_gap_vs_ref: number; max_recovery_days_mean?: number | null }
interface TwinApproval { recommendation_id: string; scenario_id: string; status: string; reviewer: string | null;
  review_reason: string | null; created_at: string; payload: { summary: string; selected_strategy_id?: string;
    selected_strategy_reason?: string; digital_twin: { best_simulated_strategy: string; ranking: TwinStrategy[] };
    knowledge_evidence: { document_name: string; rule_id: string | null; version: string; excerpt: string }[];
    missing_information: string[]; assumptions: string[]; requires_human_approval: boolean; execution_performed: boolean } }

function ReviewForm({ id, operational, actions, onDone }: {
  id: string; operational: boolean; actions: Recommendation["recommended_actions"]; onDone: (message: string) => void
}) {
  const requireCredential = useContext(ReviewerCredentialRequired) || operational;
  const [actionIndex, setActionIndex] = useState(0);
  const [reviewer, setReviewer] = useState("");
  const [credential, setCredential] = useState("");
  const [reason, setReason] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  async function decide(decision: "approved" | "rejected") {
    if (requireCredential && !credential) return setErr("Enter your reviewer credential.");
    if (!requireCredential && !reviewer.trim()) return setErr("Enter your name so the decision is attributed.");
    if (decision === "rejected" && !reason.trim()) return setErr("A rejection needs a reason.");
    setSaving(true);
    setErr(null);
    try {
      const saved = await api<{ follow_up_status: string }>(`/v1/recommendations/${id}/reviews?action_index=${actionIndex}`, { method: "POST",
        headers: requireCredential ? { "X-Reviewer-Token": credential } : {},
        json: { reviewer: requireCredential ? "authenticated" : reviewer.trim(), decision, reason: reason.trim() || null } });
      const next = saved.follow_up_status === "sandbox_queued" ? "The sandbox fulfillment request is queued." : saved.follow_up_status === "triggered"
        ? "n8n accepted the planning handoff."
        : saved.follow_up_status === "unavailable"
          ? "n8n could not be reached. The planner can follow up from the order."
          : "No n8n handoff is configured. The planner can follow up from the order.";
      onDone(decision === "approved" ? `Approval saved. ${next} The delivery result is recorded separately.` : "Rejection saved.");
    } catch (e) {
      setErr((e as ApiError).message);
    } finally { setSaving(false); }
  }
  return (
    <aside className="card review-form" aria-label="review decision">
      <h2>Your decision</h2>
      {operational && <label className="field">Recovery action<select value={actionIndex} onChange={e=>setActionIndex(Number(e.target.value))}>
        {actions.map((action,index)=><option key={index} value={index}>{action.action.toLowerCase().replace(/_/g," ")}</option>)}
      </select>{actions[actionIndex]?.rationale}</label>}
      {requireCredential ? <label className="field">Reviewer credential<input type="password" autoComplete="off" value={credential} onChange={(e) => setCredential(e.target.value)} /></label> : (<label className="field" htmlFor={`rev-${id}`}>Reviewer<input id={`rev-${id}`} value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Full name" /></label>)}
      <label className="field" htmlFor={`why-${id}`}>Reason<textarea id={`why-${id}`} rows={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Required when rejecting" /></label>
      <div className="btns">
        <button className="btn" disabled={saving} onClick={() => void decide("approved")}>{saving ? "Saving…" : "Approve recommendation"}</button>
        <button className="btn danger" disabled={saving} onClick={() => void decide("rejected")}>{saving ? "Saving…" : "Reject recommendation"}</button>
      </div>
      {err && <span className="small" style={{ color: "var(--bad)" }}>{err}</span>}
      <p className="muted small" style={{ margin: 0 }}>Approval saves your decision and starts a planning handoff when n8n is connected. The delivery result is recorded separately on the order.</p>
    </aside>
  );
}

const STRATEGY_NAMES: Record<string, string> = {
  "STRAT-00": "No additional action", "STRAT-01": "Alternate supplier", "STRAT-02": "Expedite open orders",
  "STRAT-03": "Increase buffer stock", "STRAT-04": "Split sourcing",
  "STRAT-05": "Faster warehouse replenishment", "STRAT-06": "Alternate supplier + buffer",
};
const dollars = (v: number) => `$${Math.round(v).toLocaleString()}`;
const STRATEGY_GUIDANCE: Record<string, { does: string; fit: string }> = {
  "STRAT-00": { does: "Continue with the current plan.", fit: "A useful baseline when extra recovery action may not be needed." },
  "STRAT-01": { does: "Move affected supply to an alternate supplier.", fit: "May help during supplier disruption; alternate capacity is assumed." },
  "STRAT-02": { does: "Expedite configured open orders.", fit: "May improve replenishment speed; faster supply is a simulation assumption." },
  "STRAT-03": { does: "Increase the planned buffer for affected products.", fit: "May reduce shortfalls if stock is available; availability is not verified." },
  "STRAT-04": { does: "Share sourcing between primary and alternate suppliers.", fit: "May spread supplier exposure; alternate capacity is assumed." },
  "STRAT-05": { does: "Use a faster configured warehouse replenishment path.", fit: "May help for warehouse delays when the modeled path is feasible." },
  "STRAT-06": { does: "Combine alternate sourcing with additional buffer stock.", fit: "May reduce shortfalls when both options are feasible; capacity is assumed." },
};

function TwinReviewForm({ record, onDone }: { record: TwinApproval; onDone: () => void }) {
  const requireCredential = useContext(ReviewerCredentialRequired);
  const { id, payload } = { id: record.recommendation_id, payload: record.payload };
  const [reviewer, setReviewer] = useState("");
  const [reason, setReason] = useState("");
  const [strategy, setStrategy] = useState(payload.selected_strategy_id ?? payload.digital_twin.best_simulated_strategy ?? "");
  const [err, setErr] = useState<string | null>(null);
  const [followUp, setFollowUp] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  async function decide(decision: "approved" | "rejected") {
    if (!reviewer.trim()) return setErr(requireCredential ? "Enter your reviewer credential." : "Enter your name so the decision is attributed.");
    if (decision === "rejected" && !reason.trim()) return setErr("A rejection needs a reason.");
    if (decision === "approved" && !strategy) return setErr("Choose one strategy before approving.");
    setSaving(true);
    setErr(null);
    try {
      const saved = await api<{ follow_up_status: string }>(`/v1/disruptions/recommendations/${encodeURIComponent(id)}/review`, { method: "POST",
        headers: requireCredential ? { "X-Reviewer-Token": reviewer } : {},
        json: { reviewer: requireCredential ? "authenticated" : reviewer.trim(), decision, reason: reason.trim() || null,
          selected_strategy_id: decision === "approved" ? strategy : undefined } });
      setFollowUp(decision === "approved" ? saved.follow_up_status : "Decision recorded.");
      onDone();
    } catch (e) { setErr((e as ApiError).message); }
    finally { setSaving(false); }
  }
  const rows = payload.digital_twin.ranking;
  const best = payload.digital_twin.best_simulated_strategy;
  const noAction = rows.find((item) => item.strategy_id === "STRAT-00");
  return <div className="stack" style={{ gap: 8 }}>
    <div className="table-wrap"><table>
      <thead><tr><th>Strategy and trade-offs</th><th className="num">Delivery coverage</th><th className="num">Estimated cost</th><th className="num">Recovery time</th><th>Choose</th></tr></thead>
      <tbody>{rows.map((option) => {
        const guidance = STRATEGY_GUIDANCE[option.strategy_id];
        const coverageChange = noAction ? option.service_level_pct_mean - noAction.service_level_pct_mean : null;
        const costChange = noAction ? option.total_cost_usd_mean - noAction.total_cost_usd_mean : null;
        const daysChange = noAction && option.max_recovery_days_mean != null && noAction.max_recovery_days_mean != null
          ? option.max_recovery_days_mean - noAction.max_recovery_days_mean : null;
        const name = STRATEGY_NAMES[option.strategy_id] ?? "Other available strategy";
        return <tr key={option.strategy_id} className={`${option.strategy_id === strategy ? "chosen " : ""}${option.strategy_id === best ? "selected" : ""}`}>
          <td className="strategy-description"><b>{name}</b>
            {option.strategy_id === best && <span className="pill sim">Recommended by simulation</span>}
            <span>{guidance?.does ?? "Changes the planned response for this scenario."}</span>
            <small>{guidance?.fit ?? "Review the estimate and assumptions before choosing."}</small>
            <small><b>Trade-off:</b> {costChange == null ? "Cost comparison unavailable." : costChange > 0
              ? `Estimated ${dollars(costChange)} more than taking no extra action.` : costChange < 0
                ? `Estimated ${dollars(Math.abs(costChange))} less than taking no extra action.` : "Same estimated cost as taking no extra action."}
              {daysChange == null ? " Recovery-time comparison unavailable." : daysChange < 0
                ? ` About ${Math.abs(daysChange).toFixed(1)} fewer modeled recovery days.` : daysChange > 0
                  ? ` About ${daysChange.toFixed(1)} more modeled recovery days.` : " Same modeled recovery time."}</small>
          </td>
          <td className="num">{Number.isFinite(option.service_level_pct_mean) ? `${option.service_level_pct_mean.toFixed(1)}%` : "Unavailable"}
            <small className="muted" style={{ display: "block" }}>{coverageChange == null ? "change unavailable" : `${coverageChange > 0 ? "+" : ""}${coverageChange.toFixed(1)} points vs no action`}</small></td>
          <td className="num">{Number.isFinite(option.total_cost_usd_mean) ? dollars(option.total_cost_usd_mean) : "Unavailable"}
            <small className="muted" style={{ display: "block" }}>simulated estimate</small></td>
          <td className="num">{option.max_recovery_days_mean == null ? "Unavailable" : `${option.max_recovery_days_mean.toFixed(1)} days`}</td>
          <td><label className="field"><input type="radio" name={`strategy-${id}`} value={option.strategy_id}
            checked={strategy === option.strategy_id} onChange={() => setStrategy(option.strategy_id)} /> Select</label></td>
        </tr>;
      })}</tbody>
    </table></div>
    <p className="muted small" style={{ margin: 0 }}>The recommendation compares simulated delivery coverage first, then estimated cost. Figures describe this scenario only; they are not live availability, delivery commitments, or incurred costs.</p>
    <label className="field">{requireCredential ? "Reviewer credential" : "Reviewer"}
      <input type={requireCredential ? "password" : "text"} autoComplete="off" value={reviewer} onChange={(e) => setReviewer(e.target.value)} /></label>
    <label className="field">Decision note<textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Required when rejecting" /></label>
    <div className="btns"><button className="btn" disabled={saving} onClick={() => void decide("approved")}>{saving ? "Saving decision…" : `Confirm ${STRATEGY_NAMES[strategy] ?? "selected strategy"} for planning`}</button>
      <button className="btn danger" disabled={saving} onClick={() => void decide("rejected")}>Reject recommendation</button></div>
    {err && <span className="small" style={{ color: "var(--bad)" }}>{err}</span>}
    {followUp && <span className="small" role="status">Approval recorded. n8n follow-up: {followUp.replace(/_/g, " ")}. No shipment change was executed.</span>}
    <p className="muted small" style={{ margin: 0 }}>Approval records your selected strategy for planning only; it does not execute shipment changes.</p>
  </div>;
}

export default function Actions({ onChange }: { onChange: () => void }) {
  const [params, setParams] = useSearchParams();
  const [notice, setNotice] = useState("");
  const status = params.get("status") ?? "pending_review";
  const q = useApi<RecommendationRow[]>(`/v1/recommendations?status=${status}`, 30_000);
  const twin = useApi<{ recommendations: TwinApproval[] }>(`/v1/disruptions/recommendations?status=${status}`, 30_000);
  const done = () => { q.reload(); twin.reload(); onChange(); };
  return (
    <>
      <PageHeader eyebrow="Order planning" title="Recommendations and decisions"
        sub="Review shipment recommendations and Digital Twin scenario options here. Approval records a decision and may trigger a planning follow-up; it does not execute a shipment change." />
      {notice && <p className="toast ok" role="status">{notice}</p>}
      <div className="seg" role="group" aria-label="review status" style={{ justifySelf: "start" }}>
        {["pending_review", "approved", "rejected"].map((s) => (
          <button key={s} aria-pressed={s === status} onClick={() => setParams({ status: s })}>{s.replace("_", " ")}</button>
        ))}
      </div>
      <section className="card" style={{ marginTop: 16, marginBottom: 16 }}>
        <div className="card-head"><h2>Disruption recovery options</h2><span className="card-note">Scenario estimates · planner review</span></div>
        {twin.error && <p className="small" style={{ color: "var(--bad)" }}>{twin.error.message}</p>}
        {twin.data?.recommendations.length ? <div className="stack">
          {twin.data.recommendations.map((r) => <article className="stat" key={r.recommendation_id}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
              <b>Supply plan</b><span className={`pill ${r.status === "pending_review" ? "sim" : "replay"}`}>{r.status.replace(/_/g, " ")}</span>
              <span className="muted small">{fmtDate(r.created_at)}</span>
            </div>
            <p>{r.payload.summary}</p>
            <p className="small muted">Recommended option: {STRATEGY_NAMES[r.payload.digital_twin.best_simulated_strategy] ?? "See the compared options below"}. Choose any available option before confirming.</p>
            <div className="rules">{r.payload.knowledge_evidence.map((e, i) => <span className="rule" key={`${e.document_name}-${i}`}>
              {e.document_name}</span>)}</div>
            {r.payload.missing_information.map((m) => <p className="small" key={m} style={{ color: "var(--bad)" }}>{m}</p>)}
            {r.payload.assumptions.map((a) => <p className="small muted" key={a}>{a}</p>)}
            {r.payload.selected_strategy_id && <p className="small">Selected option: <b>{STRATEGY_NAMES[r.payload.selected_strategy_id] ?? "Selected strategy"}</b></p>}
            {r.status === "pending_review" && <TwinReviewForm record={r} onDone={done} />}
            {r.reviewer && <p className="small muted">Reviewed by {r.reviewer}{r.review_reason ? ` · ${r.review_reason}` : ""}</p>}
          </article>)}
        </div> : <p className="muted small">No Digital Twin recommendations in this queue state.</p>}
      </section>
      <StrategyLab/>
      <SupportQueue/>
      <View q={q} empty={(d) => d.length === 0}
            emptyText={<><b>{status === "pending_review" ? "Review queue is clear" : `No ${status.replace(/_/g, " ")} recommendations yet`}</b>High delivery-risk suggestions arrive after incoming test-order processing or assessment of a user-entered order.</>}>
        {(rows) => (
          <div className="stack">
            {rows.map((r) => (
              <article key={r.recommendation_id} className="action-item stack" style={{ gap: 8 }}>
                <div style={{ margin: 0, display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                  <span className="pill">{r.order_context?.data_class === "operational_input" ? "User-entered order" : r.order_context?.data_class === "synthetic_test" ? "Synthetic test order" : "Incoming CSV test order"}</span>
                  <b>{orderName(r.order_context?.order_name, r.order_context?.category, r.order_context?.destination)}</b>
                  {r.order_context?.destination && <span className="muted small">{r.order_context.destination}</span>}
                  <Link to={`/events/${encodeURIComponent(r.event_id)}`}>Open order details</Link>
                  <span className="muted small">created {fmtDate(r.created_at)}</span>
                </div>
                <div className={r.status === "pending_review" ? "review-row" : ""}>
                  <RecommendationCard rec={r.payload as unknown as Recommendation} status={r.status} />
                  {r.status === "pending_review" && <ReviewForm actions={(r.payload as unknown as Recommendation).recommended_actions ?? []} operational={r.order_context?.data_class === "operational_input"} id={r.recommendation_id} onDone={(message) => { setNotice(message); done(); }} />}
                </div>
              </article>
            ))}
          </div>
        )}
      </View>
    </>
  );
}
