import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";

interface Incident { event_id: string; intervention_id: string; state: string; kind: string; attempts: number; next_retry: string | null }

interface Exposure { data_class: string; source_dataset: string; region: string; shipping_mode: string; shipments: number; interventions: number }

export default function RecoveryIncidents({ credential }: { credential: string }) {
  const [rows, setRows] = useState<Incident[] | null>(null);
  const [groups, setGroups] = useState<Exposure[] | null>(null);
  const [message, setMessage] = useState("");
  const [selected,setSelected] = useState<Incident | null>(null);
  const [saving,setSaving] = useState(false);
  const refresh = useCallback(async () => {
    const data = await api<Incident[]>("/v1/recovery/incidents", { headers: { "X-Admin-Token": credential } });
    setRows(data);
    setSelected(current => data.find(row => row.intervention_id === current?.intervention_id && row.state === current.state) ?? null);
    const exposure = await api<{groups: Exposure[]}>("/v1/recovery/exposure-groups", { headers: { "X-Admin-Token": credential } });
    setGroups(exposure.groups);
  },[credential]);
  useEffect(() => {
    const load = () => refresh().catch((e: Error) => setMessage(e.message));
    void load();
    const timer = setInterval(load,15000);
    return () => clearInterval(timer);
  },[refresh]);
  async function retry(i: Incident) {
    setSaving(true);
    try {
      await api("/v1/recovery/handoffs/"+encodeURIComponent(i.intervention_id)+"/retry", {
        method:"POST",headers:{"X-Admin-Token":credential}});
      setSelected(null); await refresh(); setMessage("Intervention queued for sandbox retry.");
    } catch(e) { setMessage((e as Error).message); }
    finally { setSaving(false); }
  }
  return <section className="card stack"><h2>Fulfillment incidents</h2>
    {groups && <section><h3>Shared exposure</h3>
      {groups.length === 0 ? <p>No region and shipping mode share open incidents across multiple shipments.</p> : <>
        <p>Review these shipments together before retrying. A shared region and shipping mode suggest a possible common disruption.</p>
        <div className="table-wrap"><table><thead><tr><th>Region</th><th>Shipping mode</th><th>Source</th><th>Shipments</th><th>Open interventions</th></tr></thead>
        <tbody>{groups.map(g => <tr key={JSON.stringify([g.data_class,g.source_dataset,g.region,g.shipping_mode])}>
          <td>{g.region}</td><td>{g.shipping_mode}</td><td>{g.source_dataset} · {g.data_class.replace(/_/g," ")}</td>
          <td>{g.shipments}</td><td>{g.interventions}</td></tr>)}</tbody></table></div></>}
    </section>}
    {rows===null ? <p>Checking sandbox dispatches…</p> : rows.length===0 ? <p>No open sandbox dispatch incidents.</p> :
      <div className="table-wrap"><table><thead><tr><th>Shipment</th><th>Failure</th><th>Next step</th><th>Attempts</th><th>Action</th></tr></thead>
      <tbody>{rows.map((r)=><tr key={r.intervention_id}><td><Link to={"/events/"+encodeURIComponent(r.event_id)}>{r.event_id}</Link></td>
      <td>{r.kind.replace(/_/g," ")}</td><td>{r.state === "reconcile" ? "Verify receipt" : r.state === "dead_letter" ? "Review failure" :
        r.next_retry ? "Eligible " + new Date(/(Z|[+-]\d\d:\d\d)$/.test(r.next_retry) ? r.next_retry : r.next_retry + "Z").toLocaleString() : "Scheduled retry"}</td><td>{r.attempts}</td>
      <td>{r.state==="reconcile" ? "Awaiting sandbox receipt" :
        <button className="btn" onClick={()=>setSelected(r)}>Retry</button>}</td></tr>)}</tbody></table></div>}
    {selected && <div className="state"><b>Retry the existing intervention for {selected.event_id}?</b><div className="btns">
      <button className="btn" disabled={saving} onClick={()=>void retry(selected)}>Queue retry</button>
      <button className="btn" disabled={saving} onClick={()=>setSelected(null)}>Cancel</button></div></div>}
    {message && <p role="status">{message}</p>}
  </section>;
}
