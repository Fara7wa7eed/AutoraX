import { CompetitionDemo } from "../demo";
import WorkflowInventory from "./WorkflowInventory";
import { useContext, useState } from "react";
import { Link } from "react-router-dom";
import { api, type AutomationImpact, type OrderProcessingStatus } from "../api/client";
import { PageHeader, StatusPill, TierBadge, View, fmtDate } from "../components";
import { useApi } from "../hooks";

function OrderProcessingCenter() {
  const [operatorToken, setOperatorToken] = useState("");
  const [batchChoice, setBatchChoice] = useState("10");
  const [customSize, setCustomSize] = useState("10");
  const [submitting, setSubmitting] = useState(false);
  const [triggerError, setTriggerError] = useState<string | null>(null);
  const status = useApi<OrderProcessingStatus>("/v1/order-processing/status", 3000);
  const selectedSize = batchChoice === "custom" ? Number(customSize) : Number(batchChoice);
  const running = status.data?.current_execution?.status === "running";
  const progress = status.data?.total_available
    ? Math.min(100, status.data.processed * 100 / status.data.total_available) : 0;

  async function processNext() {
    setSubmitting(true); setTriggerError(null);
    try {
      await api(`/v1/order-processing/process-next?batch_size=${selectedSize}`, { method: "POST", headers: { "X-Operator-Token": operatorToken } });
      status.reload();
    } catch (e) {
      setTriggerError(e instanceof Error ? e.message : "Could not start order processing.");
    } finally { setSubmitting(false); }
  }

  return <section className="card stack" aria-labelledby="order-center-heading">
    <div className="card-head"><div><span className="eyebrow">CSV automation</span><h2 id="order-center-heading">CSV order processing</h2></div>
      <span className="card-note">Starts a batch on request</span></div>
    {status.error && !status.data ? <div className="state error">Could not load order progress: {status.error.message}<button className="button" onClick={status.reload}>Try again</button></div> : null}
    {status.data ? <>
      <div className="stats" aria-label="CSV order processing totals">
        <div className="stat"><span className="stat-label">Available in CSV</span><span className="stat-value">{status.data.total_available.toLocaleString()}</span></div>
        <div className="stat"><span className="stat-label">Processed</span><span className="stat-value">{status.data.processed.toLocaleString()}</span></div>
        <div className="stat"><span className="stat-label">Remaining</span><span className="stat-value">{status.data.remaining.toLocaleString()}</span></div>
        <div className="stat"><span className="stat-label">Failed orders</span><span className="stat-value">{status.data.failed.toLocaleString()}</span></div>
      </div>
      <div className="stack" style={{ gap: 8 }}>
        <div className="card-head"><b>Processing progress</b><span className="card-note">{progress.toFixed(1)}%</span></div>
        <div role="progressbar" aria-label="CSV orders processed" aria-valuemin={0} aria-valuemax={status.data.total_available}
          aria-valuenow={status.data.processed} style={{ height: 9, borderRadius: 9, overflow: "hidden", background: "var(--line)" }}>
          <div style={{ height: "100%", width: `${progress}%`, background: "var(--accent)", transition: "width 200ms ease" }} />
        </div>
      </div>
      <div className="grid-2">
        <div className="selection-saved"><b>Current batch</b>
          <span>{status.data.current_execution ? <StatusPill status={status.data.current_execution.status} /> : "Waiting for the first n8n run"}</span>
          {status.data.current_execution?.stage ? <span className="muted small">{stageLabel(status.data.current_execution.stage)}</span> : null}
          <span>Last completed: {status.data.last_processing_at ? fmtDate(status.data.last_processing_at) : "No completed run yet"}</span>
        </div>
        <div className="selection-saved"><b>Latest batch results</b>
          <span>{status.data.last_batch.processed.toLocaleString()} orders assessed</span>
          <span style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
            {(["LOW", "MEDIUM", "HIGH"] as const).map((tier) => <span key={tier} style={{ display: "flex", alignItems: "center", gap: 5 }}>
              <TierBadge tier={tier} /> {status.data!.last_batch.tiers[tier]}
            </span>)}
          </span>
          {status.data.last_batch.event_ids.length ? <div className="small stack" style={{ gap: 4, marginTop: 4 }}>
            {status.data.last_batch.event_ids.slice(0, 5).map((id) => <Link key={id} className="mono" to={`/events/${encodeURIComponent(id)}`}>Open processed order →</Link>)}
            {status.data.last_batch.event_ids.length > 5 ? <span className="muted">and {status.data.last_batch.event_ids.length - 5} more</span> : null}
          </div> : <span className="muted small">No assessed orders in the latest batch.</span>}
        </div>
      </div>
      {status.data.remaining === 0 ? <div className="state empty"><b>All CSV orders are processed.</b> Newly appended rows will appear here after refreshing the progress data.</div> : null}
      {status.data.current_execution?.status === "failed" ? <div className="state error">The latest workflow run failed. Saved CSV processing progress has not advanced for an incomplete batch, so it can be retried.</div> : null}
      {status.error ? <p className="muted small" role="status">Progress refresh failed; showing the last saved status.</p> : null}
    </> : status.loading ? <div className="state">Loading saved CSV progress…</div> : null}
    <div className="grid-2" style={{ alignItems: "end" }}>
      <label className="field">Batch operator credential<input type="password" autoComplete="off" value={operatorToken} onChange={(e) => setOperatorToken(e.target.value)} /></label>
      <label className="field">Orders in this batch
        <select value={batchChoice} onChange={(e) => setBatchChoice(e.target.value)}>
          {["1", "5", "10", "25", "50"].map((n) => <option key={n} value={n}>{n} orders</option>)}
          <option value="custom">Custom</option>
        </select>
      </label>
      {batchChoice === "custom" ? <label className="field">Custom batch size
        <input type="number" min={1} max={500} value={customSize} onChange={(e) => setCustomSize(e.target.value)} />
      </label> : <div className="muted small">Custom size: 1–500 orders.</div>}
    </div>
    {triggerError ? <div className="state error" role="alert">{triggerError}</div> : null}
    <div className="card-head" style={{ flexWrap: "wrap" }}>
      <p className="muted small" style={{ margin: 0, maxWidth: 670 }}>{status.data?.execution_disclosure ?? "Workflow results are recorded for CSV test orders; no shipment changes are executed."}</p>
      <button className="button primary" onClick={processNext} disabled={submitting || running || !Number.isInteger(selectedSize) || selectedSize < 1 || selectedSize > 500 || status.data?.remaining === 0}>
        {submitting ? "Starting workflow…" : running ? "Processing orders…" : status.data?.remaining === 0 ? "All orders processed" : "Run a batch now"}
      </button>
    </div>
  </section>;
}

