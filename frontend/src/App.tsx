import { createContext, useContext, useEffect, useState, type FormEvent } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { api, setDemoOperatorSession, setOperatorAuthorization, type ModelInfo } from "./api/client";
import { CompetitionDemo, ReviewerCredentialRequired } from "./demo";
import { BrandMark, Icon } from "./components";
import { useApi } from "./hooks";
import AdministrationPage from "./pages/Administration";
import Actions from "./pages/Actions";
import EventDetailPage from "./pages/EventDetail";
import Health from "./pages/Health";
import Knowledge from "./pages/Knowledge";
import Overview from "./pages/Overview";
import Landing from "./pages/Landing";
import RiskQueue from "./pages/RiskQueue";
import Scenarios from "./pages/Scenarios";
import Workflows from "./pages/Workflows";

const ModelCtx = createContext<ModelInfo | null>(null);
export const useModel = () => useContext(ModelCtx);

type Theme = "system" | "light" | "dark";
function useTheme(): [Theme, (t: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(() => {
    try { return (localStorage.getItem("autorax-theme") as Theme) || "system"; } catch { return "system"; }
  });
  useEffect(() => {
    const root = document.documentElement;
    if (theme === "system") root.removeAttribute("data-theme"); else root.setAttribute("data-theme", theme);
    try { localStorage.setItem("autorax-theme", theme); } catch { /* storage blocked: theme still applies */ }
  }, [theme]);
  return [theme, setTheme];
}

import { Operator } from "./pages/Tracking";
import Customer from "./pages/CustomerPortal";
import OrderIntake from "./pages/Pilot";

export default function App() {
  const [demo, setDemo] = useState<boolean>();
  const [loginRequired, setLoginRequired] = useState(false);
  const [namedLogin, setNamedLogin] = useState(false);
  const [reviewerCredentialRequired, setReviewerCredentialRequired] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  useEffect(() => {
    let active = true;
    const operator = !["/track", "/welcome", "/"].includes(window.location.pathname);
    api<{ mode: string; operator_session?: string; operator_login_required: boolean; reviewer_credential_required: boolean; named_operator_login?: boolean }>(operator ? "/v1/workspace?operator=true" : "/v1/workspace").then(
      ({ mode, operator_session, operator_login_required, reviewer_credential_required, named_operator_login }) => {
        if (!active) return;
        setDemoOperatorSession(operator_session ?? "");
        setLoginRequired(operator_login_required);
        setNamedLogin(!!named_operator_login);
        setReviewerCredentialRequired(reviewer_credential_required);
        setDemo(mode === "competition_demo");
      },
      () => { if (active) setDemo(false); },
    );
    return () => { active = false; };
  }, []);
  const path = window.location.pathname;
  if (path === "/welcome") return <Landing/>;
  if (demo === undefined) return <p role="status">Connecting to AutoraX…</p>;
  if (path !== "/track" && loginRequired && !signedIn) {
    return <OperatorLogin named={namedLogin} onLogin={() => setSignedIn(true)}/>;
  }
  return <CompetitionDemo.Provider value={demo}><ReviewerCredentialRequired.Provider value={reviewerCredentialRequired}>
    {path === "/track" ? <Customer/> : demo && path === "/" ? <Landing/> :
      <Workspace demo={demo} onLogout={signedIn ? () => {
        if (namedLogin) void api("/v1/workspace/operator-session", { method: "DELETE" }).catch(() => undefined);
        setOperatorAuthorization("");
        setSignedIn(false);
      } : undefined}/>}
  </ReviewerCredentialRequired.Provider></CompetitionDemo.Provider>;
}

function OperatorLogin({ named, onLogin }: { named: boolean; onLogin: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const credentials = new TextEncoder().encode(`${fields.get("username")}:${fields.get("password")}`);
    setBusy(true);
    setError("");
    try {
      if (named) {
        const { session } = await api<{ session: string }>("/v1/workspace/operator-session", {
          method: "POST", json: { login: fields.get("username"), password: fields.get("password") },
        });
        setOperatorAuthorization(`Bearer ${session}`);
      } else {
        const authorization = `Basic ${btoa(String.fromCharCode(...credentials))}`;
        await api("/v1/workspace/operator-session", { headers: { Authorization: authorization } });
        setOperatorAuthorization(authorization);
      }
      form.reset();
      onLogin();
    } catch {
      setError("Sign-in failed. Check your workspace credentials and connection.");
    } finally {
      setBusy(false);
    }
  }

  return <main className="auth-shell">
    <section className="auth-card" aria-labelledby="operator-sign-in">
      <div className="auth-brand"><BrandMark /><span>AutoraX</span></div>
      <h1 id="operator-sign-in">Operator sign-in</h1>
      <p>Access your logistics workspace.</p>
      <form className="auth-form" onSubmit={submit} aria-busy={busy}>
        <label className="field">Username
          <input name="username" autoComplete="username" required maxLength={120} />
        </label>
        <label className="field">Password
          <input name="password" type={showPassword ? "text" : "password"}
            autoComplete="current-password" required maxLength={256} />
        </label>
        <button className="auth-reveal" type="button" aria-pressed={showPassword}
          onClick={() => setShowPassword((visible) => !visible)}>{showPassword ? "Hide password" : "Show password"}</button>
        {error && <p className="state error" role="alert">{error}</p>}
        <button className="btn auth-submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
      <a className="auth-portal" href="/track">Customer portal</a>
    </section>
  </main>;
}

function Workspace({ demo, onLogout }: { demo: boolean; onLogout?: () => void }) {
  const models = useApi<ModelInfo[]>("/v1/models");
  const ready = useApi<{ status: string; database: string }>("/ready", 30_000);
  const pending = useApi<{ pending_approvals: number }>("/v1/approval-backlog", 15_000);
  const [theme, setTheme] = useTheme();
  const model = models.data?.[0] ?? null;
  const nPending = pending.data?.pending_approvals ?? 0;

  const nav = (to: string, label: string, icon: JSX.Element, count?: number) => (
    <NavLink to={to} end={to === "/"}>{icon}{label}{count ? <span className="count">{count}</span> : null}</NavLink>
  );

  return (
    <ModelCtx.Provider value={model}>
      <div className="shell">
        <aside className="rail">
          <div className="brand">
            <BrandMark />
            <div><div className="brand-name">AutoraX</div><div className="brand-sub">Logistics workspace</div></div>
          </div>
          {onLogout && <button className="btn" onClick={onLogout}>Sign out</button>}
          <nav className="nav" aria-label="Main navigation">
            {nav(demo ? "/operator" : "/", "Overview", Icon.overview)}
            {nav("/orders", "All Orders", Icon.queue)}
            {!demo && nav("/import", "Import orders", Icon.queue)}
            {nav("/queue", "Risk Queue", Icon.queue)}
            {nav("/actions", "Recovery Center", Icon.actions, nPending)}
            {nav("/scenarios", "Digital Twin", Icon.scenarios)}
            {nav("/workflows", "Automation", Icon.workflows)}
            {nav("/model-health", "Reports", Icon.health)}
            {nav("/knowledge", "Knowledge", Icon.knowledge)}
            {nav("/priority", "Priority Center", Icon.queue)}
            {nav("/supply-chain", "Supply Chain", Icon.queue)}
            {nav("/copilot", "AI Copilot", Icon.knowledge)}
            {nav("/incidents", "Incident Center", Icon.actions)}
            {nav("/communications", "Communications", Icon.workflows)}
            {nav("/administration", "Administration", Icon.actions)}
            <a href="/welcome">{Icon.overview}Product home</a>
          </nav>
          <div className="rail-foot">
            <div className="sysrow"><span>Service</span>
              <b><span className={`dot ${ready.error ? "bad" : ready.data ? "ok" : ""}`} />{ready.error ? "Unavailable" : ready.data ? "Connected" : "Checking…"}</b></div>
            <div className="theme-switch" role="group" aria-label="Theme">
              {(["system", "light", "dark"] as Theme[]).map((t) => (
                <button key={t} aria-pressed={theme === t} onClick={() => setTheme(t)}>{t[0].toUpperCase() + t.slice(1)}</button>
              ))}
            </div>
          </div>
        </aside>
        <div className="main">
          <main className="page">
            <Routes>
              <Route path="/" element={<Overview />} />
              <Route path="/orders" element={<Operator key="orders" view="orders"/>}/>
              <Route path="/operator" element={demo ? <Overview/> : <Operator/>}/>
              <Route path="/priority" element={<Operator key="priority" view="priority"/>}/>
              <Route path="/supply-chain" element={<Operator key="supply" view="supply"/>}/>
              <Route path="/copilot" element={<Operator key="copilot" view="copilot"/>}/>
              <Route path="/communications" element={<Operator key="communications" view="communications"/>}/>
              <Route path="/incidents" element={<AdministrationPage key="incidents" incidents/>}/>
              <Route path="/import" element={demo ? <p>Order import is unavailable in the competition demo.</p> : <OrderIntake/>}/>
              <Route path="/queue" element={<RiskQueue />} />
              <Route path="/events/:id" element={<EventDetailPage />} />
              <Route path="/actions" element={<Actions onChange={pending.reload} />} />
              <Route path="/administration" element={<AdministrationPage />} />
              <Route path="/knowledge" element={<Knowledge />} />
              <Route path="/scenarios" element={<Scenarios />} />
              <Route path="/workflows" element={<Workflows />} />
              <Route path="/model-health" element={<Health />} />
              <Route path="*" element={<div className="state empty"><b>Page not found</b>Use the menu on the left.</div>} />
            </Routes>
          </main>
        </div>
      </div>
    </ModelCtx.Provider>
  );
}

