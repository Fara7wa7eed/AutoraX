import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError, type EventDetail, type Recommendation, type Review } from "../api/client";
import { useModel } from "../App";
import { DataMode, Icon, PageHeader, StatusPill, View, fmtDate, orderName } from "../components";
import { useApi } from "../hooks";

interface Outcome { outcome: string; source: string; closed_at: string; note: string | null }
const ACTION_LABELS: Record<string, string> = {
  PRIORITISE: "Prioritise this order", UPGRADE_MODE: "Use a faster shipping method", RESOURCE_SPLIT: "Split available resources",
  CUSTOMER_NOTICE: "Contact the customer", REMEDY_OFFER: "Offer a remedy", NO_ACTION: "No additional action",
};

function scheduleDate(value: string, days: number) {
  const date = new Date(value);
  date.setDate(date.getDate() + days);
  return fmtDate(date.toISOString());
}

function humanize(value: string) {
  return value.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

const FACTOR_LABELS: Record<string, string> = {
  shipping_mode: "Shipping method", customer_segment: "Customer group", order_region: "Destination region",
  product_price: "Item price", item_quantity: "Order quantity", scheduled_shipping_days: "Shipping schedule",
};

function tierOf(score: number, mode: string, thresholds?: Record<string, Record<string, number>>) {
  if (!thresholds) return null;
  const t = thresholds[mode] ?? thresholds.default;
  return score >= t.high ? "HIGH" : score >= t.medium ? "MEDIUM" : "LOW";
}

function DetailGroup({ title, fields }: { title: string; fields: [string, React.ReactNode][] }) {
  return <section className="order-facts"><h2>{title}</h2><dl>
    {fields.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value ?? "Unavailable"}</dd></div>)}
  </dl></section>;
}

function activityTime(value: string) {
  const zoned = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value : `${value}Z`;
  return <time dateTime={zoned} title={zoned}>{new Intl.DateTimeFormat(undefined, {
    month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit",
    second: "2-digit", timeZoneName: "short",
  }).formatToParts(new Date(zoned)).map((part) => part.type === "second"
    ? `${part.value}.${String(new Date(zoned).getMilliseconds()).padStart(3, "0")}` : part.value).join("")}</time>;
}

function readable(value: string) {
  return value.replace(/\s*\((?:LD-\d+|S\d+|APPX-[A-Z])(?:\s*[,/]\s*(?:LD-\d+|S\d+|APPX-[A-Z]))*\)/g, "")
    .replace(/the approved LD-12 template/gi, "the approved message below")
    .replace(/manual review \(LD-17\)/gi, "manual review")
    .replace(/demo parameter value/gi, "configured review interval");
}

function RecoveryTimeline({ id, eventId }: { id: string; eventId: string }) {
  const history=useApi<{entries: {at:string;action:string;actor:string;reference:string}[]}>(
    "/v1/recovery/shipments/"+encodeURIComponent(eventId)+"/timeline",15000);
  const q = useApi<{ reviewer_id: string | null; deadline: string; state: string;
    timeline: { at: string; action: string; actor: string }[];
    handoff: { receipt: string | null; state: string; outcome: string | null; approved_action?: {action:string} } | null }>(
      "/v1/recovery/cases/" + encodeURIComponent(id), 15000);
  return <section className="card"><h2>Recovery timeline</h2><View q={q}>{(c) => <>
    <p>{c.reviewer_id ?? "Awaiting assignment"} · Approval due {fmtDate(c.deadline)} · {c.state}</p>
    <View q={history}>{({entries}) => <ol>{entries.map((entry,index) =>
      <li key={index}><time dateTime={entry.at}>{fmtDate(entry.at)}</time> · {entry.action} · {entry.actor}</li>)}</ol>}</View>
    {c.handoff && <p>Sandbox fulfillment · {c.handoff.approved_action?.action?.replace(/_/g, " ") ?? "Approved action"} · {c.handoff.state} · {c.handoff.receipt ?? "Awaiting receipt"}
      {c.handoff.outcome && " · Simulated outcome: " + c.handoff.outcome}</p>}
  </>}</View></section>;
}

