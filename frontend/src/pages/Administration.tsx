import CustomerAdministration from "./CustomerAdministration";
import { useContext, useState, type FormEvent } from "react";
import { CompetitionDemo } from "../demo";
import { api } from "../api/client";
import Command from "./Command";
import RecoveryIncidents from "./RecoveryIncidents";
import { PageHeader } from "../components";

interface Reviewer { reviewer_id: string; role: string; region: string; available: boolean; pending: number }
interface Administration { reviewers: Reviewer[]; approval_hours: number; reminder_minutes: number; intervention_limit: number }

export default function AdministrationPage({incidents=false}:{incidents?:boolean}) {
  const demo = useContext(CompetitionDemo);
  const [token, setToken] = useState("");
  const [data, setData] = useState<Administration | null>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<Reviewer | null>(null);
  const headers = { "X-Admin-Token": token };
  const refresh = () => api<Administration>("/v1/recovery/administration", { headers }).then(setData);

  async function unlock(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setNotice("");
    try { await refresh(); } catch (error) { setData(null); setNotice((error as Error).message); }
    finally { setBusy(false); }
  }

  async function update(reviewer: Reviewer) {
    setBusy(true);
    try {
      const result = await api<{ reassigned: number }>("/v1/recovery/reviewers/" +
        encodeURIComponent(reviewer.reviewer_id) + "/profile", { method: "PUT", headers,
        json: { role: reviewer.role, available: !reviewer.available } });
      setConfirm(null);
      await refresh();
      setNotice("Availability updated. Cases reassigned or returned to the queue: " + result.reassigned + ".");
    } catch (error) { setNotice((error as Error).message); }
    finally { setBusy(false); }
  }

  if (demo) return <><PageHeader title={incidents ? "Incident Center" : "Administration"} eyebrow="Operations" />
    {incidents ? <><Command credential="" owners={[]} /><RecoveryIncidents credential="" /></> :
      <section className="card"><h2>Competition workspace</h2><p>Customer provisioning and reviewer settings require production administrator access.</p></section>}
  </>;

  return <><PageHeader title={incidents?"Incident Center":"Administration"} eyebrow="Operations" />
    {!data ? <form className="card stack" onSubmit={unlock}>
      <label className="field">Administrator credential<input required type="password" autoComplete="off"
        value={token} onChange={(e) => setToken(e.target.value)} /></label>
      <button className="btn" disabled={busy}>{busy ? "Checking access…" : "Open administration"}</button>
    </form> : <>
      <section className="card"><div className="card-head"><h2>Recovery policy</h2>
        <button className="btn" disabled={busy} onClick={() => { setData(null); setToken(""); setConfirm(null); setNotice(""); }}>Lock</button></div>
        <p>Approval window {data.approval_hours} h · Reminder {data.reminder_minutes} min before deadline · Maximum {data.intervention_limit} interventions per shipment</p></section>
      {incidents?<><Command credential={token} owners={data.reviewers.map(r=>r.reviewer_id)} />
      <RecoveryIncidents credential={token} /></>:<>
      <CustomerAdministration credential={token}/>
      <section className="card"><h2>Reviewer coverage</h2>
        {data.reviewers.length === 0 ? <p>No reviewers enrolled.</p> : <div className="table-wrap"><table>
        <thead><tr><th>Reviewer</th><th>Role</th><th>Region</th><th>Open reviews</th><th>Availability</th><th>Action</th></tr></thead>
        <tbody>{data.reviewers.map((r) => <tr key={r.reviewer_id}><td>{r.reviewer_id}</td><td>{r.role.replace(/_/g, " ")}</td>
          <td>{r.region === "*" ? "All regions" : r.region}</td><td>{r.pending}</td><td>{r.available ? "Available" : "Unavailable"}</td>
          <td><button className="btn" disabled={busy} onClick={() => setConfirm(r)}>Change availability</button></td></tr>)}</tbody></table></div>}
        {confirm && <div className="state" role="group" aria-label="Confirm availability change"><b>Mark {confirm.reviewer_id} {confirm.available ? "unavailable" : "available"}?</b>
          {confirm.available && <p>Open reviews will move to eligible reviewers or await assignment.</p>}
          <div className="btns"><button className="btn" disabled={busy} onClick={() => void update(confirm)}>Confirm change</button>
          <button className="btn" disabled={busy} onClick={() => setConfirm(null)}>Cancel</button></div></div>}
      </section></>}</>}
    {notice && <p role="status">{notice}</p>}</>;
}
