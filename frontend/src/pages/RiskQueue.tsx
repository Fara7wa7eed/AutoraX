import { Link, useSearchParams } from "react-router-dom";
import { type Page, type QueueItem } from "../api/client";
import { DataMode, ModeLabel, orderName, PageHeader, StatusPill, TierBadge, View } from "../components";
import { useApi } from "../hooks";

type BenchmarkScore = {source_row:number; category:string; shipping_mode:string; tier:string; risk_score:number};

export function DataCoBenchmark() {
  const scores=useApi<BenchmarkScore[]>("/v1/risk-queue/dataco-sample");
  return <main className="page">
    <a href="/welcome">AutoraX home</a>
    <PageHeader eyebrow="Risk Queue" title="DataCo benchmark"
      sub="Risk scores for 10 rows from the DataCo shipment dataset. These records are for model evaluation." />
    <View q={scores}>{rows=><div className="table-wrap">
      <table>
        <caption>{rows.length} DataCo rows scored</caption>
        <thead><tr><th>CSV row</th><th>Item category</th><th>Shipping method</th><th>Risk tier</th><th>Model score</th></tr></thead>
        <tbody>{rows.map(row=><tr key={row.source_row}>
          <td>{row.source_row}</td><td>{row.category}</td><td><ModeLabel mode={row.shipping_mode}/></td>
          <td><TierBadge tier={row.tier}/></td><td>{row.risk_score.toFixed(3)}</td>
        </tr>)}</tbody>
      </table>
    </div>}</View>
  </main>;
}

const MODES = ["Same Day", "First Class", "Second Class", "Standard Class"];
const PAGE = 50;

export default function RiskQueue() {
  const [params, setParams] = useSearchParams();
  const search = params.get("search") ?? "";
  const tier = params.get("tier") ?? "";
  const mode = params.get("mode") ?? "";
  const offset = Number(params.get("offset") ?? 0);
  const qs = new URLSearchParams({ limit: String(PAGE), offset: String(offset) });
  for (const key of ["search","sort","source"]) { const value=params.get(key); if(value) qs.set(key,value); }
  if (tier) qs.set("tier", tier);
  if (mode) qs.set("shipping_mode", mode);
  const q = useApi<Page<QueueItem>>(`/v1/risk-queue?${qs}`, 30_000);
  const set = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    if (k !== "offset") next.delete("offset");
    setParams(next);
  };

  return (
    <>
      <PageHeader eyebrow="Shipment monitoring" title="Orders"
        sub={<>Review scored shipments and filter by risk or source. Open the <a href="/queue/benchmark">DataCo benchmark</a> or see <Link to="/workflows">Automation</Link> for batch progress.</>} />
      <div className="toolbar">
        <label className="field order-search" htmlFor="order-search">Search shipments
          <input id="order-search" type="search" value={search} onChange={(e) => set("search",e.target.value)}
            placeholder="Order reference, destination, item, or shipping method" />
        </label>
        <div className="field">Delivery risk
          <div className="seg" role="group" aria-label="delivery risk">
            {["", "HIGH", "MEDIUM", "LOW"].map((t) => (
              <button key={t || "all"} aria-pressed={tier === t} onClick={() => set("tier", t)}>
                {t === "HIGH" ? "High" : t === "MEDIUM" ? "Medium" : t === "LOW" ? "Low" : "All"}
              </button>
            ))}
          </div>
        </div>
        <label className="field" htmlFor="mode-filter">Shipping mode
          <select id="mode-filter" value={mode} onChange={(e) => set("mode", e.target.value)}>
            <option value="">All modes</option>{MODES.map((m) => <option key={m}>{m}</option>)}
          </select>
        </label>
        <label className="field">Source<select value={params.get("source")??""} onChange={(e)=>set("source",e.target.value)}>
          <option value="">All sources</option><option value="operational_input">Operational</option><option value="real_historical_benchmark">Historical replay</option><option value="synthetic_test">Synthetic test</option></select></label>
        <label className="field">Sort by<select value={params.get("sort")??"risk"} onChange={(e)=>set("sort",e.target.value)}>
          <option value="risk">Highest risk</option><option value="newest">Recently scored</option><option value="reference">Shipment reference</option></select></label>
      </div>
      <View q={q} empty={(d) => d.items.length === 0} emptyText={<><b>No matching orders</b>Try a different search or remove a filter.</>}>
        {(d) => {
          const items = d.items;
          return (
          <>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Order</th><th>Delivery risk</th><th>Shipping method</th><th>Destination</th><th>Item category</th>
                  <th>Recovery case</th><th>Recommendation</th><th>Follow-up</th></tr></thead>
                <tbody>
                  {items.map((i) => (
                    <tr key={i.event_id}>
                      <td><Link to={`/events/${encodeURIComponent(i.event_id)}`}>{orderName(i.order_name, i.category_name, i.order_region || i.market)}</Link>
                        <div className="muted small">Source reference · {i.source_record_id}</div>
                        <div><DataMode mode={i.data_class === "operational_input" ? "operational_input" : i.data_class === "synthetic_test" ? "synthetic_test" : "historical_replay"} /></div></td>
                      <td><TierBadge tier={i.tier} /></td>
                      <td><ModeLabel mode={i.shipping_mode} /></td>
                      <td>{i.order_region || i.market}</td><td>{i.category_name}</td>
                      <td>{i.recovery ? <><StatusPill status={i.recovery.state} /><div className="muted small">{i.recovery.reviewer_id ?? "Unassigned"}</div>
                        <div className="small">Due {new Date(i.recovery.deadline).toLocaleString()}</div>{i.recovery.intervention && <div className="small">Sandbox: {i.recovery.intervention}</div>}</> : "—"}</td>
                      <td>{i.recommendation_status ? <StatusPill status={i.recommendation_status} /> : <span className="muted">—</span>}</td>
                      <td>{i.outcome ? <span className="pill">{i.outcome.replace(/_/g, " ")}</span>
                        : i.status === "quarantined" ? <span className="pill warn">Manual review</span>
                        : i.alert_status === "pending" ? <span className="pill warn">Alert queued</span>
                        : i.alert_status === "sending" ? <span className="pill warn">Sending alert</span>
                        : i.alert_status === "delivered" ? <span className="pill">Alert delivered</span>
                        : i.alert_status === "cancelled" ? <span className="pill">Alert cancelled</span>
                        : i.alert_status === "sent" ? <span className="pill warn">Delivery not confirmed</span>
                        : <span className="muted">No follow-up</span>}</td>
                    </tr>
                  ))}
                  {items.length === 0 && <tr><td colSpan={7} className="muted">No matching orders on this page.</td></tr>}
                </tbody>
              </table>
            </div>
            <div className="pager">
              <span>Showing {items.length.toLocaleString()} of {Math.min(PAGE, d.total - offset).toLocaleString()} orders on this page · {d.total.toLocaleString()} total</span>
              <span style={{ display: "flex", gap: 8 }}>
                <button className="btn ghost sm" disabled={offset === 0} onClick={() => set("offset", String(Math.max(0, offset - PAGE)))}>Previous</button>
                <button className="btn ghost sm" disabled={offset + PAGE >= d.total} onClick={() => set("offset", String(offset + PAGE))}>Next</button>
              </span>
            </div>
          </>
          );
        }}
      </View>
    </>
  );
}