export function RecommendationCard({ rec, status }: { rec: Recommendation; status?: string }) {
  return (
    <section className="card rec">
      <div className="card-head">
        <h2>Recommended actions {status && <StatusPill status={status} />}</h2>
      </div>
      <p style={{ margin: "0 0 4px", fontSize: 14.5 }}>{/\bHIGH\b/i.test(rec.risk_summary)
        ? "This order needs prompt review because it has a high risk of delay."
        : "Review the suggested actions and confirm the missing information before recording a decision."}</p>
      <h3>Suggested next steps</h3>
      <ol className="actions">
        {rec.recommended_actions.map((a, i) => (
          <li key={i}>
            <div>
              <div className="a-head">
                <span className="a-name">{ACTION_LABELS[a.action] ?? "Review this option"}{a.target_mode ? ` · ${humanize(a.target_mode)}` : ""}</span>
              </div>
              <div style={{ color: "var(--ink-2)" }}>{readable(a.rationale)}</div>
              {a.notice_text && <blockquote>{a.notice_text}</blockquote>}
            </div>
          </li>
        ))}
      </ol>
      <div className="grid-2" style={{ marginTop: 4 }}>
        <div>
          <h3>Why this was flagged</h3>
          <ul className="factor-list">{rec.likely_contributing_factors.map((f, i) => (
            <li key={i}><span className={`pill ${f.status === "observed" ? "good" : "warn"}`}>{f.status === "observed" ? "From order details" : "Possible factor"}</span>
              <b>{FACTOR_LABELS[f.factor] ?? humanize(f.factor)}: {f.value}</b><span className="muted small">{readable(f.note)}</span></li>))}</ul>
          {rec.required_follow_up.length > 0 && <><h3>Follow-up</h3><ul className="checklist">{rec.required_follow_up.map((x, i) => <li key={i}>{readable(x)}</li>)}</ul></>}
        </div>
        <div>
          {rec.missing_information.length > 0 && <><h3>What to verify</h3><ul className="checklist">{rec.missing_information.map((x, i) => <li key={i}>{readable(x)}</li>)}</ul></>}
          <p className="muted small" style={{ marginTop: 10 }}>Planning suggestions require human review. They do not change an order or contact a carrier.</p>
        </div>
      </div>
    </section>
  );
}

