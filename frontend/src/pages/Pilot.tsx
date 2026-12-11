import { useState } from "react";
import { api, type QueueItem, type Page, type ShipmentAnalyzeResult, type RecommendationRow, type Recommendation } from "../api/client";
import { BrandMark, TierBadge } from "../components";
import { useApi } from "../hooks";

export default function Pilot() {
  const [offset, setOffset] = useState(0);
  const [file, setFile] = useState<File | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const queue = useApi<Page<QueueItem>>("/v1/risk-queue?source=operational_input&limit=20&offset="+offset, 30000);
  const high = useApi<{total:number}>("/v1/risk-queue?source=operational_input&tier=HIGH&limit=1",30000);
  const backlog = useApi<{pending_approvals:number}>("/v1/approval-backlog",30000);
  const recommendations = useApi<RecommendationRow[]>("/v1/recommendations?status=pending_review&limit=100",30000);
  function exportQueue() {
    if (!queue.data) return;
    const report = {generated_at:new Date().toISOString(), scope:"Current review page", ...queue.data};
    const url = URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}));
    const download = document.createElement("a");
    download.href = url;
    download.download = "AutoraX-review-"+(offset+1)+".json";
    download.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  const [results,setResults] = useState<string[]>([]);
  async function assess() {
    if (!file || busy) return;
    setBusy(true);
    setResults([]);
    setMessage("");
    try {
      if (file.size > 2000000) throw new Error("Choose a JSON file under 2 MB.");
      const raw = JSON.parse(await file.text());
      const records = Array.isArray(raw) ? raw : [raw];
      if (!records.length || records.length > 100) throw new Error("Choose 1 to 100 shipments.");
      for (const [index,record] of records.entries()) {
        let line: string;
        try {
          const result = await api<ShipmentAnalyzeResult>("/v1/shipments/analyze",{method:"POST",json:record});
          line = [record.shipment_reference, result.created?"Recorded":"Already recorded", result.tier,
            result.review_state.replace(/_/g," "), ...result.manual_review_reasons, ...result.warnings,
            result.recommendation?.risk_summary].filter(Boolean).join(" · ");
        } catch (error) {
          line = "Row "+(index+1)+" failed · "+(error as Error).message;
        }
        setResults(previous=>[...previous,line]);
      }
      setOffset(0);
      queue.reload();
      high.reload();
      backlog.reload();
      recommendations.reload();
      setMessage("Assessment complete. Each successful row was saved. Correct failed rows and resubmit.");
    } catch(error) { setMessage((error as Error).message); }
    finally { setBusy(false); }
  }
  return <div className="stack" style={{margin:"auto",maxWidth:1120}}>
    <div className="brand"><BrandMark/><strong>AutoraX · Order intake</strong></div>
    <section className="card dispatch">
      <h1>Shipment risk review</h1>
      <p>Operational inputs only. Benchmark scores support human review. Review the proposed response before taking action.</p>
      <div className="dispatch-grid">
        <div><strong>{queue.data?.total??"—"}</strong>Scored shipments</div>
        <div><strong>{high.data?.total??"—"}</strong>High risk</div>
        <div><strong>{backlog.data?.pending_approvals??"—"}</strong>Pending recommendations</div>
      </div>
    </section>
    <section className="card stack">
      <h2>Assess shipments</h2>
      <p>Upload up to 100 shipment records in JSON. Use a unique shipment reference for each order. Records are saved individually.</p>
      <input aria-label="Shipment JSON" type="file" accept=".json" disabled={busy} onChange={e=>setFile(e.target.files?.[0]??null)}/>
      <button className="btn" disabled={!file||busy} onClick={()=>void assess()}>{busy?"Assessing…":"Assess and save"}</button>
      {message && <p role="status">{message}</p>}
      {results.map((line,i)=><div key={i} style={{overflowWrap:"anywhere"}}>{line}</div>)}
    </section>
    <section className="card stack">
      <div className="card-head"><h2>Review queue</h2>
        <button className="btn" disabled={!queue.data?.items.length || queue.loading} onClick={exportQueue}>Export this page</button>
      </div>
      {(queue.error||high.error||backlog.error) && <p role="alert">Some metrics are unavailable. Check the service connection.</p>}
      {queue.data?.total===0 && <p>Upload a shipment to begin.</p>}
      {!!queue.data?.items.length && <div className="table-wrap"><table>
        <thead><tr><th>Reference</th><th>Risk</th><th>Shipping mode</th><th>Review</th></tr></thead>
        <tbody>{queue.data.items.map(item=><tr key={item.event_id}><td>{item.source_record_id}</td>
          <td><TierBadge tier={item.tier}/></td><td>{item.shipping_mode}</td>
          <td>{item.status==="quarantined"?"Manual check":item.recommendation_status?.replace(/_/g," ")??"Scored"}</td></tr>)}</tbody>
      </table></div>}
      {(queue.data?.total??0)>20 && <div className="btns">
        <button className="btn" disabled={!offset} onClick={()=>setOffset(offset-20)}>Previous</button>
        <button className="btn" disabled={offset+20>=(queue.data?.total??0)} onClick={()=>setOffset(offset+20)}>Next</button>
      </div>}
    </section>
    <section className="card stack">
      <h2>Recommendations for human review</h2>
      {recommendations.error && <p role="alert">Recommendations unavailable.</p>}
      {recommendations.data?.length===0 && <p>No pending recommendations.</p>}
      {(backlog.data?.pending_approvals??0)>100 && <p>Showing the 100 oldest pending recommendations.</p>}
      {recommendations.data?.map(rec=><details key={rec.recommendation_id}>
        <summary>{queue.data?.items.find(i=>i.event_id===rec.event_id)?.source_record_id??rec.event_id} · {rec.risk_summary}</summary>
        <p>Evidence · {rec.evidence_status}</p>
        <ul>{((rec.payload as unknown as Recommendation).recommended_actions ?? []).map((action,index)=>
          <li key={index}><strong>{action.action}</strong> · {action.rationale}</li>)}</ul>
      </details>)}
    </section>
  </div>;
}

