import DispatchPerformance from "./DispatchPerformance";
import { useContext, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CompetitionDemo } from "../demo";
import { api } from "../api/client";
import { TierBadge } from "../components";
import { CountUp } from "../visuals";
import MailReconciliation from "./MailReconciliation";
import "./tracking.css";
import "./control-tower.css";

const stages = ["Factory","Storage in","Storage out","Shipping","Market","Delivered"];
const plans = ["Monitor","Prioritize packing","Expedite shipping","Arrange pickup"];
const tiers = ["HIGH","MEDIUM","LOW"];
const ordersPerPage = 10;
type Order = {id:string; reference:string; order_name?:string; order_description?:string; tier:string; priority:string; priority_reason:string; promise_provenance?:{confidence:string}; stage:string; due:string; promised_at:string; location:string; strategy:string; version:number; late:boolean; email:string|null};
type Change = {reference:string; at:string; stage:string; location:string; state:string};
type OrderFilter = "all" | "active" | "overdue" | "delivered" | "forecast" | "unplanned";
const format = (s:string)=>new Date(s).toLocaleString([], {dateStyle:"medium",timeStyle:"short"});
function localDate(s:string) {
  const d=new Date(s);
  return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16);
}
function Journey({stage}:{stage:string}) {
  return <ol className="journey" aria-label="Recorded shipment progress">{stages.map((name,i)=>
    <li key={name} className={stage===name?"here":""} aria-current={stage===name?"step":undefined}>
      <span>{i+1}</span>{name}</li>)}</ol>;
}
const operatorViews = {
  dispatch: ["Operator Control Tower","Track commitments, prioritize exceptions and coordinate order recovery."],
  orders: ["All Orders","Search, review and update authorized orders."],
  priority: ["Priority Center","Review overdue commitments and find orders still waiting for a commitment."],
  supply: ["Supply Chain","Explore recorded checkpoints and dispatch performance."],
  copilot: ["AI Copilot","Investigate a selected order using authorized evidence."],
  communications: ["Communications","Review customer updates and reconcile delivery."],
} as const;
export function Operator({view="dispatch"}:{view?:keyof typeof operatorViews}){
  const [title,description]=operatorViews[view];
  const [question,setQuestion]=useState("");
  const demo = useContext(CompetitionDemo);
  const [secret,setSecret]=useState("");
  const [rows,setRows]=useState<Order[]|null>(null);
  const [selected,setSelected]=useState("");
  const [tier,setTier]=useState("");
  const [params]=useSearchParams();
  const requestedFilter=params.get("filter");
  const [orderFilter,setOrderFilter]=useState<OrderFilter>(
    requestedFilter==="unplanned"||requestedFilter==="delivered"||requestedFilter==="overdue"
      ?requestedFilter:view==="priority"?"overdue":"all");
  const [checkpoint,setCheckpoint]=useState("");
  const [changes,setChanges]=useState<Change[]|null>(null);
  const [changesError,setChangesError]=useState(false);
  const [search,setSearch]=useState("");
  const [message,setMessage]=useState("");
  const [code,setCode]=useState("");
  const [investigation,setInvestigation]=useState<{id:string; text:string}|null>(null);
  const [investigating,setInvestigating]=useState(false);
  const [busy,setBusy]=useState(false);
  const headers={"X-Admin-Token":secret};
  const scope=(rows??[]).filter(r=>
    (orderFilter==="all" || orderFilter==="active" && r.stage!=="Delivered" ||
      orderFilter==="unplanned" && !r.promised_at || orderFilter==="overdue" && r.late || orderFilter==="delivered" && r.stage==="Delivered" ||
      orderFilter==="forecast" && r.tier==="HIGH") &&
    (!checkpoint||r.stage===checkpoint) &&
    [r.reference,r.location,r.stage].some(value=>value?.toLowerCase().includes(search.trim().toLowerCase())));
  const tierFor=(order:Order)=>view==="orders"?order.tier:order.promised_at?order.priority:"";
  const filtered=scope.filter(r=>!tier||tierFor(r)===tier);
  const selectedIndex=Math.max(0,filtered.findIndex(r=>r.id===selected));
  const row=filtered[selectedIndex];
  const pageStart=Math.floor(selectedIndex/ordersPerPage)*ordersPerPage;
  const pageEnd=Math.min(pageStart+ordersPerPage,filtered.length);
  const visibleOrders=filtered.slice(pageStart,pageEnd);

  function selectOrder(id:string) {
    setSelected(id);
    setCode("");
    setMessage("");
  }
  async function load(){
    try {
      const data=await api<Order[]>("/v1/dispatch/orders",{headers});
      setRows(data.sort((a,b)=>Number(b.late)-Number(a.late)||tiers.indexOf(a.priority)-tiers.indexOf(b.priority)));
      try {
        const recent = await api<{items:Change[]}>("/v1/dispatch/changes",{headers});
        setChanges(recent.items);
        setChangesError(false);
      } catch {setChangesError(true);}
    } catch(e){setMessage((e as Error).message)}
  }
  useEffect(() => { if (demo) void load(); }, [demo]);

  async function investigate() {
    if (!row || investigating) return;
    setInvestigating(true);
    try {
      const result = await api<{answer:string}>("/v1/dispatch/orders/"+encodeURIComponent(row.id)+"/investigate",
        {method:"POST",headers,json:{question:question.trim()||"Investigate this order and compare possible recovery options."}});
      setInvestigation({id:row.id,text:result.answer});
    } catch (error) {
      setInvestigation({id:row.id,text:(error as Error).message});
    } finally {setInvestigating(false)}
  }
  async function save(form?:HTMLFormElement){
    if(busy||!row)return;
    if(!form&&!window.confirm("Replace this order’s private tracking code? The previous code will stop working."))return;
    setBusy(true);setMessage("");setCode("");
    try{
      const data=form?Object.fromEntries(new FormData(form)):null;
      const json=data?{...data,version:row.version,email:data.email||null,due:new Date(String(data.due)).toISOString()}:undefined;
      const response=await api<{access?:string;mail?:string}>("/v1/dispatch/orders/"+encodeURIComponent(row.id)+(form?"":"/key"),
        {method:form?"PUT":"POST",headers,json});
      setCode(response.access??"");
      setMessage(row.reference+" · "+(form?"Update posted. Email status · "+response.mail:"New private code issued."));
      await load();
    }catch(e){setMessage((e as Error).message)}finally{setBusy(false)}
  }
  const counts=tiers.map(t=>scope.filter(r=>tierFor(r)===t).length);
  const metrics: {key:OrderFilter; title:string; count:number; tone?:string}[] = [
    {key:"all",title:"Total orders",count:rows?.length??0},
    {key:"active",title:"Active orders",count:rows?.filter(r=>r.stage!=="Delivered").length??0},
    {key:"overdue",title:"Overdue commitments",count:rows?.filter(r=>r.late).length??0,tone:"urgent"},
    {key:"forecast",title:"High predicted risk",count:rows?.filter(r=>r.tier==="HIGH").length??0,tone:"forecast"},
    {key:"unplanned",title:"Awaiting commitment",count:rows?.filter(r=>!r.promised_at).length??0},
    {key:"delivered",title:"Delivered",count:rows?.filter(r=>r.stage==="Delivered").length??0,tone:"success"},
  ];
  return <div className="stack desk">
    <header className="tower-mast">
      <div className="card-head"><p className="hero-label">Dispatch desk</p>{!demo&&rows&&<button className="btn" disabled={busy} onClick={()=>{
        setSecret("");setRows(null);setChanges(null);setCode("");setMessage("");setInvestigation(null);
      }}>Lock</button>}</div>
      <h1>{title}</h1><p>{description}</p>
      <nav className="tower-shortcuts" aria-label="Operational tools">
        {!demo&&<Link className="btn" to="/import">Import orders</Link>}<Link className="btn" to="/actions">Review decisions</Link>
        <Link className="btn" to="/scenarios">Digital Twin</Link><Link className="btn" to="/incidents">Incidents</Link>
        <Link className="btn" to="/workflows">Automation Center</Link>
      </nav>
    </header>
    {!rows?demo?<p role="status">Loading demo orders…</p>:<form className="card stack" onSubmit={e=>{e.preventDefault();setMessage("");void load()}}>
      <label className="field">Operator credential<input required type="password" value={secret} onChange={e=>setSecret(e.target.value)}/></label>
      <button className="btn">Open dispatch desk</button></form>:<>
      {(view==="dispatch"||view==="orders"||view==="priority")&&<section className="tower-metrics" aria-label="Filter orders by operational metric">
        {metrics.map(metric=><button className="tower-metric" type="button" key={metric.key} data-tone={metric.tone} aria-pressed={orderFilter===metric.key}
          onClick={()=>{setOrderFilter(metric.key);setTier("");setCheckpoint("");}}>
          <span className="tower-metric-label">{metric.title}</span><span className="tower-metric-value"><CountUp value={metric.count}/></span>
        </button>)}
      </section>}
      {(view==="dispatch"||view==="supply")&&<DispatchPerformance credential={secret} refresh={rows}/>}
      {(view==="dispatch"||view==="supply")&&<section className="card stack" aria-labelledby="checkpoint-title">
        <div className="card-head"><h2 id="checkpoint-title">Orders by recorded checkpoint</h2>{checkpoint&&<button className="btn" onClick={()=>setCheckpoint("")}>Clear checkpoint filter</button>}</div>
        <div className="checkpoint-bars">{stages.map(stage=>{
          const count=rows.filter(r=>r.stage===stage).length;
          return <button key={stage} aria-pressed={checkpoint===stage} onClick={()=>setCheckpoint(checkpoint===stage?"":stage)}>
            <span>{stage} · {count}</span><span className="chart-track" aria-hidden="true"><span style={{width:100*count/Math.max(1,rows.length)+"%"}}/></span>
          </button>;
        })}</div>
        <small>{rows.filter(r=>!r.stage).length} orders are awaiting the first checkpoint. Choose a checkpoint to narrow the list below.</small>
      </section>}
      {view!=="communications"&&<><div className="card stack">
        <label className="field">Search orders<input type="search" value={search} onChange={e=>setSearch(e.target.value)}
          placeholder="Order reference, location or checkpoint"/></label>
        <div className="card-head"><h2>{rows.filter(r=>r.late).length} overdue · {rows.length} orders</h2>
          <div className="btns"><button className="btn" aria-pressed={orderFilter==="overdue"} onClick={()=>{setTier("");setOrderFilter(orderFilter==="overdue"?"all":"overdue")}}>{orderFilter==="overdue"?"Show all orders":"Overdue only"}</button>
          <button className="btn" onClick={()=>void load()}>Refresh</button></div></div>
        <div className="risk-bars">{tiers.map((t,i)=><button key={t} aria-pressed={tier===t} onClick={()=>setTier(tier===t?"":t)}>
          <span>{t} · {counts[i]}</span><i style={{width:100*counts[i]/Math.max(1,scope.length)+"%"}}/></button>)}</div>
        <small>{view==="orders"?"Filter by model-predicted delay risk. Dispatch priority uses recorded delivery commitments.":
          "Filter by dispatch priority. Orders without a recorded commitment appear under Awaiting commitment."}</small>
        {view==="priority"&&<p role="status">Showing {filtered.length} of {rows.length} orders. <Link to="/orders">Open All Orders</Link> to browse the full list.</p>}
      </div>
      {row?<div className="dispatch-layout"><section className="card order-list order-list-paged">
        <h2>Orders · {filtered.length}</h2>
        {filtered.length>ordersPerPage&&<div className="order-pagination" aria-label="Order pages">
          <button className="btn" type="button" disabled={busy||pageStart===0} onClick={()=>selectOrder(filtered[pageStart-ordersPerPage].id)}>Previous</button>
          <span aria-live="polite">{pageStart+1}–{pageEnd} of {filtered.length}</span>
          <button className="btn" type="button" disabled={busy||pageEnd===filtered.length} onClick={()=>selectOrder(filtered[pageEnd].id)}>Next</button>
        </div>}
        {visibleOrders.map(r=><button key={r.id} disabled={busy} aria-pressed={r.id===row.id} onClick={()=>selectOrder(r.id)}>
          <b>{r.reference}</b><TierBadge tier={view==="orders"?r.tier:r.promised_at?r.priority:"Unscheduled"}/>
          <span>{r.late?"Overdue · ":""}{r.stage||"Awaiting first scan"} · {view==="orders"
            ?(r.promised_at?"Dispatch priority "+r.priority:"Commitment not recorded")
            :"Predicted risk "+r.tier}</span></button>)}</section>
        {view==="copilot"?<form className="card stack" onSubmit={e=>{e.preventDefault();void investigate()}}>
          <h2>Investigate {row.reference}</h2><p>{row.stage} · {row.location}</p>
          <label className="field">Question<textarea rows={3} value={question} maxLength={300}
            onChange={e=>setQuestion(e.target.value)} placeholder="What caused the delay?"/></label>
          <button className="btn" disabled={investigating}>{investigating?"Checking recorded evidence…":"Investigate with AI"}</button>
          {investigation?.id===row.id&&<p role="status" style={{whiteSpace:"pre-wrap"}}>{investigation.text}</p>}
        </form>:<form className="card stack" key={row.id+":"+row.version} onSubmit={e=>{e.preventDefault();void save(e.currentTarget)}}>
          <div className="card-head"><h2>{row.reference}</h2><TierBadge tier={row.tier}/></div>
          <p>Predicted risk {row.tier} · {row.promised_at?"Dispatch priority "+row.priority:"Commitment not recorded"}. {row.priority_reason}</p>
          {row.order_name&&<p><strong>{row.order_name}</strong></p>}
          {row.order_description&&<p>{row.order_description}</p>}
          {row.stage&&<Journey stage={row.stage}/>}
          {row.promised_at&&<p>Original commitment · {format(row.promised_at)}{row.promise_provenance?.confidence==="inferred" && " · Reconstructed from historical records"}</p>}
          <div className="grid-2"><label className="field">Checkpoint<select name="stage" defaultValue={row.stage||stages[0]}>{stages.map((s,i)=><option key={s} disabled={i<stages.indexOf(row.stage)}>{s}</option>)}</select></label>
          <label className="field">Recorded location<input required name="location" maxLength={100} defaultValue={row.location}/></label>
          <label className="field">{row.version ? "Latest delivery estimate" : "Original delivery commitment"} · local time<input required type="datetime-local" name="due" defaultValue={row.due?localDate(row.due):""}/></label>
          <label className="field">Recovery plan<select name="strategy" defaultValue={row.strategy||plans[0]}>{plans.map(p=><option key={p}>{p}</option>)}</select></label></div>
          {!demo&&<label className="field">Customer email<input type="email" name="email" defaultValue={row.email??""}/></label>}
          <label className="field">Customer update<input required maxLength={400} name="message" placeholder="Explain what changed and what happens next"/></label>
          <button className="btn" type="button" disabled={investigating} onClick={()=>void investigate()}>
            {investigating?"Checking recorded evidence…":"Investigate with AI"}</button>
          {investigation?.id===row.id && <p role="status" style={{whiteSpace:"pre-wrap"}}>{investigation.text}</p>}
          <small>Saving publishes the update to the customer board. A plan records the operator’s decision. Carrier action requires confirmation outside this screen.</small>
          <button className="btn" disabled={busy}>Save and post update</button>
          {!!row.version&&<button className="btn" type="button" disabled={busy} onClick={()=>void save()}>Replace tracking code</button>}
        </form>}</div>:<p>No orders match this filter.</p>}</>}
      {(view==="dispatch"||view==="communications")&&<section className="card stack" aria-labelledby="dispatch-comms">
        <div className="card-head"><h2 id="dispatch-comms">Customer communications</h2><Link to="/workflows">Workflow history</Link></div>
        <p className="muted small">Customer-visible changes recorded in the last 24 hours, with their current mail state.</p>
        {changesError?<p role="alert">Recent communications could not be refreshed.</p>:changes===null?<p>Loading recent communications…</p>:
          changes.length?<div className="table-wrap"><table><thead><tr><th>Order</th><th>Checkpoint</th><th>Recorded</th><th>Mail state</th></tr></thead><tbody>
            {changes.slice(0,12).map((entry,index)=><tr key={entry.reference+entry.at+index}><td>{entry.reference}</td><td>{entry.stage} · {entry.location}</td>
              <td>{format(entry.at)}</td><td>{entry.state}</td></tr>)}</tbody></table></div>:<p>No customer changes were recorded in this window.</p>}
        {!demo&&<MailReconciliation credential={secret} onChanged={()=>void load()}/>}
      </section>}
    </>}
    {message&&<div className="card stack" role="status">{message}{code&&<><code style={{overflowWrap:"anywhere"}}>{code}</code>
      <a target="_blank" rel="noreferrer" href={"/track#"+code}>Open private customer view ↗</a></>}</div>}
  </div>
}