export default function EventDetailPage() {
  const { id = "" } = useParams();
  const model = useModel();
  const q = useApi<EventDetail>(`/v1/events/${encodeURIComponent(id)}`, 15_000);
  const out = useApi<Outcome>(`/v1/events/${encodeURIComponent(id)}/outcome`, 15_000);
  const recommendationId = q.data?.recommendations[0]?.recommendation_id;
  const approved = q.data?.recommendations[0]?.status === "approved";
  const handoff = useApi<{ status: string; stage: string; finished_at: string | null }>(
    approved && recommendationId ? `/v1/workflows/${encodeURIComponent(`approval-followup:${recommendationId}`)}` : null, 15_000);
  const reviewTrail = useApi<Review[]>(recommendationId ? `/v1/recommendations/${encodeURIComponent(recommendationId)}/reviews` : null, 15_000);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [realOutcome, setRealOutcome] = useState("delivered_on_time");

  async function act(fn: () => Promise<unknown>, done: string) {
    setBusy(true);
    setMsg(null);
    try {
      await fn();
      setMsg({ ok: true, text: done });
      q.reload();
      out.reload();
    } catch (e) {
      const err = e as ApiError;
      const req = (err.details as { required_response?: string } | undefined)?.required_response;
      setMsg({ ok: false, text: `${err.message}${req ? ` — ${req}` : ""}` });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <p style={{ margin: 0 }}><Link to="/queue" className="small">← Risk queue</Link></p>
      <View q={q}>
        {(d) => {
          const pred = d.predictions[0];
          const f = d.event.features as Record<string, string | number>;
          const mode = String(f.shipping_mode ?? "");
          const tier = pred ? tierOf(pred.risk_score, mode, model?.thresholds) : null;
          const rec = d.recommendations[0];
          const orderId = d.event.source_record_id || d.event.event_id;
          const orderTitle = orderName(String(f.product_name || f.order_name || ""), String(f.category_name ?? ""), String(f.order_region || f.market || ""));
          const orderStatus = ({ pending: "Awaiting assessment", predicted: "Assessed", analyzed: "Recommendation ready",
            failed: "Assessment needs retry", quarantined: "Needs information review" } as Record<string, string>)[d.event.status] ?? "In review";
          const lastReview = reviewTrail.data?.[reviewTrail.data.length - 1];
          return (
            <div className="stack">
              <PageHeader eyebrow="Shipment monitoring" title={orderTitle} badge={<DataMode mode={d.event.data_class === "operational_input" ? "operational_input" : d.event.data_class === "synthetic_test" ? "synthetic_test" : "historical_replay"} />}
                sub={<>Status: <b>{orderStatus}</b></>} />
              <div className="card order-facts-grid" aria-label="Order details">
                <DetailGroup title="Order overview" fields={[
                  ["Source reference", orderId], ["Imported", fmtDate(d.event.ingested_at)],
                  ["Review", rec ? <StatusPill status={rec.status} /> : orderStatus],
                ]} />
                <DetailGroup title="Customer and product" fields={[
                  ["Customer group", f.customer_segment], ["Item category", f.category_name],
                  ["Department", f.department_name], ["Quantity", f.item_quantity],
                  ["Item price", typeof f.product_price === "number" ? new Intl.NumberFormat(undefined, { style: "currency", currency: "USD" }).format(f.product_price) : null],
                ]} />
                <DetailGroup title="Shipping and destination" fields={[
                  ["Method", mode || null], ["Destination", [f.order_region, f.order_country].filter(Boolean).join(", ") || null],
                  ["Market", f.market],
                ]} />
                <DetailGroup title="Delivery schedule" fields={[
                  ["Shipping window", typeof f.scheduled_shipping_days === "number" ? `${f.scheduled_shipping_days} ${f.scheduled_shipping_days === 1 ? "day" : "days"}` : null],
                  ["Estimated date", d.event.event_time && typeof f.scheduled_shipping_days === "number"
                    ? scheduleDate(d.event.event_time, f.scheduled_shipping_days) : "Order date unavailable"],
                ]} />
              </div>

              {rec && d.event.data_class === "operational_input" && <RecoveryTimeline id={rec.recommendation_id} eventId={d.event.event_id} />}
              {rec ? <RecommendationCard rec={rec.payload as unknown as Recommendation} status={rec.status} /> : (
                <section className="card">
                  <div className="card-head"><h2>Recommended next steps</h2></div>
                  {d.event.status === "quarantined" ? (
                    <p className="muted">Check the required order information before choosing a delivery action.</p>
                  ) : tier === "MEDIUM" ? (
                    <ul className="checklist">
                      <li>Confirm that the current shipping method can meet the planned shipping window.</li>
                      <li>Check progress at the next order update. Ask a planner to review the order if it falls behind schedule.</li>
                    </ul>
                  ) : tier === "LOW" ? (
                    <p>Continue with normal processing. Recheck the order if its shipping schedule or details change.</p>
                  ) : tier === "HIGH" ? (
                    <>
                      <p className="muted">Prepare a recovery plan for a planner to review.</p>
                      <button className="btn" disabled={busy} onClick={() => act(() => api("/v1/recommendations/generate",
                        { method: "POST", json: { event_id: id } }), "Recommendation generated and ready for human review.")}>
                        Generate recommendation</button>
                    </>
                  ) : (
                    <p className="muted">Guidance will appear once a delivery assessment is available.</p>
                  )}
                </section>
              )}
              {rec && <p style={{ margin: 0 }}><Link to={rec.status === "pending_review" ? "/actions" : `/actions?status=${rec.status}`}>
                {rec.status === "pending_review" ? "Review recommendation →" : "View decisions →"}
              </Link></p>}
              {rec?.status === "approved" && <section className="card" aria-label="After approval">
                <div className="card-head"><h2>After approval</h2><StatusPill status="approved" /></div>
                <ol className="checklist">
                  <li><strong>Decision saved.</strong>{lastReview ? <> {lastReview.reviewer} approved it at {activityTime(lastReview.created_at)}.</> : null}</li>
                  <li><strong>Planning follow-up.</strong> {handoff.data?.status === "succeeded"
                    ? <>n8n recorded the handoff{handoff.data.finished_at ? <> at {activityTime(handoff.data.finished_at)}</> : null}.</>
                    : handoff.loading ? "Checking for a recorded n8n handoff…" : "No completed n8n handoff is on record. The planner can continue from this order."}</li>
                  <li><strong>{out.data ? "Delivery result saved." : "Delivery result still open."}</strong>{!out.data && (d.event.data_class === "real_historical_benchmark"
                    ? " Use the saved CSV test label in Delivery follow-up below." : " Record the verified result when it is available.")}</li>
                </ol>
                <p className="muted small">Approval saves the planning decision. Shipment changes and customer contact require a separate action.</p>
              </section>}

              <section className="card">
                <div className="card-head"><h2>Delivery follow-up</h2><span className="card-note">verified outcome</span></div>
                {out.data ? (
                  <p style={{ margin: 0, display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                    <b style={{ fontSize: 16 }}>{out.data.outcome.replace(/_/g, " ")}</b>
                    <span className={`pill ${out.data.source === "replay" ? "replay" : "good"}`}>{out.data.source === "replay" ? "CSV test label" : "Verified order outcome"}</span>
                    <span className="muted">closed {fmtDate(out.data.closed_at)}</span>
                    {out.data.note && <span className="muted">— {out.data.note}</span>}
                  </p>
                ) : tier === "HIGH" && d.event.data_class === "real_historical_benchmark" ? (
                  <button className="btn ghost" disabled={busy} onClick={() => act(() => api("/v1/outcomes", { method: "POST",
                    json: { event_id: id, source: "replay" } }), "Outcome recorded from the saved test label; it is not a verified delivery outcome.")}> 
                    Record outcome from test label</button>
                ) : tier === "HIGH" && d.event.data_class === "operational_input" ? (
                  <div className="btns"><label className="field">Verified delivery outcome
                    <select value={realOutcome} onChange={(e) => setRealOutcome(e.target.value)}>
                      {["delivered_on_time", "delivered_late", "cancelled", "unresolved"].map((value) => <option key={value} value={value}>{value.replace(/_/g, " ")}</option>)}
                    </select></label>
                    <button className="btn ghost" disabled={busy} onClick={() => act(() => api("/v1/outcomes", { method: "POST",
                      json: { event_id: id, source: "real", outcome: realOutcome } }), "Verified shipment outcome recorded.")}>
                      Record verified outcome</button></div>
                ) : tier === "HIGH" ? <p className="muted" style={{ margin: 0 }}>A real-world verified outcome is needed to close this shipment.</p>
                : <p className="muted" style={{ margin: 0 }}>Outcomes are recorded for HIGH-tier orders only.</p>}
              </section>
              <section className="card stack" aria-label="Activity timeline">
                <div className="card-head"><h2>Activity timeline</h2>{reviewTrail.error && <span className="muted small">Decision history unavailable</span>}</div>
                <ul className="checklist">
                  <li>Order imported · {activityTime(d.event.ingested_at)}</li>
                  {pred && <li>Delivery risk assessed · {activityTime(pred.created_at)}</li>}
                  {rec && <li>Recommendation prepared · {activityTime(rec.created_at)}</li>}
                  {rec && (lastReview ? <li>Decision recorded: {humanize(lastReview.decision)} · {activityTime(lastReview.created_at)}</li>
                    : <li>Review status · {rec.status === "pending_review" ? "Awaiting a planner decision" : humanize(rec.status)}</li>)}
                  {handoff.data?.status === "succeeded" && handoff.data.finished_at && <li>Planning handoff recorded · {activityTime(handoff.data.finished_at)}</li>}
                  {out.data && <li>Delivery outcome recorded · {activityTime(out.data.closed_at)}</li>}
                </ul>
                {reviewTrail.loading && <span className="muted small">Loading decision history…</span>}
              </section>
              {msg && <div className={`toast ${msg.ok ? "ok" : "err"}`} role="status">{msg.ok ? Icon.check : Icon.alert}{msg.text}</div>}
              <p className="muted small" style={{ margin: 0 }}>{d.event.data_class === "real_historical_benchmark"
                ? "Incoming CSV test order. Its saved delivery label is test data, not a current shipment outcome."
                : d.event.data_class === "operational_input"
                  ? "User-entered order details assessed for delivery risk. Verify the entered facts; this is not a live carrier status or delivery guarantee."
                  : "Synthetic test order. It is not a real shipment."}</p>
            </div>
          );
        }}
      </View>
    </>
  );
}
