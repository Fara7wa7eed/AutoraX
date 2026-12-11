import { useState } from "react";
import { api } from "../api/client";

type Tracked = { id:string; reference:string; version:number };
export default function CustomerAdministration({credential}:{credential:string}) {
  const [orders,setOrders]=useState<Tracked[]>([]);
  const [customer,setCustomer]=useState("");
  const [status,setStatus]=useState("");
  const [busy,setBusy]=useState(false);
  const headers={"X-Admin-Token":credential};
  async function perform(action:()=>Promise<void>) {
    setBusy(true);setStatus("");
    try{await action()}catch(e){setStatus((e as Error).message)}finally{setBusy(false)}
  }
  return <details className="card"><summary><strong>Customer accounts</strong></summary>
    <form className="stack" onSubmit={event=>{
      event.preventDefault();
      const form=event.currentTarget;
      const json=Object.fromEntries(new FormData(form));
      void perform(async()=>{
        const account=await api<{customer_id:string}>("/v1/dispatch/customers",{method:"POST",headers,json});
        setCustomer(account.customer_id);form.reset();setStatus("Account created. Assign its tracked orders below.");
      });
    }}>
      <label className="field">Customer username<input required name="login" autoComplete="off"/></label>
      <label className="field">Initial password<input required name="password" type="password" minLength={12} autoComplete="new-password"/></label>
      <button className="btn" disabled={busy}>Create account</button>
    </form>
    <form className="stack" style={{marginTop:16}} onSubmit={event=>{
      event.preventDefault();
      const eventIds=new FormData(event.currentTarget).getAll("orders");
      void perform(async()=>{
        const result=await api<{assigned:number}>("/v1/dispatch/customers/"+encodeURIComponent(customer)+"/orders",
          {method:"PUT",headers,json:{event_ids:eventIds}});
        setStatus(result.assigned+" tracked orders assigned.");
      });
    }}>
      <label className="field">Customer ID<input required value={customer} onChange={e=>setCustomer(e.target.value)}/></label>
      <button type="button" className="btn" disabled={busy} onClick={()=>void perform(async()=>{
        const data=await api<Tracked[]>("/v1/dispatch/orders",{headers});
        setOrders(data.filter(order=>order.version>0));
        if(!data.some(order=>order.version>0))setStatus("No tracked orders available.");
      })}>Load tracked orders</button>
      {!!orders.length&&<><label className="field">Orders to assign<select required multiple name="orders">
        {orders.map(order=><option key={order.id} value={order.id}>{order.reference}</option>)}
      </select></label><button className="btn" disabled={busy}>Assign selected orders</button></>}
    </form>
    {status&&<p role="status">{status}</p>}
  </details>
}
