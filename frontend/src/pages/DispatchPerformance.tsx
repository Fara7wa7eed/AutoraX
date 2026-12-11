import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";

interface Performance {
  daily_intake:{day:string; orders:number}[];
  delivery:{on_time:number; late:number; insufficient_evidence:number; average_late_hours:number|null};
  pending_approvals:number;
  source_locations:{source:string;location:string;orders:number}[];
}

export default function DispatchPerformance({credential, refresh}:{credential:string;refresh:unknown}) {
  const [metrics,setMetrics]=useState<Performance|null>(null);
  const [error,setError]=useState("");
  const [selected,setSelected]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    api<Performance>("/v1/dispatch/performance",{headers:{"X-Admin-Token":credential},signal:controller.signal})
      .then(value=>{setMetrics(value);setError("")})
      .catch(reason=>{if(!controller.signal.aborted)setError((reason as Error).message)});
    return ()=>controller.abort();
  },[credential,refresh]);
  const limit=Math.max(1,...(metrics?.daily_intake.map(day=>day.orders)??[]));
  const point=metrics?.daily_intake.find(day=>day.day===selected);
  return <section className="card stack" aria-label="Operational delivery performance">
    <div className="card-head"><h2>Recorded performance</h2>{metrics&&<Link to="/actions">{metrics.pending_approvals} pending approvals</Link>}</div>
    {error && <p role="alert">{error}</p>}
    {!metrics && !error && <p>Loading recorded performance…</p>}
    {metrics && <>
      <div className="dispatch-grid">
        <div><strong>{metrics.delivery.on_time}</strong>Recorded on time</div>
        <div><strong>{metrics.delivery.late}</strong>Recorded late</div>
        <div><strong>{metrics.delivery.average_late_hours==null?"—":metrics.delivery.average_late_hours+" h"}</strong>Average late delivery delay</div>
      </div>
      <p className="muted small">Based on the recorded delivery time and operator-entered commitment. {metrics.delivery.insufficient_evidence} delivered orders have insufficient evidence.</p>
      <h3>Operational intake over 14 days · UTC</h3>
      <div className="intake-chart">{metrics.daily_intake.map(day=><button key={day.day} type="button" className="btn"
        aria-label={day.day+", "+day.orders+" orders"} aria-pressed={day.day===selected} onClick={()=>setSelected(day.day)}>
        <span aria-hidden="true" style={{height:(day.orders/limit*84+4)+"%"}}/>{day.day.slice(8)}
      </button>)}</div>
      {point && <p role="status">{point.day} · {point.orders} orders</p>}
      <h3>Latest reported location by source</h3>
      {metrics.source_locations.length===0?<p>No source checkpoint locations have been recorded.</p>:
        <div className="table-wrap"><table><thead><tr><th>Source</th><th>Location</th><th>Orders</th></tr></thead>
          <tbody>{metrics.source_locations.map(row=><tr key={row.source+":"+row.location}><td>{row.source}</td>
            <td>{row.location}</td><td>{row.orders}</td></tr>)}</tbody>
        </table></div>}
    </>}
  </section>;
}
