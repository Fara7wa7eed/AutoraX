import { useState } from "react";
import { api, type RunResult, type Scenario } from "../api/client";
import { useApi } from "../hooks";

export default function StrategyLab() {
  const catalog = useApi<{scenarios:Scenario[]}>("/v1/scenarios");
  const [scenario,setScenario] = useState("");
  const [result,setResult] = useState<RunResult|null>(null);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");

  async function compare() {
    setBusy(true);
    setResult(null);
    setError("");
    try {
      setResult(await api<RunResult>("/v1/scenarios/run",{method:"POST",
        json:{scenario_id:scenario,n_replications:8}}));
    } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }

  return <details className="card">
    <summary><strong>Compare Digital Twin scenarios</strong></summary>
    <div className="stack" style={{marginTop:16}}>
      <p>Choose a benchmark disruption to compare planning alternatives. These estimates use simulation data. Shipment approval uses the operational recommendation below.</p>
      <label className="field">Simulation scenario<select value={scenario} disabled={busy} onChange={event=>{setScenario(event.target.value);setResult(null)}}>
        <option value="">Choose a scenario</option>
        {catalog.data?.scenarios.map(item=><option key={item.scenario_id} value={item.scenario_id}>
          {item.scenario_family.replace(/_/g," ")} · {item.scenario_id}
        </option>)}
      </select></label>
      <button className="btn" disabled={!scenario||busy} onClick={()=>void compare()}>{busy?"Running simulation…":"Compare options"}</button>
      {(error||catalog.error) && <p role="alert">{error||catalog.error?.message}</p>}
      {result && <div className="table-wrap"><table><thead><tr>
        <th>Strategy</th><th>Delivery coverage</th><th>Estimated cost</th><th>Recovery time</th><th>Unmet units</th>
      </tr></thead><tbody>{result.ranking.map(row=>{
        const duration=result.metrics[row.strategy_id]?.max_recovery_days_mean;
        return <tr key={row.strategy_id}><td>{row.strategy_id}</td><td>{row.service_level_pct_mean.toFixed(1)}%</td>
          <td>{new Intl.NumberFormat("en",{style:"currency",currency:"USD",maximumFractionDigits:0}).format(row.total_cost_usd_mean)}</td>
          <td>{typeof duration==="number"?duration.toFixed(1)+" d":"Unavailable"}</td><td>{row.unmet_units_mean.toFixed(1)}</td></tr>;
      })}</tbody></table></div>}
    </div>
  </details>;
}