const WORKFLOW_CARDS = [
  ["gmail_digest", "Daily email report", "Sends the configured recipient a daily summary of processed orders and activity."],
  ["strategy_followup", "Strategy decision follow-up", "Records the planning follow-up after a reviewer approves a recommendation."],
  ["website_test_followup", "Submitted order follow-up", "Records a follow-up for an order submitted through the shipment API."],
  ["telegram_test", "Telegram connection check", "Verifies that n8n can reach the configured Telegram chat."],
  ["order_processing", "CSV order assessment", "Continues from the last saved CSV row and prepares recommendations for high-risk orders."],
  ["telegram_alerts", "High-risk Telegram alerts", "Sends queued alerts and records delivery when Telegram confirms it."],
  ["rag_ingestion", "Knowledge indexing", "Updates the document collection used to answer questions."],
] as const;

function stageLabel(stage: string | null) {
  if (!stage) return "No step recorded";
  const batch = /^batch_processed_(\d+)$/.exec(stage);
  if (batch) return `${Number(batch[1]).toLocaleString()} orders in the batch`;
  return ({ assessing_orders: "Assessing CSV orders", source_exhausted: "Reached the end of the CSV",
    reading_csv: "Reading the CSV", delivered: "Delivery confirmed" } as Record<string, string>)[stage] ?? stage.replace(/_/g, " ");
}

interface KnowledgeHealthSummary {
  documents: number;
  active_chunks: number;
  by_status: Record<string, number>;
  failed_documents: { doc_id: string; document_name: string; error: string | null }[];
}

function originLabel(origin: string) {
  return ({ real_historical_benchmark: "CSV test orders", synthetic_test: "Synthetic test",
    operational_input: "User-entered shipment", digital_twin_simulation: "Digital Twin simulation",
    cross_provenance_digest: "Multi-source daily report", telegram_test: "Telegram test",
    unattributed: "Origin unavailable" } as Record<string, string>)[origin] ?? origin.replace(/_/g, " ");
}

