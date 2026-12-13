// Thin fetch client. Types for typed endpoints come from the OpenAPI contract (npm run gen:api);
// dict-returning endpoints are typed by hand below.
import type { components } from "./schema";

export type Schemas = components["schemas"];
export type EventDetail = Schemas["EventDetail"];
export type RecommendationRow = Schemas["RecommendationOut"] & { order_context?: {
  data_class: string; category: string | null; order_name?: string | null; customer_group: string | null; shipping_method: string | null;
  destination: string | null; received_at: string;
} | null };
export type Review = Schemas["ReviewOut"];
export type Workflow = Schemas["WorkflowExecutionOut"];
export type ModelInfo = Schemas["ModelInfo"];
export type Tier = "HIGH" | "MEDIUM" | "LOW";

export interface ImpactBucket { records: number; processed: number; risks_detected: number }
export interface AutomationImpact {
  period_days: number;
  model_version: string;
  shipment_status_filter: string | null;
  shipments: { total_processed: number; risks_detected: number; historical_replay: ImpactBucket;
    synthetic_test: ImpactBucket; operational_shipments: ImpactBucket };
  notifications: { telegram_delivered: { historical_replay: number; synthetic_test: number;
    operational_shipments: number; test_messages: number }; gmail_reports_delivered: number;
    last_gmail_report: { last_attempt_status: string | null; last_attempt_at: string | null;
      last_delivered_at: string | null } };
  strategies: { selected: number; approved: number; pending: number; rejected: number;
    simulated_strategy_runs: number; applied: null; applied_unavailable_reason: string };
  automation: { total_recorded: number; succeeded: number; failed: number; success_rate_pct: number | null;
    time_saved_minutes: null; time_saved_unavailable_reason: string };
  workflows: Record<string, { recorded: number; succeeded: number; failed: number; running: number; retrying: number;
    last_status: string | null; last_run_at: string | null; last_success_at: string | null }>;
  recent_activity: { execution_id: string; workflow: string; status: string; stage: string | null;
    started_at: string; finished_at: string | null; event_id: string | null; data_origin: string }[];
  filter_note: string;
}

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) {
    super(message);
  }
}

export const API_BASE = ((import.meta.env.VITE_API_BASE as string | undefined) ?? "").replace(/\/$/, "");

export function apiUrl(path: string): string {
  return path.startsWith("http") ? path : `${API_BASE}${path}`;
}

let demoOperatorSession = "";
let operatorAuthorization = "";

export function setOperatorAuthorization(value: string) {
  operatorAuthorization = value;
}

export function setDemoOperatorSession(session: string) {
  demoOperatorSession = session;
}

export function apiFetch(path: string, init?: RequestInit) {
  const headers = new Headers(init?.headers);
  if (demoOperatorSession && path.startsWith("/v1/")) headers.set("X-Demo-Operator-Session", demoOperatorSession);
  if (operatorAuthorization && path.startsWith("/v1/")) headers.set("Authorization", operatorAuthorization);
  return fetch(apiUrl(path), { ...init, headers });
}

export async function api<T>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  let body = init?.body;
  if (init?.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(init.json);
  }
  let res: Response;
  try {
    res = await apiFetch(path, { ...init, headers: { ...headers, ...(init?.headers as object) }, body });
  } catch {
    throw new ApiError(0, "network_error", "Backend unreachable. Check the API connection or server status.");
  }
  const text = await res.text();
  let data: Record<string, any> | null = null;
  if (text) {
    try { data = JSON.parse(text); } catch { data = null; }
  }
  if (!res.ok) {
    const e = data?.error ?? {};
    throw new ApiError(res.status, e.code ?? "http_" + res.status, e.message ?? (text.slice(0, 200) || res.statusText), e.details);
  }
  return data as T;
}

