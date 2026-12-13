import { useContext, useState } from "react";
import { useModel } from "../App";
import { CompetitionDemo } from "../demo";
import { apiFetch, apiUrl } from "../api/client";
import { HBars, PageHeader, Reliability, Stat, TierBadge, View, pct } from "../components";
import { useApi } from "../hooks";

interface Metrics { roc_auc?: number; average_precision?: number; precision: number; recall: number; n: number; late_rate: number }
interface Split { "overall@0.5": Metrics; "per_mode@0.5": Record<string, Metrics>; brier: number; brier_base_rate: number;
  tiers: Record<string, { rows: number; share: number; late_rate: number | null }>;
  reliability: { bin: string; n: number; mean_score: number; late_rate: number }[] }
interface Evaluation { model_version: string; evaluated_utc: string; validation: Split; test: Split }

const MODES = ["Same Day", "First Class", "Second Class", "Standard Class"];

export default function Health() {
  const model = useModel();
  const demo = useContext(CompetitionDemo);
  const [exportError, setExportError] = useState("");
  type Cohort = { predictions: number; labeled: number; false_positives: number; false_negatives: number; score_bins: number[] };
  const drift = useApi<{ current: Cohort; previous: Cohort; alert: string | null; model_version: string }>("/v1/models/drift",60000);
  const [days, setDays] = useState("30");
  const report = useApi<{metrics: Record<string,number | null>}>("/v1/recovery/report?days="+days,30000);
  const q = useApi<Evaluation>("/v1/models/evaluation");
  const csvPath = "/v1/recovery/report?format=csv&days=" + days;
  async function downloadCsv() {
    try {
      const response = await apiFetch(csvPath);
      if (!response.ok) throw new Error();
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = "recovery-report.csv";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setExportError("");
    } catch {
      setExportError("The recovery report could not be downloaded.");
    }
  }

  return (
    <>
      <PageHeader eyebrow="Reporting" title="Performance report"
        sub="A review of how the delivery-risk signal performed on held-out CSV test orders. These results do not describe live shipments or guarantee future delivery outcomes." />
      <section className="card stack"><div className="card-head"><h2>Recovery performance</h2>
        {demo ? <button className="btn" onClick={() => void downloadCsv()}>Export CSV</button> :
          <a className="btn" href={apiUrl(csvPath)}>Export CSV</a>}</div>
        {exportError && <p role="alert">{exportError}</p>}
        <label className="field">Cases opened in the last<select value={days} onChange={(e)=>setDays(e.target.value)}>
          {[7,30,90].map((n)=><option key={n} value={n}>{n} days</option>)}</select></label>
        <View q={report}>{({metrics:m})=><div className="stats">
          <Stat label="Decisions" value={m.decisions} foot={m.cases+" recovery cases"} />
          <Stat label="Decided within SLA" value={m.sla_compliance_pct==null?"—":m.sla_compliance_pct+"%"} foot="Of completed decisions" />
          <Stat label="Mean decision time" value={m.mean_decision_minutes==null?"—":m.mean_decision_minutes+" min"} />
          <Stat label="Sandbox acknowledgements" value={m.sandbox_receipts} />
          <Stat label="Simulated successes" value={m.simulated_successes} foot={m.simulated_outcomes+" simulated outcomes"} />
          <Stat label="Repeat interventions" value={m.repeat_intervention_shipments} foot="Shipments in this cohort" />
        </div>}</View></section>
      <div className="stats">
        <Stat label="Model" value={<span className="mono" style={{ fontSize: 17 }}>{model?.model_version ?? "…"}</span>} foot={model?.model_type?.replace(/_/g, " ")} />
        <Stat label="Trained (UTC)" value={<span style={{ fontSize: 20 }}>{model?.trained_utc.slice(0, 10) ?? "…"}</span>} foot="python -m ml.train" />
        <Stat label="Dataset fingerprint" value={<span className="mono" style={{ fontSize: 17 }}>{model?.dataset_sha256.slice(0, 12) ?? "…"}</span>} foot="SHA-256 of the DataCo clean file" />
        <Stat label="Feature schema" value={<span className="mono" style={{ fontSize: 17 }}>{model?.feature_schema_version ?? "…"}</span>} foot="20 features known at order time" />
      </div>
      <View q={drift}>{(d)=><section className="card stack"><div className="card-head"><h2>Operational model monitoring</h2>
        <span className="card-note">{d.model_version}</span></div>
        <div className="table-wrap"><table><thead><tr><th>Prediction window</th><th>Scored</th><th>Delivery labels</th><th>False positives</th><th>False negatives</th></tr></thead>
        <tbody>{([["Last 30 days",d.current],["Preceding 30 days",d.previous]] as const).map(([label,c])=>
          <tr key={label}><td>{label}</td><td>{c.predictions}</td><td>{c.labeled}</td><td>{c.labeled?c.false_positives:"—"}</td><td>{c.labeled?c.false_negatives:"—"}</td></tr>)}</tbody></table></div>
        <p className="small">{d.alert ?? (Math.min(d.current.labeled,d.previous.labeled)<30 ? "Degradation checks need 30 operator-recorded delivery labels in each window." : "No increase detected by the labeled-cohort error-rate check.")}</p>
      </section>}</View>
      <View q={q}>
        {(e) => (
          <div className="stack">
            <div className="grid-2">
              {(["validation", "test"] as const).map((k) => {
                const m = e[k]["overall@0.5"];
                return (
                  <section className="card" key={k}>
                    <div className="card-head"><h2>{k === "test" ? "Held-out test orders (used once)" : "Validation sample"}</h2>
                      <span className="card-note">{m.n.toLocaleString()} orders</span></div>
                    <div className="stats" style={{ gridTemplateColumns: "repeat(3, minmax(0, 1fr))" }}>
                      <Stat label="ROC-AUC" value={m.roc_auc?.toFixed(3)} />
                      <Stat label="Avg. precision" value={m.average_precision?.toFixed(3)} />
                      <Stat label="Brier" value={e[k].brier.toFixed(3)} foot={`base rate ${e[k].brier_base_rate.toFixed(3)}`} />
                    </div>
                    <h3>ROC-AUC within each shipping mode</h3>
                    <HBars unit="ROC-AUC within mode" max={1} format={(v) => v.toFixed(3)} tickFormat={(v) => v.toFixed(2)}
                      reference={{ value: 0.5, label: "0.5 = no ranking skill" }}
                      rows={MODES.filter((md) => e[k]["per_mode@0.5"][md]).map((md) => ({ label: md, value: e[k]["per_mode@0.5"][md].roc_auc ?? 0,
                        detail: `${e[k]["per_mode@0.5"][md].n.toLocaleString()} orders · ${pct(e[k]["per_mode@0.5"][md].late_rate)} late` }))} />
                    <h3>Tiers</h3>
                    <div className="table-wrap">
                      <table><thead><tr><th>Tier</th><th className="num">Share of orders</th><th className="num">Observed late rate (test data)</th></tr></thead>
                        <tbody>{(["HIGH", "MEDIUM", "LOW"] as const).map((t) => (
                          <tr key={t}><td><TierBadge tier={t} /></td><td className="num">{pct(e[k].tiers[t]?.share)}</td>
                            <td className="num">{pct(e[k].tiers[t]?.late_rate)}</td></tr>))}</tbody></table>
                    </div>
                    <h3>Calibration: score vs observed late rate</h3>
                    <Reliability rows={e[k].reliability} />
                  </section>
                );
              })}
            </div>
            <section className="card">
              <div className="card-head"><h2>Read this before using the score</h2></div>
              <ul className="checklist">
                <li>The score is a model risk rating. Calibration holds only where most test orders fall, so it is never shown as a percentage chance (LD-13).</li>
                <li>Outside Same Day, ROC-AUC within a mode is about 0.5: the model mostly reflects the shipping mode's base rate.</li>
                <li>Same Day orders placed after 12:00 are almost always late in this dataset. That is a dataset pattern, not a real-world cause.</li>
                <li>Tier thresholds use a demo cost ratio of 1.0 (config/thresholds.yaml). Test results do not prove performance on a real operation (LD-21).</li>
              </ul>
              <p className="muted small" style={{ marginBottom: 0 }}>Evaluated {e.evaluated_utc} · {e.model_version}</p>
            </section>
          </div>
        )}
      </View>
    </>
  );
}