function SourceBar({ title, data, note }: { title: string; data: { records: number; processed: number; risks_detected: number }; note: string }) {
  const share = data.records ? Math.min(100, 100 * data.processed / data.records) : 0;
  return <div className="card" style={{ padding: 14 }}>
    <div className="card-head"><h3>{title}</h3><span className="card-note">{data.records.toLocaleString()} records</span></div>
    <div aria-label={`${title}: ${data.processed} of ${data.records} processed`} role="img"
      style={{ height: 8, borderRadius: 8, background: "var(--line)", overflow: "hidden", margin: "8px 0" }}>
      <div style={{ width: `${share}%`, height: "100%", background: "var(--sim)" }} />
    </div>
    <p className="small" style={{ margin: 0 }}>{data.processed.toLocaleString()} assessed · {data.risks_detected.toLocaleString()} medium/high risk flags</p>
    <p className="muted small" style={{ margin: "4px 0 0" }}>{note}</p>
  </div>;
}

interface TrialBudget {
  configured: boolean;
  guard_enabled: boolean;
  confirmed_used?: number;
  remaining?: number;
  reserved?: number;
  scheduled_remaining?: number;
  days_remaining?: number;
  emergency_remaining?: number;
}

function TrialBudgetSummary() {
  const budget = useApi<TrialBudget>("/v1/automation/trial-budget", 30_000);
  return <section className="card stack">
    <h2>n8n trial allowance</h2>
    <View q={budget}>{(value) => value.configured
      ? <dl>
        <dt>Cloud usage at last reconciliation</dt><dd>{value.confirmed_used} of 1,000</dd>
        <dt>Remaining at last reconciliation</dt><dd>{value.remaining}</dd>
        <dt>Backend reservations since reconciliation</dt><dd>{value.reserved}</dd>
        <dt>Scheduled starts planned</dt><dd>{value.scheduled_remaining}</dd>
        <dt>Days remaining</dt><dd>{value.days_remaining}</dd>
        <dt>Emergency reserve remaining</dt><dd>{value.emergency_remaining}</dd>
      </dl> : <p>Cloud usage and expiry are unverified.{value.guard_enabled && " Backend dispatch is paused until reconciliation."}</p>}
    </View>
  </section>;
}