export interface QueueItem {
  recovery?: { reviewer_id: string | null; state: string; deadline: string; intervention: string | null } | null;
  event_id: string;
  source_record_id: string;
  order_name: string | null;
  status: string;
  status_reason: string | null;
  data_class: string;
  shipping_mode: string;
  market: string;
  order_region: string;
  category_name: string;
  risk_score: number;
  tier: Tier;
  scored_at: string;
  recommendation_status: string | null;
  alerted: boolean;
  alert_status?: "pending" | "sending" | "delivered" | "cancelled" | "sent" | null;
  outcome: string | null;
}
export interface ShipmentAnalyzeResult {
  event_id: string; created: boolean; data_class: "operational_input"; tier: Tier; risk_score: number;
  warnings: string[]; review_state: string; manual_review_reasons: string[];
  required_response?: string | null; recommendation_id: string | null; recommendation: Recommendation | null; execution_performed: false;
  workflow_trigger_status?: "accepted" | "unavailable" | "not_configured" | "already_recorded";
}
export interface Page<T> { items: T[]; total: number; limit: number; offset: number }

export interface Monitoring {
  data_mode: "historical_replay" | "synthetic_test";
  model_version: string;
  events_by_status: Record<string, number>;
  late_rate_by_tier: Record<string, { predicted: number; labelled: number; late_rate: number | null }>;
  late_rate_by_mode: Record<string, { predicted: number; labelled: number; late_rate: number | null }>;
  recommendations_by_status: Record<string, number>;
  alerts_per_day: Record<string, number>;
  outcomes: Record<string, number>;
  tier_by_mode: Record<string, Record<Tier, number>>;
  note: string;
}

export interface Action {
  action: string;
  rationale: string;
  rule_ids: string[];
  approver_role: string;
  requires_human_approval: boolean;
  target_mode?: string | null;
  notice_text?: string | null;
}
export interface Recommendation {
  risk_summary: string;
  likely_contributing_factors: { factor: string; value: string; status: string; note: string }[];
  recommended_actions: Action[];
  required_follow_up: string[];
  evidence_used: string[];
  missing_information: string[];
  evidence_status: string;
  disclosure: string;
  generated_by: string;
  model_version: string;
  policy_version: string;
  demo_parameters: boolean;
}

export interface ChatAnswer {
  answer: string;
  citations: string[];
  evidence_status: string;
  generated_by: string;
  guard_flags?: string[];
}

export interface Scenario { scenario_id: string; scenario_family: string; severity_1_to_5: string;
  disrupted_supplier_id: string; disrupted_warehouse_node_id: string; event_start_day: string;
  event_end_day: string; horizon_days: string; n_replications: string }
export interface StrategyMeta { strategy_id: string; strategy_name: string; strategy_type: string }
export interface RankRow { strategy_id: string; service_level_pct_mean: number; total_cost_usd_mean: number;
  unmet_units_mean: number; service_gap_vs_ref: number }
export interface RunResult {
  scenario_id: string; seed: number; n_replications: number; best_strategy: string; ranking: RankRow[]; run_ids: Record<string, string>;
  metrics: Record<string, Record<string, number | number[]>>;
  params: { affected_products: string[]; pack_affected_products_count: number; engine_version: string };
  disclosure: string; note: string;
}
export interface StrategySelection { selection_id: string; scenario_id: string; strategy_id: string;
  scenario_run_ids: Record<string, string>; status: "selected"; created_at: string; updated_at: string;
  execution_performed?: false }

export interface Cursor { name: string; position: number; total_rows: number; pending_batch_token: string | null }
export interface OrderProcessingStatus {
  total_available: number; processed: number; remaining: number; failed: number;
  current_execution: { status: "running" | "succeeded" | "failed" | "retrying"; stage: string | null;
    error_code: string | null; started_at: string; finished_at: string | null } | null;
  last_processing_at: string | null;
  last_batch: { processed: number; tiers: Record<Tier, number>; event_ids: string[] };
  execution_disclosure: string;
}
