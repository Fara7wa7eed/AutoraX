import { useContext, useState } from "react";
import { CompetitionDemo } from "../demo";
import { Link } from "react-router-dom";
import { api, ApiError, type EventDetail, type RunResult, type Scenario, type StrategyMeta, type StrategySelection } from "../api/client";
import { DataMode, PageHeader, View } from "../components";
import { useApi } from "../hooks";
import { policyTakeaway } from "./policyReading";
import { NetworkMap, type NetLink, type NetNode } from "../visuals";

const money = (v: number) => (Math.abs(v) >= 1e6 ? `$${(v / 1e6).toFixed(2)}M` : `$${Math.round(v).toLocaleString()}`);
const delta = (v: number, unit = "") => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}${unit}`;
const signedMoney = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${money(Math.abs(v))}`;
const STRATEGY_GUIDANCE: Record<string, { name: string; explanation: string; fit: string; tradeoff: string }> = {
  "STRAT-00": { name: "No additional action", explanation: "Continue without an additional recovery action.", fit: "Use as the comparison point.", tradeoff: "Avoids extra recovery cost, but leaves the disruption unaddressed." },
  "STRAT-01": { name: "Alternate supplier", explanation: "Ask an approved backup supplier to cover the affected stock.", fit: "May suit supplier disruptions; alternate capacity is assumed.", tradeoff: "Can restore supply sooner, but may cost more and alternate capacity is not verified." },
  "STRAT-02": { name: "Expedite open orders", explanation: "Request faster delivery for orders already placed.", fit: "May suit cases where faster replenishment is modeled as feasible.", tradeoff: "May improve availability sooner, with an estimated cost increase." },
  "STRAT-03": { name: "Increase buffer stock", explanation: "Keep more of the affected products on hand.", fit: "May suit cases where the configured stock buffer is modeled as feasible.", tradeoff: "Can reduce shortfalls, but depends on stock being available and may add cost." },
  "STRAT-04": { name: "Split sourcing", explanation: "Share the order between the main supplier and a backup.", fit: "May spread supplier exposure; alternate capacity is assumed.", tradeoff: "Reduces reliance on one source, but adds coordination and assumed capacity." },
  "STRAT-05": { name: "Faster warehouse replenishment", explanation: "Route stock through another warehouse if it can arrive sooner.", fit: "Check that the alternate warehouse can handle the order.", tradeoff: "Stock could arrive sooner if the alternate route is available." },
  "STRAT-06": { name: "Alternate supplier + buffer", explanation: "Combine alternate sourcing with additional buffer stock.", fit: "May suit supplier disruption when both options are modeled as feasible.", tradeoff: "Combines two recovery levers, which may improve supply but usually costs more." },
};
interface TwinRecommendation { recommendation_id: string; status: string; recommendation: { summary: string;
  selected_strategy_id: string; selected_strategy_reason: string; evidence_status: string;
  knowledge_evidence: { document_name: string; rule_id: string | null; version: string; excerpt: string }[];
  missing_information: string[]; assumptions: string[]; execution_performed: false } }
interface PolicySearch { evidence_status: string; hits: { chunk_id: string; rule_id: string | null; section: string;
  title: string; text: string; score: number; doc_version: string }[] }

function StrategyBars({ rows, ceiling, format, label }: {
  rows: { name: string; value: number; highlighted: boolean }[];
  ceiling: number; format: (value: number) => string; label: string;
}) {
  return <ul className="strategy-bars" aria-label={label}>
    {rows.map((row) => <li key={row.name}>
      <div><span>{row.name}</span><strong>{format(row.value)}</strong></div>
      <span className="strategy-track" aria-hidden="true">
        <span className={row.highlighted ? "highlighted" : ""} style={{ width: `${Math.max(0, Math.min(100, row.value * 100 / ceiling))}%` }} />
      </span>
    </li>)}
  </ul>;
}