export default function Workflows() {
  const demo = useContext(CompetitionDemo);
  const [days, setDays] = useState("30");
  const [shipmentStatus, setShipmentStatus] = useState("");
  const [activityStatus, setActivityStatus] = useState("");
  const query = new URLSearchParams({ days });
  if (shipmentStatus) query.set("shipment_status", shipmentStatus);
  const q = useApi<AutomationImpact>(`/v1/automation/impact?${query}`, 30_000);
  const rag = useApi<KnowledgeHealthSummary>("/v1/knowledge/health", 60_000);

  return <>
    <PageHeader eyebrow="Automation" title="Automation impact"
      sub="Follow CSV processing, see which messages were delivered, and inspect recent workflow activity."
      actions={<div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <label className="field">Date range
          <select value={days} onChange={(e) => setDays(e.target.value)}>
            <option value="7">Last 7 days</option><option value="30">Last 30 days</option>
            <option value="90">Last 90 days</option><option value="365">Last 12 months</option>
          </select>
        </label>
        <label className="field">Shipment status
          <select value={shipmentStatus} onChange={(e) => setShipmentStatus(e.target.value)}>
            <option value="">All shipment statuses</option><option value="pending">Pending</option>
            <option value="predicted">Assessed</option><option value="analyzed">Recommendation ready</option>
            <option value="failed">Assessment failed</option><option value="quarantined">Manual review</option>
          </select>
        </label>
      </div>} />
    {demo ? <p>External workflow execution is disabled for the competition demo.</p> : <OrderProcessingCenter />}
    {!demo && <TrialBudgetSummary />}
    <WorkflowInventory />
    <View q={q}>
      {(data) => {
        const telegram = data.notifications.telegram_delivered;
        const telegramBusiness = telegram.historical_replay + telegram.synthetic_test + telegram.operational_shipments;
        const percent = data.automation.success_rate_pct;
        const activity = data.recent_activity.filter((row) => !activityStatus || row.status === activityStatus);
        return <div className="stack">
          <section className="stats" aria-label="Automation and shipment outcomes">
            <div className="stat"><span className="stat-label">Shipments assessed</span><span className="stat-value">{data.shipments.total_processed.toLocaleString()}</span>
              <span className="stat-foot">CSV tests {data.shipments.historical_replay.processed.toLocaleString()} · entered {data.shipments.operational_shipments.processed.toLocaleString()} · synthetic {data.shipments.synthetic_test.processed.toLocaleString()}</span></div>
            <div className="stat"><span className="stat-label">Medium/high risk flags</span><span className="stat-value">{data.shipments.risks_detected.toLocaleString()}</span>
              <span className="stat-foot">Orders flagged for a possible delivery delay</span></div>
            <div className="stat"><span className="stat-label">Telegram alerts delivered</span><span className="stat-value">{telegramBusiness.toLocaleString()}</span>
              <span className="stat-foot">Provider-confirmed · CSV test orders {telegram.historical_replay} · entered {telegram.operational_shipments} · synthetic {telegram.synthetic_test}</span></div>
            <div className="stat"><span className="stat-label">Daily Gmail reports delivered</span><span className="stat-value">{data.notifications.gmail_reports_delivered.toLocaleString()}</span>
              <span className="stat-foot">Successful WF-13 sends in this period</span></div>
          </section>

          <section className="grid-2">
            <div className="card stack">
              <div className="card-head"><h2>Shipment activity by source</h2><span className="card-note">Assessed / received</span></div>
              <SourceBar title="CSV test orders" data={data.shipments.historical_replay} note="Configured test records; not current deliveries." />
              <SourceBar title="User-entered shipments" data={data.shipments.operational_shipments} note="Submitted test inputs; model assessment is not a confirmed delivery outcome." />
              <SourceBar title="Synthetic tests" data={data.shipments.synthetic_test} note="Generated test records, separate from CSV and entered shipments." />
              <p className="muted small" style={{ margin: 0 }}>{data.filter_note}</p>
            </div>

            <div className="card stack">
              <div className="card-head"><h2>Strategy decisions</h2><span className="card-note">Digital Twin only</span></div>
              <div className="stats">
                <div className="stat"><span className="stat-label">Selected for planning</span><span className="stat-value">{data.strategies.selected}</span></div>
                <div className="stat"><span className="stat-label">Approved</span><span className="stat-value">{data.strategies.approved}</span></div>
                <div className="stat"><span className="stat-label">Pending review</span><span className="stat-value">{data.strategies.pending}</span></div>
                <div className="stat"><span className="stat-label">Rejected</span><span className="stat-value">{data.strategies.rejected}</span></div>
              </div>
              <p className="small" style={{ margin: 0 }}>Simulated strategy runs: {data.strategies.simulated_strategy_runs.toLocaleString()}.</p>
              <div className="selection-saved"><b>Applied to real shipments: unavailable</b><span>{data.strategies.applied_unavailable_reason}</span></div>
              <div className="selection-saved"><b>Estimated time saved: unavailable</b><span>{data.automation.time_saved_unavailable_reason}</span></div>
            </div>
          </section>

          <section className="grid-2">
            <div className="card stack">
              <div className="card-head"><h2>Workflow health</h2><span className="card-note">Persisted run outcomes · {data.period_days} days</span></div>
              <div className="stats">
                <div className="stat"><span className="stat-label">Successful runs</span><span className="stat-value">{data.automation.succeeded}</span></div>
                <div className="stat"><span className="stat-label">Failed runs</span><span className="stat-value">{data.automation.failed}</span></div>
                <div className="stat"><span className="stat-label">Success rate</span><span className="stat-value">{percent === null ? "Unavailable" : `${percent.toFixed(1)}%`}</span></div>
                <div className="stat"><span className="stat-label">Runs recorded</span><span className="stat-value">{data.automation.total_recorded}</span></div>
              </div>
              <div className="stack small">{WORKFLOW_CARDS.map(([key, label, description]) => {
                const w = data.workflows[key];
                return <details key={key} className="workflow-detail">
                  <summary>{label} {w.last_status ? <StatusPill status={w.last_status} /> : <span className="muted">No recorded run</span>}</summary>
                  <p className="muted">{description}</p>
                  <p>{w.recorded} recorded · {w.succeeded} completed · {w.failed} failed</p>
                  <p className="muted">Last recorded run: {w.last_run_at ? fmtDate(w.last_run_at) : "None yet"}</p>
                </details>;
              })}</div>
              <p className="muted small" style={{ margin: 0 }}>Success rate = succeeded ÷ (succeeded + failed); running and retrying runs are excluded.</p>
            </div>

            <div className="card stack">
              <div className="card-head"><h2>Confirmed message activity</h2><span className="card-note">Not shipment execution</span></div>
              <p style={{ margin: 0 }}>Telegram messages confirmed: {telegramBusiness.toLocaleString()} shipment alerts.</p>
              <p style={{ margin: 0 }}>Telegram connection tests confirmed: {telegram.test_messages.toLocaleString()}.</p>
              <p style={{ margin: 0 }}>Gmail reports confirmed: {data.notifications.gmail_reports_delivered.toLocaleString()}.</p>
              <div className="selection-saved"><b>Last daily report</b>
                <span>Last delivered: {data.notifications.last_gmail_report.last_delivered_at ? fmtDate(data.notifications.last_gmail_report.last_delivered_at) : "No confirmed delivery in this date range."}</span>
                <span>Most recent attempt: {data.notifications.last_gmail_report.last_attempt_at ? `${fmtDate(data.notifications.last_gmail_report.last_attempt_at)} · ${data.notifications.last_gmail_report.last_attempt_status}` : "No attempt recorded in this date range."}</span>
              </div>
              <p className="muted small" style={{ margin: 0 }}>Only persisted provider-confirmed stages or delivered alert records are counted. An approved strategy is a planning decision, not an applied change.</p>
            </div>
          </section>

          <section className="card stack" aria-label="Knowledge processing status">
            <div className="card-head"><h2>Knowledge processing status</h2><span className="card-note">n8n RAG execution records</span></div>
            {rag.loading && !rag.data ? <p className="muted small">Loading knowledge status…</p> : null}
            {rag.error && !rag.data ? <div className="state error">Knowledge status unavailable: {rag.error.message}</div> : null}
            {rag.data ? <>
              <div className="stats">
                <div className="stat"><span className="stat-label">Tracked documents</span><span className="stat-value">{rag.data.documents.toLocaleString()}</span></div>
                <div className="stat"><span className="stat-label">Active passages</span><span className="stat-value">{rag.data.active_chunks.toLocaleString()}</span></div>
                <div className="stat"><span className="stat-label">Failed documents</span><span className="stat-value">{rag.data.by_status.failed ?? 0}</span></div>
                <div className="stat"><span className="stat-label">Latest RAG run</span><span className="stat-value" style={{ fontSize: 16 }}>
                  {data.workflows.rag_ingestion.last_status ?? "No recorded run"}</span></div>
              </div>
              {rag.data.failed_documents.map((doc) => <p className="small" role="alert" key={doc.doc_id} style={{ color: "var(--bad)", margin: 0 }}>
                {doc.document_name}: {doc.error ?? "processing failed"}</p>)}
              {rag.error ? <p className="muted small" role="status">Could not refresh document status; showing the last saved values.</p> : null}
              <p className="muted small" style={{ margin: 0 }}>Document indexing runs through RAG_autorax. Open the Knowledge assistant to ask about indexed documents.</p>
              <Link to="/knowledge">Open Knowledge assistant →</Link>
            </> : null}
          </section>

          <section className="card">
            <div className="card-head"><h2>Recent automation activity</h2><label className="field">Run status
              <select value={activityStatus} onChange={(event) => setActivityStatus(event.target.value)}>
                <option value="">All runs</option><option value="running">In progress</option>
                <option value="succeeded">Completed</option><option value="failed">Failed</option><option value="retrying">Retrying</option>
              </select>
            </label></div>
            {activity.length ? <div className="table-wrap"><table>
              <thead><tr><th>Workflow</th><th>Activity source</th><th>Stage</th><th>Status</th><th>Recorded</th></tr></thead>
              <tbody>{activity.map((row) => (
                <tr key={row.execution_id}><td>{row.workflow}</td><td>{originLabel(row.data_origin)}</td>
                  <td>{stageLabel(row.stage)}</td><td><StatusPill status={row.status} /></td>
                  <td>{fmtDate(row.started_at)}</td></tr>
              ))}</tbody>
            </table></div> : <div className="state empty"><b>No matching runs</b>Change the filters or wait for n8n to record a run.</div>}
          </section>
        </div>;
      }}
    </View>
  </>;
}
