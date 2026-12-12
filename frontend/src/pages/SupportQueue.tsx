import { useContext, useState } from "react";
import { CompetitionDemo } from "../demo";
import { Link } from "react-router-dom";
import { api } from "../api/client";

interface Ticket { ticket_id:string; event_id:string; reference:string; message:string; created_at:string }

export default function SupportQueue(){
  const demo = useContext(CompetitionDemo);
  const [token,setToken]=useState("");
  const [tickets,setTickets]=useState<Ticket[]|null>(null);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  async function load(ticket?:Ticket){
    if(busy)return;
    const headers={"X-Admin-Token":token};
    setBusy(true);
    setError("");
    try {
      if(ticket)await api("/v1/dispatch/support/"+encodeURIComponent(ticket.ticket_id)+"/ack",{headers,method:"POST"});
      setTickets(await api<Ticket[]>("/v1/dispatch/support",{headers}));
    }catch(failure){setError((failure as Error).message)}
    finally{setBusy(false)}
  }
  return <details className="card"><summary><strong>Customer support queue</strong></summary>
    <form className="stack" onSubmit={event=>{event.preventDefault();void load()}} style={{marginTop:16}}>
      {!demo&&<label className="field">Dispatch credential<input type="password" autoComplete="off" required value={token}
        onChange={event=>{setToken(event.target.value);setTickets(null)}} disabled={busy}/></label>}
      <button className="btn" disabled={busy}>{busy?"Checking…":"Load open requests"}</button>
      {error&&<p role="alert">{error}</p>}
    </form>
    {tickets?.length===0&&<p>No open requests.</p>}
    {tickets?.map(ticket=><article key={ticket.ticket_id} className="card">
      <Link to={"/events/"+encodeURIComponent(ticket.event_id)}>{ticket.reference}</Link>
      <p style={{overflowWrap:"anywhere"}}>{ticket.message}</p>
      <small>{new Date(ticket.created_at).toLocaleString()}</small>
      <button className="btn" disabled={busy} onClick={()=>void load(ticket)}>Acknowledge</button>
    </article>)}
  </details>;
}