function Severity({ n }: { n: number }) {
  return <span className="sev" title={`severity ${n}/5`} aria-label={`severity ${n} of 5`}>
    {[1, 2, 3, 4, 5].map((i) => <i key={i} className={i <= n ? "on" : ""} />)}</span>;
}

function OrderEvidence() {
  const [search, setSearch] = useState("");
  const [orderId, setOrderId] = useState("");
  const orders = useApi<{ items: EventDetail["event"][] }>("/v1/events?limit=150");
  const [detail, setDetail] = useState<EventDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const choices = (orders.data?.items ?? []).filter(order => order.data_class !== "real_historical_benchmark")
    .filter(order => order.event_id === orderId || order.source_record_id.toLowerCase().includes(search.trim().toLowerCase()));

  async function selectOrder(id: string) {
    setOrderId(id);
    setDetail(null);
    setError("");
    if (!id) return;
    setLoading(true);
    try { setDetail(await api<EventDetail>(`/v1/events/${encodeURIComponent(id)}`)); }
    catch (problem) { setError((problem as ApiError).message); }
    finally { setLoading(false); }
  }

  const prediction = detail?.predictions[0];
  const recommendation = detail?.recommendations[0];
  const evidence = recommendation?.payload as { risk_summary?: string; summary?: string } | undefined;
  return <section className="card stack">
    <h2>Order evidence</h2>
    <label className="field">Search recent order references
      <input value={search} onChange={event => setSearch(event.target.value)} />
    </label>
    <label className="field">Select an order
      <select value={orderId} disabled={loading} onChange={event => void selectOrder(event.target.value)}>
        <option value="">Choose an order</option>
        {choices.map(order => <option key={order.event_id} value={order.event_id}>{order.source_record_id}</option>)}
      </select>
    </label>
    {orders.error && <p role="alert">Could not load stored orders.</p>}
    {orders.data && !choices.length && <p>No recent orders match this search.</p>}
    {loading && <p role="status">Loading stored order evidence…</p>}
    {error && <p role="alert">{error}</p>}
    {detail && <>
      <p><strong>{detail.event.source_record_id}</strong> · {detail.event.data_class.replace(/_/g, " ")}</p>
      <p>{prediction ? `Model risk score ${prediction.risk_score.toFixed(3)} · ${prediction.model_version}` : "Risk score unavailable"}</p>
      <p>{evidence?.summary || evidence?.risk_summary ||
        (recommendation ? `Review status ${recommendation.status.replace(/_/g, " ")}` : "No recovery recommendation recorded")}</p>
      <Link to={`/events/${encodeURIComponent(detail.event.event_id)}`}>Open order evidence and review</Link>
      <p className="muted">The network scenarios below use separate simulation inputs. Confirm applicability to the selected order before proposing a strategy.</p>
    </>}
  </section>;
}

