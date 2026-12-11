import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";

type MailIssue = {id:string; at:string; state:"reconcile"|"dead_letter"; mail_attempt:number; mail_resolution:string|null; reference:string|null};
type Disposition = "accepted"|"confirmed_unsent"|"cancelled";

export default function MailReconciliation({credential,onChanged}:{credential:string;onChanged:()=>void}) {
  const [items,setItems]=useState<MailIssue[]|null>(null);
  const [selected,setSelected]=useState<string|null>(null);
  const [error,setError]=useState("");
  const [confirmation,setConfirmation]=useState("");
  const [sending,setSending]=useState(false);
  const headers={"X-Admin-Token":credential};

  const refresh=useCallback(async ()=>{
    setError("");
    try{
      const result=await api<{items:MailIssue[]}>("/v1/dispatch/mail/reconciliation",{headers:{"X-Admin-Token":credential}});
      setItems(result.items);
    }catch(e){setError((e as Error).message)}
  },[credential]);
  useEffect(()=>{void refresh()},[refresh]);

  async function submit(id:string, disposition:Disposition, evidence:string, providerId:string){
    if(sending)return;
    setSending(true);setError("");setConfirmation("");
    try{
      const result=await api<{status:string}>("/v1/dispatch/mail/"+encodeURIComponent(id)+"/reconcile",
        {method:"POST",headers,json:{disposition,evidence,provider_id:providerId||null}});
      setConfirmation(result.status==="pending"?"Queued for its next retry.":"Mail state recorded · "+result.status.replace("_"," "));
      setSelected(null);
      await refresh();
      onChanged();
    }catch(e){setError((e as Error).message)}
    finally{setSending(false)}
  }

  return <section className="stack" aria-labelledby="mail-reconciliation-heading">
    <div className="card-head"><h3 id="mail-reconciliation-heading">Email delivery review</h3>
      <button className="btn" type="button" onClick={()=>void refresh()}>Refresh mail review</button></div>
    {error&&<p role="alert">{error}</p>}
    {confirmation&&<p role="status">{confirmation}</p>}
    {items===null&&!error&&<p>Loading unresolved mail notices…</p>}
    {items?.length===0&&<p>No email notices are waiting for provider reconciliation.</p>}
    {items?.map(item=><article key={item.id} className="mail-exception">
      <div className="card-head"><b>{item.reference??"Unknown order"} · {item.state==="reconcile"?"Provider check required":"Retry limit reached"}</b>
        <small>{new Date(item.at).toLocaleString()} · {item.mail_attempt??0} attempts</small></div>
      {item.mail_resolution&&<p>{item.mail_resolution}</p>}
      {item.state==="reconcile"&&
        (selected===item.id?<Resolution busy={sending} cancel={()=>setSelected(null)} submit={(choice,evidence,receipt)=>void submit(item.id,choice,evidence,receipt)}/>:
         <button type="button" className="btn" disabled={sending} onClick={()=>setSelected(item.id)}>Record provider result</button>)}
    </article>)}
  </section>
}

function Resolution({busy,cancel,submit}:{busy:boolean;cancel:()=>void;submit:(disposition:Disposition,evidence:string,providerId:string)=>void}) {
  const [choice,setChoice]=useState<Disposition|"">("");
  return <form className="stack" onSubmit={e=>{
    e.preventDefault();
    const values=new FormData(e.currentTarget);
    if(choice)submit(choice,String(values.get("evidence")??"").trim(),String(values.get("provider_id")??"").trim());
  }}>
    <label className="field">Verified provider result<select required value={choice} onChange={e=>setChoice(e.target.value as Disposition|"")}>
      <option value="">Choose a result</option><option value="accepted">Provider accepted the message</option>
      <option value="confirmed_unsent">Provider confirms it did not send</option><option value="cancelled">Cancel this notice</option>
    </select></label>
    {choice==="accepted"&&<label className="field">Provider receipt<input required name="provider_id" maxLength={240}/></label>}
    <label className="field">Evidence<textarea required rows={2} name="evidence" maxLength={500} placeholder="Record what you verified with the email provider"/></label>
    <div className="btns"><button className="btn" disabled={busy}>Save provider result</button><button type="button" className="btn" disabled={busy} onClick={cancel}>Back</button></div>
  </form>
}
