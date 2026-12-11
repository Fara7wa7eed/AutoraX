import {useEffect, useState} from "react";
import {Link} from "react-router-dom";
import {api} from "../api/client";

interface Entry { owner:string; status:string; note:string; at:string }
interface Incident { event_id:string; intervention_id:string; state:string; owner:string|null; status:string|null; version:number|null; history:Entry[] }
interface Impact { supplier:string|null; links:{event_id:string; depth:number; parent:string|null}[] }
const base = "/v1/recovery/command";

export default function Command({credential, owners}:{credential:string; owners:string[]}) {
  const [rows,setRows] = useState<Incident[]>([]);
  const [id,setId] = useState("");
  const [error,setError] = useState("");
  const [revision,setRevision] = useState(0);
  const [busy,setBusy] = useState(false);
  const [impact,setImpact] = useState<Impact|null>(null);
  const [limits,setLimits] = useState([48,12,24,100,200,2]);
  const [delay,buffer,gain,cost,budget,slots] = limits;
  const row = rows.find(r=>r.intervention_id===id) ?? rows[0];
  const event = row?.event_id;
  useEffect(()=>{
    let active=true;
    api<Incident[]>(base,{headers:{"X-Admin-Token":credential}}).then(data=>{
      if(active) setRows(data);
    }).catch(e=>{if(active) setError(e.message)});
    return ()=>{active=false};
  },[credential,revision]);
  useEffect(()=>{
    let active=true;
    setImpact(null);
    if(event) api<Impact>(base+"/"+encodeURIComponent(event)+"/impact",{headers:{"X-Admin-Token":credential}})
      .then(data=>{if(active) setImpact(data)}).catch(e=>{if(active) setError(e.message)});
    return ()=>{active=false};
  },[credential,event,revision]);
  async function save(form:HTMLFormElement) {
    setBusy(true);
    setError("");
    try {
      await api(base+"/"+row.intervention_id,{method:"POST",headers:{"X-Admin-Token":credential},
        json:{...Object.fromEntries(new FormData(form)),version:row.version??0}});
      setRevision(v=>v+1);
    } catch(e){setError((e as Error).message)} finally {setBusy(false)}
  }
  // With equal costs and independent final-mile actions, largest avoided delay wins.
  const capacity=Math.min(slots,Math.floor(budget/cost));
  const plan=(impact?.links??[]).map(link=>({...link,hours:Math.max(0,delay-link.depth*buffer)}))
    .sort((a,b)=>b.hours-a.hours || a.event_id.localeCompare(b.event_id))
    .map((link,i)=>({...link,saved:i<capacity?Math.min(link.hours,gain):0}));
  const spent=plan.filter(p=>p.saved>0).length*cost;
  return <section className="card stack">
    <div className="card-head"><h2>Incident response</h2><button className="btn" onClick={()=>{setError("");setRevision(v=>v+1)}}>Refresh</button></div>
    {error && <p role="alert">{error}</p>}
    {!row ? <p>No dispatch failures loaded.</p> : <>
      <label className="field">Incident<select value={row.intervention_id} onChange={e=>setId(e.target.value)}>
        {rows.map(r=><option key={r.intervention_id} value={r.intervention_id}>{r.event_id} · {r.status??"unassigned"} · {r.state.replace(/_/g," ")} · {r.intervention_id.slice(0,8)}</option>)}
      </select></label>
      {row.status!=="resolved" && <form key={row.intervention_id+"-"+row.version} className="stack" onSubmit={e=>{e.preventDefault();void save(e.currentTarget)}}>
        <div className="grid-2">
          <label className="field">Incident owner<select name="owner" required defaultValue={row.owner??""}>
            <option value="">Choose reviewer</option>{owners.map(o=><option key={o}>{o}</option>)}</select></label>
          <label className="field">Action<select name="status" defaultValue={row.status??"assigned"}>
            <option value="assigned">Assign</option><option value="escalated">Escalate</option>
            <option value="resolved" disabled={!["acknowledged","closed"].includes(row.state)}>Resolve after receipt</option>
          </select></label>
        </div>
        <label className="field">Decision note<input name="note" required maxLength={500} placeholder="Record the reason and next action"/></label>
        <button className="btn" disabled={busy}>Save incident update</button>
      </form>}
      {row.history.slice().reverse().map(h=><div key={h.at} style={{overflowWrap:"anywhere"}}><b>{h.owner} · {h.status}</b> · {new Date(h.at).toLocaleString()}<p>{h.note}</p></div>)}
      {impact && <>
        <h2>Supplier disruption simulation</h2>
        <p>{impact.supplier ? "Supplier "+impact.supplier : "Selected shipment"} · {plan.length} linked shipments. Each downstream step absorbs the buffer below. Adjust these assumptions to compare recovery plans.</p>
        <div className="grid-3">{["Initial delay (h)","Buffer per step (h)","Expedite gain (h)","Cost per slot ($)","Budget ($)","Available slots"].map((label,i)=>
          <label className="field" key={label}>{label}<input type="number" min={i===3?1:0} max={1000000} value={limits[i]}
            onChange={e=>{const value=Math.max(i===3?1:0,Math.min(1000000,Math.trunc(Number(e.target.value))));
              setLimits(old=>old.map((v,j)=>j===i?value:v))}}/></label>)}</div>
        <div className="dispatch-grid"><div><strong>{plan.filter(p=>p.hours>0).length}</strong>Exposed shipments</div>
          <div><strong>{plan.reduce((sum,p)=>sum+p.saved,0)} h</strong>Shipment hours saved</div><div><strong>${spent}</strong>Estimated spend</div></div>
        <p>Expedite slots go to the largest delays first. Each slot affects only that shipment’s final delivery. This simulation creates no dispatches.</p>
        <div className="table-wrap"><table><thead><tr><th>Shipment</th><th>Exposure via</th><th>Delay</th><th>Plan</th><th>Remaining</th></tr></thead>
          <tbody>{plan.map(p=><tr key={p.event_id}><td><Link to={"/events/"+encodeURIComponent(p.event_id)}>{p.event_id}</Link></td>
            <td>{p.parent??impact.supplier??"Selected shipment"}</td><td>{p.hours} h</td><td>{p.saved?"Expedite":"Monitor"}</td><td>{p.hours-p.saved} h</td></tr>)}</tbody></table></div>
      </>}
    </>}
  </section>
}
