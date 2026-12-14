import { useContext, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { CompetitionDemo } from "../demo";
import { BrandMark, Icon } from "../components";
import "./tracking.css";
import "./control-tower.css";

const checkpoints = ["Factory","Storage in","Storage out","Shipping","Market","Delivered"];
const stageArabic: Record<string,string> = {Factory:"المصنع","Storage in":"دخول المخزن","Storage out":"خروج من المخزن",Shipping:"الشحن",Market:"التوزيع",Delivered:"تم التسليم"};
type Entry = {at:string; message:string; stage:string; location:string};
type Parcel = {reference:string; stage:string; due:string; promised_at:string; location:string; strategy:string;
  late:boolean; promise_provenance?:{confidence:string}; messages:Entry[]};
type Access = {key:string; parcel:Parcel; readAt?:string};
function orderHeaders(key:string):Record<string,string> {
  if (!key.startsWith("account:")) return {"X-Order-Key":key};
  const [,session,eventId]=key.split(":",3);
  return {"X-Customer-Session":session,"X-Customer-Order":decodeURIComponent(eventId)};
}
const order = (key:string)=>api<Parcel>("/v1/customer/order",{headers:orderHeaders(key)});

const destinations = [
  ["dashboard","My Dashboard","لوحة المتابعة"], ["orders","My Orders","طلباتي"],
  ["track","Track Delivery","تتبع الشحنة"], ["notifications","Notifications","الإشعارات"],
  ["ask","Ask AutoraX","اسأل أوتوراكس"], ["history","Order History","سجل الطلبات"],
  ["support","Customer Support","دعم العملاء"], ["account","My Account","حسابي"],
] as const;
type View = typeof destinations[number][0];

export default function Customer() {
  const demo = useContext(CompetitionDemo);
  const [params,setParams]=useSearchParams();
  const destination=destinations.find(item=>item[0]===params.get("view"))??destinations[0];
  const [view]=destination;
  const startKey=useRef(location.hash.slice(1) || (demo ? history.state?.privateTrackingKey ?? "" : ""));
  const authEpoch=useRef(0);
  const demoStarted=useRef(false);
  const [arabic,setArabic]=useState(false);
  const [session,setSession]=useState("");
  const [named,setNamed]=useState(false);
  const [showPassword,setShowPassword]=useState(false);
  const [input,setInput]=useState("");
  const [active,setActive]=useState("");
  const [checkpoint,setCheckpoint]=useState("");
  const [orders,setOrders]=useState<Access[]>([]);
  const [seenForm,setSeenForm]=useState(true);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const tr=(en:string,ar:string)=>arabic?ar:en;
  const stage=(name:string)=>arabic?(stageArabic[name]??name):name;

  useEffect(()=>{
    const onAccessLink = () => {
      const key=location.hash.slice(1);
      if(!key)return;
      if (demo && !startKey.current) { window.location.reload(); return; }
      history.replaceState(demo ? {...history.state, privateTrackingKey: location.hash.slice(1) || startKey.current} : history.state,"",location.pathname+location.search);
      const attempt=authEpoch.current;
      setBusy(true);setError("");
      order(key).then(parcel=>{
        if(attempt!==authEpoch.current)return;
        setOrders(previous=>previous.some(entry=>entry.key===key)?previous:[...previous,{key,parcel}]);
        setActive(key);setSeenForm(false);
      }).catch(e=>{if(attempt===authEpoch.current)setError((e as Error).message)})
        .finally(()=>{if(attempt===authEpoch.current)setBusy(false)});
    };
    window.addEventListener("hashchange",onAccessLink);
    return ()=>window.removeEventListener("hashchange",onAccessLink);
  },[demo]);

  useEffect(()=>{
    if (!startKey.current) return;
    history.replaceState(demo ? {...history.state, privateTrackingKey: location.hash.slice(1) || startKey.current} : history.state,"",location.pathname+location.search);
    let current=true;
    setBusy(true);
    order(startKey.current).then(parcel=>{
      if(current){setOrders([{key:startKey.current,parcel}]);setActive(startKey.current);setSeenForm(false);}
    }).catch(e=>{if(current)setError((e as Error).message)})
      .finally(()=>{if(current)setBusy(false)});
    return ()=>{current=false};
  },[]);

  const keySignature=JSON.stringify(orders.map(entry=>entry.key));
  useEffect(()=>{
    const keys=JSON.parse(keySignature) as string[];
    if(!keys.length)return;
    let current=true;
    let refreshing=false;
    async function refresh(){
      if(refreshing)return;
      refreshing=true;
      await Promise.all(keys.map(async key=>{
        try {
          const parcel=await order(key);
          if(current)setOrders(previous=>previous.map(entry=>entry.key===key?{...entry,parcel}:entry));
        } catch(e) {
          if(current && e instanceof ApiError && [401,403,404].includes(e.status)){
            setOrders(previous=>previous.filter(entry=>entry.key!==key));
            setError("A tracking code no longer has access. Ask your operator for a new code.");
          } else if(current){
            setError("Live updates are temporarily unavailable. Displaying the last recorded shipment information.");
          }
        }
      }));
      refreshing=false;
    }
    const timer=setInterval(()=>void refresh(),10000);
    return ()=>{current=false;clearInterval(timer)};
  },[keySignature]);

  async function add() {
    const key=input.trim();
    if(!key||busy)return;
    const attempt=authEpoch.current;
    setBusy(true);setError("");
    try{
      const parcel=await order(key);
      if(attempt!==authEpoch.current)return;
      setOrders(previous=>previous.some(entry=>entry.key===key)?
        previous.map(entry=>entry.key===key?{...entry,parcel}:entry):[...previous,{key,parcel}]);
      setActive(key);setInput("");setSeenForm(false);
    }catch(e){if(attempt===authEpoch.current)setError((e as Error).message)}
    finally{if(attempt===authEpoch.current)setBusy(false)}
  }

  useEffect(() => {
    if (demo && !startKey.current && !demoStarted.current) {
      demoStarted.current=true;
      void signIn();
    }
  }, [demo]);

  async function signIn(form?:HTMLFormElement) {
    const data=form ? Object.fromEntries(new FormData(form)) : undefined;
    const attempt=authEpoch.current;
    setBusy(true);setError("");
    try {
      const auth=await api<{session:string; orders?:{event_id:string; parcel:Parcel}[]}>(
        demo ? "/v1/customer/demo-session" : "/v1/customer/session",{method:"POST",json:data});
      const keyFor=(eventId:string)=>"account:"+auth.session+":"+encodeURIComponent(eventId);
      const entries:Access[]=auth.orders ? auth.orders.map(item=>({key:keyFor(item.event_id),parcel:item.parcel})) :
        await api<{items:{event_id:string}[]}>("/v1/customer/orders",{headers:{"X-Customer-Session":auth.session}})
          .then(list=>Promise.all(list.items.map(async item=>{
            const key=keyFor(item.event_id);
            return {key,parcel:await order(key)};
          })));
      if(attempt===authEpoch.current){setSession(auth.session);setOrders(entries);setActive(entries[0]?.key??"");setSeenForm(false);}
    } catch(e){if(attempt===authEpoch.current)setError((e as Error).message)}
    finally{if(attempt===authEpoch.current)setBusy(false)}
  }

  async function signOut() {
    if (!session) return close();
    try {await api("/v1/customer/session",{method:"DELETE",headers:{"X-Customer-Session":session}});close();}
    catch(e){setError((e as Error).message);}
  }

  function close(){
    authEpoch.current+=1;
    startKey.current="";
    if (demo) window.location.assign("/track");
    setCheckpoint("");setSession("");setNamed(false);setOrders([]);setActive("");setInput("");setSeenForm(true);setError("");setBusy(false);
  }

  const visible=view==="dashboard"&&checkpoint?orders.filter(entry=>entry.parcel.stage===checkpoint):orders;
  const selected=visible.find(entry=>entry.key===active)??visible[0];
  const unread=(entry:Access)=>entry.parcel.messages.filter(m=>!entry.readAt||m.at>entry.readAt).length;
  const stats=[
    [tr("Added orders","الطلبات المضافة"),orders.length],
    [tr("Active","قيد الشحن"),orders.filter(entry=>entry.parcel.stage!=="Delivered").length],
    [tr("Delayed","متأخرة"),orders.filter(entry=>entry.parcel.late).length],
    [tr("Delivered","تم التسليم"),orders.filter(entry=>entry.parcel.stage==="Delivered").length]
  ] as const;

  return <div className="customer-shell" dir={arabic?"rtl":"ltr"} lang={arabic?"ar":"en"}>
    <main className="page desk customer" data-theme="light">
      <header className="customer-mast">
        <div className="brand"><BrandMark/><b>AutoraX</b><span>{tr("Customer portal","بوابة العملاء")}</span></div>
        <nav aria-label={tr("Customer tools","أدوات العميل")}>
          <button type="button" className="btn" onClick={()=>setArabic(!arabic)}>{arabic?"English":"العربية"}</button>
          {demo&&!!startKey.current&&<a className="btn" href="/track">{tr("Open Customer Portal","افتح بوابة العملاء")}</a>}
          {!demo&&(!!orders.length||!!session)&&<button type="button" className="btn" onClick={()=>void signOut()}>{tr("Close session","إغلاق الجلسة")}</button>}
        </nav>
      </header>
      <section className="customer-title">
        <p className="hero-label">{tr("Shipment tracking","متابعة الشحنات")}</p>
        <h1>{demo&&!startKey.current||session||orders.length?tr(destination[1],destination[2]):tr("Track your deliveries","تابع شحناتك")}</h1>
        <p>{tr("See recorded locations, delivery estimates and updates for every order you add with a private tracking code.",
          "شوف آخر مكان متسجل وموعد التسليم المتوقع وتحديثات كل طلب بتضيفه بكود التتبع الخاص بيه.")}</p>
      </section>
      {(!!session||!!orders.length)&&<nav className="customer-destinations" aria-label={tr("Customer navigation","قائمة بوابة العملاء")}>
        {destinations.map(([id,en,ar])=><button key={id} className="btn" type="button" aria-current={view===id?"page":undefined}
          onClick={()=>setParams({view:id})}>{tr(en,ar)}</button>)}
      </nav>}
      {view==="account"&&(!!session||!!orders.length)&&<section className="card stack">
        <h2>{tr("Session access","الدخول للجلسة")}</h2>
        <p>{demo&&session?tr("Competition demo customer.","حساب عميل العرض التجريبي."):session?tr("Signed in to your customer account.","أنت مسجل الدخول إلى حساب العميل."):
          tr("You opened orders using private tracking codes.","فتحت الطلبات باستخدام أكواد التتبع الخاصة.")}</p>
        <div className="stack">
          <h3>{tr("Notification preferences","تفضيلات الإشعارات")}</h3>
          <label className="field"><input type="checkbox" defaultChecked onChange={e=>{try{localStorage.setItem("autorax-pref-email",String(e.target.checked));}catch{}}} /> {tr("Receive shipment milestone emails when configured","استلام تحديثات مراحل الشحنة عبر البريد الإلكتروني عند التفعيل")}</label>
          <label className="field"><input type="checkbox" defaultChecked onChange={e=>{try{localStorage.setItem("autorax-pref-delay",String(e.target.checked));}catch{}}} /> {tr("Show delay alerts on my dashboard","عرض تنبيهات التأخير في لوحة المتابعة")}</label>
        </div>
        {!demo&&<button type="button" className="btn" onClick={()=>void signOut()}>{tr("Close session","إغلاق الجلسة")}</button>}
      </section>}
      {error&&<p role="alert" className="state error">{error}</p>}
      {!demo && !session && <button type="button" className="btn" onClick={()=>setNamed(!named)}>
        {named?tr("Use a private tracking code","استخدم كود التتبع"):tr("Sign in to my orders","سجّل الدخول لطلباتك")}
      </button>}
      {!demo && !session && named && <form className="card customer-shipment auth-form customer-sign-in" aria-busy={busy} onSubmit={e=>{e.preventDefault();void signIn(e.currentTarget)}}>
        <h2>{tr("Customer sign-in","دخول العملاء")}</h2>
        <label className="field">{tr("Username","اسم المستخدم")}<input name="login" autoComplete="username" required/></label>
        <label className="field">{tr("Password","كلمة السر")}<input name="password" type={showPassword ? "text" : "password"} autoComplete="current-password" required/></label>
        <button className="auth-reveal" type="button" aria-pressed={showPassword} onClick={()=>setShowPassword(!showPassword)}>
          {showPassword ? tr("Hide password","إخفاء كلمة السر") : tr("Show password","إظهار كلمة السر")}
        </button>
        <button className="btn" disabled={busy}>{busy ? tr("Signing in…","جاري تسجيل الدخول…") : tr("Sign in","دخول")}</button>
        <a className="auth-portal" href="/">{tr("Operator portal","بوابة المشغلين")}</a>
      </form>}
      {session&&!orders.length&&<p>{tr("No orders have been linked to this account.","مفيش طلبات مرتبطة بالحساب ده.")}</p>}
      {(!demo||!!startKey.current)&&((!named && (!orders.length||view==="track"&&seenForm))?<form className="card stack customer-access" onSubmit={e=>{e.preventDefault();void add()}}>
        <h2>{tr("Open a shipment","افتح شحنة")}</h2>
        <label className="field">{tr("Private tracking code","كود التتبع الخاص")}<input autoComplete="off" type="password"
          dir="ltr" required value={input} onChange={e=>setInput(e.target.value)}/></label>
        <button className="btn" disabled={busy}>{busy?tr("Checking…","جاري التحقق…"):tr("Find order","ابحث عن الطلب")}</button>
      </form>:!named&&view==="track"&&<button type="button" className="btn customer-add" onClick={()=>setSeenForm(true)}>{tr("Add another order","أضف طلب تاني")} {Icon.arrow}</button>)}
      {!!orders.length&&view!=="account"&&<section className="stack" aria-label={tr("My orders","طلباتي")}>
        {view==="dashboard"&&<div className="customer-metrics">{stats.map(([label,value])=><div key={label}><b>{value.toLocaleString(arabic?"ar-EG":undefined)}</b><span>{label}</span></div>)}</div>}
        {view==="dashboard"&&<section className="card stack" aria-labelledby="customer-checkpoints">
          <h2 id="customer-checkpoints">{tr("Orders by checkpoint","الطلبات حسب المرحلة")}</h2>
          <div className="checkpoint-bars">{checkpoints.map(name=>{
            const count=orders.filter(entry=>entry.parcel.stage===name).length;
            return <button key={name} type="button" disabled={!count} aria-pressed={checkpoint===name}
              onClick={()=>setCheckpoint(checkpoint===name?"":name)}>
              <span>{stage(name)} · {count.toLocaleString(arabic?"ar-EG":undefined)}</span>
              <span className="chart-track" aria-hidden="true"><span style={{width:100*count/orders.length+"%"}}/></span>
            </button>;
          })}</div>
          {!visible.length&&<p>{tr("No orders at this checkpoint.","لا توجد طلبات في هذه المرحلة.")}</p>}
          {checkpoint&&<button type="button" className="btn" onClick={()=>setCheckpoint("")}>{tr("Clear filter","امسح الفلتر")}</button>}
        </section>}
        <div className="customer-board-head"><h2>{tr("My orders","طلباتي")}</h2>
          <small>{session?tr("Orders linked to your account","الطلبات المرتبطة بحسابك"):tr("Orders added during this session","الطلبات اللي ضفتها في الجلسة دي")}</small></div>
        <div className="customer-orders">{visible.map(entry=><button key={entry.key} type="button"
          aria-pressed={entry.key===selected?.key} onClick={()=>{setActive(entry.key);if(view==="orders")setParams({view:"track"});}}>
          <b>{tr("Order","طلب")} <bdi>{entry.parcel.reference}</bdi></b><span>{stage(entry.parcel.stage)} · <bdi>{entry.parcel.location}</bdi></span>
          <small>{unread(entry)?tr(unread(entry)+" unread","غير مقروء: "+unread(entry)):tr("No unread updates","مفيش تحديثات غير مقروءة")}</small>
        </button>)}</div>
      </section>}
      {selected&&view!=="account"&&view!=="orders"&&<CustomerOrder key={selected.key} view={view} entry={selected} arabic={arabic} markRead={()=>{
        setOrders(previous=>previous.map(item=>item.key===selected.key?
          {...item,readAt:item.parcel.messages.reduce((max,m)=>m.at>max?m.at:max,"")}:item));
      }}/>}
    </main>
  </div>;
}

function CustomerOrder({entry,arabic,markRead,view}:{entry:Access;arabic:boolean;markRead:()=>void;view:View}) {
  const [question,setQuestion]=useState("");
  const [answer,setAnswer]=useState("");
  const [asking,setAsking]=useState(false);
  const [support,setSupport]=useState("");
  const [ticket,setTicket]=useState("");
  const [tickets,setTickets]=useState<{ticket_id:string;message:string;status:string;created_at:string}[]>([]);
  const [sending,setSending]=useState(false);
  const {key,parcel}=entry;
  const tr=(en:string,ar:string)=>arabic?ar:en;
  const stage=(name:string)=>arabic?(stageArabic[name]??name):name;
  const format=(value:string)=>new Date(value).toLocaleString(arabic?"ar-EG":undefined,{dateStyle:"medium",timeStyle:"short"});
  useEffect(()=>{
    if(view!=="support")return;
    let current=true;
    api<{items:{ticket_id:string;message:string;status:string;created_at:string}[]}>("/v1/customer/support",{headers:orderHeaders(key)})
      .then(res=>{if(current)setTickets(res.items)}).catch(()=>{});
    return ()=>{current=false};
  },[key,view]);
  async function ask(text:string) {
    if(asking||!text.trim())return;
    setQuestion(text);setAsking(true);
    try{
      const result=await api<{answer:string;source:string}>("/v1/customer/ask",{method:"POST",headers:orderHeaders(key),json:{question:text}});
      setAnswer(result.answer+" · "+tr("Based on","حسب التحديث")+" "+format(result.source));
    }catch(e){setAnswer((e as Error).message)}
    finally{setAsking(false)}
  }
  async function requestSupport() {
    if(sending||!support.trim())return;
    setSending(true);setTicket("");
    try{
      const result=await api<{ticket_id:string;status:string}>("/v1/customer/support",{method:"POST",headers:orderHeaders(key),json:{message:support.trim()}});
      setTicket(tr("Support request recorded","تم تسجيل طلب الدعم")+" · "+result.ticket_id);
      setSupport("");
      const updated=await api<{items:{ticket_id:string;message:string;status:string;created_at:string}[]}>("/v1/customer/support",{headers:orderHeaders(key)});
      setTickets(updated.items);
    }catch(e){setTicket((e as Error).message)}
    finally{setSending(false)}
  }
  return <>
    {(view==="dashboard"||view==="track")&&<section className="card stack customer-shipment">
      <div className="card-head"><h2>{tr("Order","طلب")} <bdi>{parcel.reference}</bdi></h2>
        <strong className={parcel.late?"customer-late":"customer-current"}>{parcel.late?tr("Overdue","متأخر"):stage(parcel.stage)}</strong></div>
      <div className="customer-location"><span>{tr("Last recorded location","آخر مكان متسجل")}</span><b><bdi>{parcel.location}</bdi></b></div>
      <ol className="journey" aria-label={tr("Recorded shipment progress","مراحل الشحنة المسجلة")}>{checkpoints.map((name,i)=>
        <li key={name} className={parcel.stage===name?"here":""} aria-current={parcel.stage===name?"step":undefined}>
          <span>{i+1}</span>{stage(name)}</li>)}</ol>
      <div className="customer-facts">
        <div><span>{tr("Original commitment","موعد التسليم الأصلي")}</span><b>{format(parcel.promised_at)}</b>
          {parcel.promise_provenance?.confidence==="inferred"&&<small>{tr("Reconstructed from historical records","تقدير مبني على السجلات القديمة")}</small>}</div>
        <div><span>{tr("Latest delivery estimate","آخر موعد متوقع للتسليم")}</span><b>{format(parcel.due)}</b></div>
        <div><span>{tr("Last update","آخر تحديث")}</span><b>{parcel.messages[0]?format(parcel.messages[0].at):tr("No update recorded","مفيش تحديث متسجل")}</b></div>
      </div>
    </section>}
    {view==="ask"&&<form className="card stack" onSubmit={e=>{e.preventDefault();void ask(question)}}>
        <h2>{tr("Ask about this order","اسأل عن الطلب ده")}</h2><div className="btns">{[
          tr("Where is my order?","فين طلبي؟"),tr("What happened?","إيه اللي حصل؟"),tr("When will it arrive?","هيوصل إمتى؟")
        ].map(q=><button type="button" className="btn" disabled={asking} key={q} onClick={()=>void ask(q)}>{q}</button>)}</div>
        <label className="field">{tr("Your question","سؤالك")}<input required maxLength={300} value={question} onChange={e=>setQuestion(e.target.value)}/></label>
        <button className="btn" disabled={asking}>{asking?tr("Checking order records…","جاري مراجعة سجلات الطلب…"):tr("Ask assistant","اسأل المساعد")}</button>
        {answer&&<p role="status" dir="auto">{answer}</p>}
      </form>}
      {view==="support"&&<form className="card stack" onSubmit={e=>{e.preventDefault();void requestSupport()}}>
        <h2>{tr("Request support","اطلب الدعم")}</h2>
        <label className="field">{tr("What can we help with?","محتاج مساعدة في إيه؟")}
          <textarea required maxLength={400} rows={3} value={support} onChange={e=>setSupport(e.target.value)}/>
        </label>
        <button className="btn" disabled={sending}>{sending?tr("Submitting…","جاري الإرسال…"):tr("Send support request","ابعت طلب الدعم")}</button>
        {ticket&&<p role="status" dir="auto">{ticket}</p>}
        {!!tickets.length&&<div className="stack"><h3>{tr("My support requests","طلبات الدعم الخاصة بي")}</h3>
          {tickets.map(item=><article key={item.ticket_id}><small>{format(item.created_at)} · {item.status}</small><p dir="auto">{item.message}</p></article>)}
        </div>}
      </form>}
    {(view==="history"||view==="notifications"||view==="track")&&<section className="card stack" aria-labelledby="customer-messages">
      <div className="card-head"><h2 id="customer-messages">{view==="history"?tr("Recorded order history","سجل تحديثات الطلب"):tr("Message board","لوحة الرسايل")}</h2>
        {parcel.messages.some(m=>!entry.readAt||m.at>entry.readAt)&&<button type="button" className="btn" onClick={markRead}>{tr("Mark all as read","علّم الكل كمقروء")}</button>}
      </div>
      {parcel.messages.length?parcel.messages.map((m,index)=><article key={m.at+index}>
        <small>{format(m.at)}{(!entry.readAt||m.at>entry.readAt)&&" · "+tr("New","جديد")}</small>
        <h3>{stage(m.stage)} · <bdi>{m.location}</bdi></h3><p dir="auto">{m.message}</p>
      </article>):<p>{tr("No messages yet.","مفيش رسايل لسه.")}</p>}
    </section>}
  </>;
}