export default function Scenarios() {
  const demo = useContext(CompetitionDemo);
  const q = useApi<{ scenarios: Scenario[]; strategies: StrategyMeta[]; selections: StrategySelection[]; disclosure: string }>("/v1/scenarios");
  const net = useApi<{ nodes: NetNode[]; links: NetLink[] }>("/v1/twin/network");
  const [selected, setSelected] = useState("");
  const [result, setResult] = useState<RunResult | null>(null);
  const [savedChoice, setSavedChoice] = useState<StrategySelection | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [saveBusy, setSaveBusy] = useState(false);
  const [saveErr, setSaveErr] = useState<string | null>(null);
  const [operational, setOperational] = useState<TwinRecommendation | null>(null);
  const [recommendBusy, setRecommendBusy] = useState(false);
  const [recommendErr, setRecommendErr] = useState<string | null>(null);
  const [policyByStrategy, setPolicyByStrategy] = useState<Record<string, { loading?: boolean; data?: PolicySearch; error?: string }>>({});

  async function run(id: string) {
    setSelected(id);
    setBusy(true);
    setErr(null);
    setResult(null);
    setSavedChoice(null);
    setOperational(null);
    setPolicyByStrategy({});
    setRecommendErr(null);
    setSaveErr(null);
    try {
      const next = await api<RunResult>("/v1/scenarios/run", { method: "POST", json: { scenario_id: id } });
      setResult(next);
      setSavedChoice(q.data?.selections.find((s) => s.scenario_id === id) ?? null);
    } catch (e) {
      setErr((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  }

  async function loadPolicyEvidence(strategyId: string, query: string) {
    if (policyByStrategy[strategyId]?.data || policyByStrategy[strategyId]?.loading) return;
    setPolicyByStrategy((prev) => ({ ...prev, [strategyId]: { loading: true } }));
    try {
      const data = await api<PolicySearch>("/v1/rag/search", { method: "POST", json: { query, k: 4 } });
      setPolicyByStrategy((prev) => ({ ...prev, [strategyId]: { data } }));
    } catch (e) {
      setPolicyByStrategy((prev) => ({ ...prev, [strategyId]: { error: (e as ApiError).message } }));
    }
  }

  async function saveSelection(strategyId: string) {
    if (!result) return;
    setSaveBusy(true);
    setSaveErr(null);
    try {
      const saved = await api<StrategySelection>("/v1/scenarios/selection", { method: "PUT", json: {
        scenario_id: result.scenario_id, strategy_id: strategyId, run_ids: result.run_ids,
      } });
      setSavedChoice(saved);
      q.reload();
    } catch (e) { setSaveErr((e as ApiError).message); }
    finally { setSaveBusy(false); }
  }

  async function createRecommendation() {
    if (!selected) return;
    const active = savedChoice?.scenario_id === selected
      ? savedChoice
      : q.data?.selections.find((s) => s.scenario_id === selected) ?? null;
    if (!active && result?.scenario_id !== selected) return;
    setRecommendBusy(true);
    setRecommendErr(null);
    try {
      const payload: { scenario_id: string; selected_strategy_id?: string } = { scenario_id: selected };
      if (active) payload.selected_strategy_id = active.strategy_id;
      setOperational(await api<TwinRecommendation>("/v1/disruptions/recommend", { method: "POST", json: payload }));
    } catch (e) { setRecommendErr((e as ApiError).message); }
    finally { setRecommendBusy(false); }
  }

  return (
    <>
      <PageHeader eyebrow="Planning" title="Strategies" badge={<DataMode mode="simulation" />}
        sub="Compare recovery options for a supply disruption using the same simulated scenario. Save a preferred option for planning; this does not approve or apply it." />
      {!demo && <OrderEvidence />}
      <View q={q}>
        {(d) => {
          const name = (s: string) => {
            const dataName = d.strategies.find((x) => x.strategy_id === s)?.strategy_name;
            return dataName && dataName !== s ? dataName : STRATEGY_GUIDANCE[s]?.name ?? s;
          };
          const metric = (strategyId: string, key: string) => {
            const value = result?.metrics[strategyId]?.[key];
            return typeof value === "number" ? value : undefined;
          };
          const ref = metric("REF", "service_level_pct_mean");
          const sel = d.scenarios.find((x) => x.scenario_id === selected);
          const persisted = d.selections.find((s) => s.scenario_id === selected) ?? null;
          const activeChoice = savedChoice && result && savedChoice.scenario_id === result.scenario_id ? savedChoice : persisted;
          const choiceId = activeChoice?.strategy_id;
          const noActionService = metric("STRAT-00", "service_level_pct_mean");
          const noActionCost = metric("STRAT-00", "total_cost_usd_mean");
          const noActionDays = metric("STRAT-00", "max_recovery_days_mean");
          return (
            <div className="grid-3">
              <section className="card">
                <div className="card-head"><h2>Disruptions</h2><span className="card-note">{d.scenarios.length} scenarios</span></div>
                <div className="scen-list">
              {d.scenarios.map((s) => {
                    const saved = d.selections.find((x) => x.scenario_id === s.scenario_id);
                    return <button key={s.scenario_id} className="scen" aria-pressed={s.scenario_id === selected} disabled={busy}
                            onClick={() => run(s.scenario_id)} aria-label={`Compare ${s.scenario_family.replace(/_/g, " ")} recovery options`}>
                      <span className="scen-id">Disruption</span>
                      <span style={{ minWidth: 0 }}>
                        <span className="scen-fam">{s.scenario_family.replace(/_/g, " ")}</span>
                        <span className="scen-meta" style={{ display: "block" }}>
                          Days {s.event_start_day}–{s.event_end_day}</span>
                        {saved && <span className="saved-scenario">Saved: {name(saved.strategy_id)}</span>}
                      </span>
                      <Severity n={Number(s.severity_1_to_5)} />
                    </button>;
                  })}
                </div>
              </section>
              <div className="stack span-2">
              <section className="card">
                <div className="card-head"><h2>Supply network</h2>
                  <span className="card-note">{sel ? `${sel.scenario_family.replace(/_/g, " ")} · severity ${sel.severity_1_to_5} of 5` : "Choose a disruption to view its impact"}</span></div>
                {net.data ? <NetworkMap nodes={net.data.nodes} links={net.data.links}
                  down={sel ? [sel.disrupted_supplier_id, sel.disrupted_warehouse_node_id].filter(Boolean) : []}
                  affected={result && result.scenario_id === selected ? result.params.affected_products : []} />
                  : <div className="state" aria-busy="true">Loading the network…</div>}
              </section>
              <section className="card">
                <div className="card-head"><h2>Compare recovery options</h2>
                  <span className="card-note">simulation estimates</span></div>
                {err && <div className="state error" role="alert">{err}</div>}
                {!result && !busy && !err && (
                  <div className="state empty"><b>Choose a disruption to compare options</b>Each recovery option is compared with continuing without an additional recovery action.</div>
                )}
                {busy && !result && <div className="state" aria-busy="true">Simulating 8 runs × 30 replications…</div>}
                {result && (
                  <div className={busy ? "refetching stack" : "stack"}>
                    <div className="stat">
                      <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                        <button className="btn" disabled={recommendBusy} onClick={() => void createRecommendation()}>
                          {recommendBusy ? "Preparing evidence…" : activeChoice?.scenario_id === result.scenario_id
                            ? "Send saved choice for review" : "Send top result for review"}</button>
                        <Link className="btn ghost" to="/actions">Open approval queue</Link>
                      </div>
                      <p className="muted small" style={{ margin: "8px 0 0" }}>This sends the {activeChoice?.scenario_id === result.scenario_id ? "saved choice" : "top simulation result"} to the existing evidence-based human review queue. It does not apply a strategy.</p>
                      {recommendErr && <p className="small" style={{ color: "var(--bad)" }}>{recommendErr}</p>}
                      {operational && <div className="selection-saved" style={{ marginTop: 12 }}>
                          <b>Evidence-based review prepared · {operational.status.replace(/_/g, " ")}</b>
                        <span>{operational.recommendation.summary}</span>
                        <span><b>Why this choice:</b> {operational.recommendation.selected_strategy_reason}</span>
                        <span>Delivery-policy retrieval: {operational.recommendation.evidence_status.replace(/_/g, " ")}</span>
                          {operational.recommendation.knowledge_evidence.map((e, i) => <span className="rule" key={`${e.document_name}-${i}`}>
                          {e.document_name}<br />{e.excerpt}</span>)}
                        {operational.recommendation.missing_information.map((m) => <span key={m}>Unavailable: {m}</span>)}
                        {operational.recommendation.assumptions.map((a) => <span key={a}>Assumption: {a}</span>)}
                        <span>This is a Digital Twin planning recommendation. It awaits human review and has not been applied.</span>
                      </div>}
                    </div>
                    <div className="best">
                      <span className="best-id" data-testid="best-strategy">{name(result.best_strategy)}</span>
                      <span><b>Recommended by the scenario comparison</b><br />
                        <span className="muted small">Highest modeled delivery coverage, with lower estimated cost used to break ties. You choose what to save.</span></span>
                    </div>
                    <p className="sim-note muted small" style={{ margin: 0 }}>{d.disclosure}</p>
                    <div>
                      <h3 style={{ marginTop: 0 }}>Simulated demand met</h3>
                      {ref !== undefined && <p className="muted small">Without disruption: {ref.toFixed(1)}%</p>}
                      <StrategyBars label="Simulated demand met" ceiling={100} format={(value) => `${value.toFixed(1)}%`}
                        rows={result.ranking.map((row) => ({ name: name(row.strategy_id), value: row.service_level_pct_mean,
                          highlighted: row.strategy_id === result.best_strategy }))} />
                    </div>
                    <div>
                      <h3>Estimated total cost (simulated USD)</h3>
                      <StrategyBars label="Estimated cost by strategy" ceiling={Math.max(1, ...result.ranking.map((row) => row.total_cost_usd_mean))}
                        format={money} rows={result.ranking.map((row) => ({ name: name(row.strategy_id), value: row.total_cost_usd_mean,
                          highlighted: row.strategy_id === result.best_strategy }))} />
                    </div>
                    <p className="muted small">Save a strategy to keep it with this comparison. To request a decision, send the saved choice for review.</p>
                    <div className="table-wrap">
                      <table>
                        <thead><tr><th>Option and when it may fit</th><th className="num">Demand met</th><th className="num">Service change vs no action</th>
                          <th className="num">Cost change vs no action</th><th className="num">Unmet units</th>
                          <th className="num" title="Mean change in the simulated span of days with stockouts">Shortage span change</th>
                          <th className="num">Estimated total cost</th><th>Selection</th></tr></thead>
                        <tbody>{result.ranking.map((r) => {
                          const guide = STRATEGY_GUIDANCE[r.strategy_id];
                          const serviceChange = noActionService === undefined ? undefined : r.service_level_pct_mean - noActionService;
                          const costChange = noActionCost === undefined ? undefined : r.total_cost_usd_mean - noActionCost;
                          const days = metric(r.strategy_id, "max_recovery_days_mean");
                          const daysChange = days === undefined || noActionDays === undefined ? undefined : days - noActionDays;
                          const saved = choiceId === r.strategy_id;
                          const rank = result.ranking.findIndex((row) => row.strategy_id === r.strategy_id) + 1;
                          const evidence = policyByStrategy[r.strategy_id];
                          const policyQuery = [sel?.scenario_family, sel?.disrupted_supplier_id, sel?.disrupted_warehouse_node_id,
                            name(r.strategy_id), guide?.explanation, "delivery policy recovery procedure"].filter(Boolean).join(" ");
                          return (
                            <tr key={r.strategy_id} className={`${r.strategy_id === result.best_strategy ? "selected " : ""}${saved ? "chosen" : ""}`}>
                              <td className="strategy-description">
                                <b>{name(r.strategy_id)}</b>
                                {r.strategy_id === result.best_strategy && <span className="pill sim">Recommended option</span>}
                                <span>{guide?.explanation ?? "See the strategy name and simulated outcomes."}</span>
                                <small>{guide?.fit ?? "Compare the simulated outcomes and planning assumptions."}</small>
                                <small><b>What to weigh:</b> {guide?.tradeoff ?? "Compare the estimated benefit and cost; availability is not verified."}</small>
                                <details onToggle={(e) => { if (e.currentTarget.open) void loadPolicyEvidence(r.strategy_id, policyQuery); }}>
                                  <summary>Why this strategy?</summary>
                                  <div className="stack small" style={{ paddingTop: 8 }}>
                                    <span><b>Why it ranks here:</b> {r.strategy_id === result.best_strategy
                                      ? "Met the most demand in the simulation. If options tied, the lower-cost option ranked first."
                                      : `Alternative option, ranked ${rank} of ${result.ranking.length} in this comparison.`}</span>
                                    <span><b>Scenario factors:</b> {sel?.scenario_family.replace(/_/g, " ")}; severity {sel?.severity_1_to_5 || "unavailable"} of 5;
                                      {result.params.affected_products.length ? `${result.params.affected_products.length} affected product groups.` : "Affected product information unavailable."}</span>
                                    <span><b>Expected benefit:</b> simulated demand met {r.service_level_pct_mean.toFixed(1)}% and
                                      {serviceChange === undefined ? " service change unavailable" : ` ${delta(serviceChange, " points")} vs no additional action`}.</span>
                                    <span><b>Cost trade-off:</b> {costChange === undefined ? "comparison unavailable" : `${signedMoney(costChange)} vs no additional action`} ·
                                      {Math.round(r.unmet_units_mean).toLocaleString()} modeled units unmet.
                                      {daysChange === undefined ? " Recovery-time change unavailable." : ` Recovery-time change ${daysChange.toFixed(1)} days.`}</span>
                                    <span><b>Estimate range:</b> uncertainty interval is unavailable. These are average estimates across {result.n_replications} simulated runs; actual results may differ.</span>
                                    {evidence?.loading && <span>Looking up related policies…</span>}
                                    {evidence?.error && <span role="alert">Policy search unavailable: {evidence.error}</span>}
                                    {evidence?.data && (evidence.data.hits.length ? <details className="policy-references">
                                      <summary>Related policies ({evidence.data.hits.length})</summary>
                                      <ul>{evidence.data.hits.map(hit => {
                                        const takeaway = policyTakeaway(hit.text);
                                        return <li key={hit.chunk_id}>
                                          <b>{hit.title.replace(/\.md$/i, "")}</b>
                                          {takeaway ? <p>{takeaway.text}</p> : <details>
                                            <summary>Read excerpt</summary><p>{hit.text}</p>
                                          </details>}
                                        </li>;
                                      })}</ul>
                                    </details> : <span>No matching policy was found for this option.</span>)}
                                  </div>
                                </details>
                              </td>
                              <td className="num">{r.service_level_pct_mean.toFixed(1)}%</td>
                              <td className="num">{serviceChange === undefined ? "—" : delta(serviceChange, " pts")}</td>
                              <td className="num">{costChange === undefined ? "—" : signedMoney(costChange)}</td>
                              <td className="num">{Math.round(r.unmet_units_mean).toLocaleString()}</td>
                              <td className="num">{daysChange === undefined ? "—" : `${daysChange < 0 ? `${Math.abs(daysChange).toFixed(1)} fewer` : daysChange > 0 ? `${daysChange.toFixed(1)} more` : "No change"} days`}</td>
                              <td className="num">{money(r.total_cost_usd_mean)}</td>
                              <td><button className={`btn sm ${saved ? "ghost" : ""}`} disabled={saveBusy || saved}
                                onClick={() => void saveSelection(r.strategy_id)}>{saved ? "Saved" : saveBusy ? "Saving…" : "Save for planning"}</button></td>
                            </tr>
                          );
                        })}</tbody>
                      </table>
                    </div>
                    {saveErr && <div className="state error" role="alert">{saveErr}</div>}
                    {savedChoice?.scenario_id === result.scenario_id && <div className="selection-saved" role="status">
                      <b>Saved for planning: {name(savedChoice.strategy_id)}</b><span>You can now send this choice for planner review. Approval records a planning decision.</span>
                    </div>}
                    <p className="muted small" style={{ margin: 0 }}>Compared across {result.n_replications} simulated runs using the same scenario and assumptions.</p>
                  </div>
                )}
              </section>
              </div>
            </div>
          );
        }}
      </View>
    </>
  );
}
