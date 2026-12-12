import { Link } from "react-router-dom";
import { type Monitoring } from "../api/client";
import { HBars, Icon, PageHeader, StackedBars, TierBadge, View, pct } from "../components";
import { useApi } from "../hooks";
import { CountUp, PipelineFlow } from "../visuals";

const TIERS = ["HIGH", "MEDIUM", "LOW"] as const;
const TIER_COLOR = { HIGH: "var(--tier-high)", MEDIUM: "var(--tier-med)", LOW: "var(--tier-low)" };
const MODES = ["Same Day", "First Class", "Second Class", "Standard Class"];

export default function Overview() {
  const orderBook = useApi<{ orders:number; awaiting_commitment:number; overdue:number; delivered:number }>("/v1/dispatch/overview", 15000);
  const recovery = useApi<{ awaiting_decision: number; overdue: number; awaiting_sandbox_receipt: number;
    dispatch?: Record<string, number>; simulated_outcomes: Record<string, number> }>("/v1/recovery/summary", 15000);
  const q = useApi<Monitoring>("/v1/monitoring/summary", 30_000);

  return (
    <>
      <PageHeader eyebrow="Delivery operations" title="Operations overview"
        sub="Review late deliveries, choose a recovery plan and keep customers informed."
        actions={<div className="btns"><Link className="btn" to="/orders">Open All Orders {Icon.arrow}</Link>
          <Link className="btn" to="/incidents">Incident response</Link></div>} />
      <View q={orderBook}>{(book) => <section className="card" aria-label="Current orders">
        <div className="card-head"><h2>Current orders</h2><button className="btn" onClick={orderBook.reload}>Refresh order counts</button></div>
        <dl className="stats">{[
          ["All orders",book.orders,"/orders"],["Awaiting commitment",book.awaiting_commitment,"/priority?filter=unplanned"],
          ["Overdue",book.overdue,"/priority"],["Delivered",book.delivered,"/orders?filter=delivered"],
        ].map(([label,count,path])=><div className="stat" key={label}>
          <dt className="stat-label"><Link to={String(path)}>{label}</Link></dt><dd className="stat-value">{count}</dd>
        </div>)}</dl>
      </section>}</View>
      <View q={recovery}>{(r) => <>
        {r.dispatch && <section className="card dispatch" aria-label="Dispatch control">
          <div className="card-head"><h2>Dispatch control</h2><Link to="/incidents">Manage incidents →</Link></div>
          <div className="dispatch-grid">
            <div><strong>{r.dispatch.retry_wait}</strong><b>Scheduled retries</b><span>One due retry per route group per sweep</span></div>
            <div><strong>{r.dispatch.reconcile}</strong><b>Receipt checks</b><span>Paused until delivery is confirmed</span></div>
            <div><strong>{r.dispatch.dead_letter}</strong><b>Needs review</b><span>Inspect the failure before retrying</span></div>
          </div>
          <small>Sandbox · Groups use source, data class, region and shipping mode. Counts refresh every 15 seconds.</small>
        </section>}
        <section className="card" aria-label="Recovery operations">
        <div className="card-head"><h2>Recovery operations</h2><Link to="/actions">Open review queue</Link></div>
        <dl className="stats">{Object.entries({ "Awaiting decision": r.awaiting_decision,
          "Overdue approvals": r.overdue, "Queued sandbox handoffs": r.awaiting_sandbox_receipt,
          "Simulated successes": r.simulated_outcomes.successful ?? 0 }).map(([label, value]) =>
          <div className="stat" key={label}><dt className="stat-label">{label}</dt><dd className="stat-value">{value}</dd></div>)}</dl>
      </section></>}</View>
      <View q={q}>
        {(m) => {
          const scored = TIERS.reduce((a, t) => a + (m.late_rate_by_tier[t]?.predicted ?? 0), 0);
          const needsDataReview = m.events_by_status.quarantined ?? 0;
          const high = m.late_rate_by_tier.HIGH?.predicted ?? 0;
          const recs = Object.values(m.recommendations_by_status).reduce((a, b) => a + b, 0);
          const awaiting = m.recommendations_by_status.pending_review ?? 0;
          const reviewed = (m.recommendations_by_status.approved ?? 0) + (m.recommendations_by_status.rejected ?? 0);
          const closed = Object.values(m.outcomes).reduce((a, b) => a + b, 0);
          return (
            <div className="stack">
              <section className="hero-panel">
                <div className="hero-inner">
                  <div className="hero-lead">
                    <span className="hero-label">Recommendations to review</span>
                    <span className="hero-num"><CountUp value={awaiting} /></span>
                    <p>Higher-risk orders with recommendations that are still waiting for a decision.</p>
                    <Link className="btn" to="/actions">Review recommendations {Icon.arrow}</Link>
                  </div>
                  <PipelineFlow stages={[
                    { label: "Operational orders", short: "Orders", value: orderBook.data?.orders ?? 0, sub: "current order book" },
                    { label: "Scored", short: "Scored", value: scored, sub: needsDataReview ? `${needsDataReview} need data review` : "No data issues flagged" },
                    { label: "HIGH tier", short: "HIGH", value: high, sub: pct(scored ? high / scored : 0) + " of scored", tone: "risk" },
                    { label: "Recommended", short: "Rec.", value: recs, sub: "policy-validated" },
                    { label: "Reviewed", short: "Review", value: reviewed, sub: "approved or rejected", tone: "good" },
                    { label: "Outcome recorded", short: "Outcome", value: closed, sub: "outcome recorded", tone: "good" },
                  ]} />
                </div>
              </section>

              <section className="stats">
                <div className="stat"><span className="stat-label">Orders assessed</span>
                  <span className="stat-value"><CountUp value={scored} /></span><span className="stat-foot">{needsDataReview === 0 ? "No records flagged for data review" : `${needsDataReview} ${needsDataReview === 1 ? "record needs" : "records need"} data review`}</span></div>
                <div className="stat"><span className="stat-label">High delivery risk</span>
                  <span className="stat-value"><CountUp value={high} /></span><span className="stat-foot">{pct(scored ? high / scored : 0)} of assessed orders</span></div>
                <div className="stat">
                  <span className="stat-label">Delivery outcomes recorded</span>
                  <span className="stat-value"><CountUp value={closed} /></span>
                  <span className="stat-foot">Total delivery results saved to date</span></div>
              </section>

              <section className="grid-2">
                <div className="card">
                  <div className="card-head"><h2>Risk level by shipping method</h2><span className="card-note">share of assessed orders</span></div>
                  <StackedBars keys={[...TIERS]} colors={TIER_COLOR} legendIcon={(k) => <TierBadge tier={k} />}
                    rows={MODES.filter((md) => m.tier_by_mode[md]).map((md) => ({
                      label: md, parts: TIERS.map((t) => ({ key: t, value: m.tier_by_mode[md][t] ?? 0 })) }))} />
                </div>
                <div className="card">
                  <div className="card-head"><h2>Delivery outcomes by risk level</h2><span className="card-note">CSV test order results</span></div>
                  <HBars unit="late rate (test label)" max={1} format={(v) => pct(v)} tickFormat={(v) => `${v * 100}%`}
                    rows={TIERS.filter((t) => m.late_rate_by_tier[t]).map((t) => ({
                      label: t, value: m.late_rate_by_tier[t].late_rate ?? 0, color: TIER_COLOR[t],
                      detail: `${m.late_rate_by_tier[t].labelled} labelled orders` }))} />
                  <p className="muted small" style={{ marginBottom: 0 }}>{m.note}</p>
                </div>
              </section>

              <section className="card">
                  <div className="card-head"><h2>Delivery outcomes by shipping method</h2>
                  <span className="card-note">CSV test order results</span></div>
                <HBars unit="late rate (test label)" max={1} format={(v) => pct(v)} tickFormat={(v) => `${v * 100}%`}
                  rows={MODES.filter((md) => m.late_rate_by_mode[md]).map((md) => ({
                    label: md, value: m.late_rate_by_mode[md].late_rate ?? 0, detail: `${m.late_rate_by_mode[md].predicted} orders scored` }))} />
              </section>
              <p style={{ margin: 0 }}><Link to="/queue?tier=HIGH">Open the HIGH-tier queue →</Link></p>
            </div>
          );
        }}
      </View>
    </>
  );
}
