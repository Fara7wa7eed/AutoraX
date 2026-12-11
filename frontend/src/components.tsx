import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { Loadable } from "./hooks";
import { useTick } from "./hooks";

const STALE_MS = 60_000;

/* ---------- icons (inline, stroke = currentColor) ---------- */
const P = { fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
export const Icon = {
  overview: <svg viewBox="0 0 24 24" {...P}><rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" /><rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" /></svg>,
  queue: <svg viewBox="0 0 24 24" {...P}><path d="M4 6h16M4 12h10M4 18h6" /><circle cx="19" cy="16" r="3" /></svg>,
  actions: <svg viewBox="0 0 24 24" {...P}><path d="M9 11l3 3 8-8" /><path d="M20 12v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9" /></svg>,
  knowledge: <svg viewBox="0 0 24 24" {...P}><path d="M4 5a2 2 0 0 1 2-2h12v16H6a2 2 0 0 0-2 2z" /><path d="M8 7h6M8 11h6" /></svg>,
  scenarios: <svg viewBox="0 0 24 24" {...P}><circle cx="5" cy="6" r="2" /><circle cx="19" cy="6" r="2" /><circle cx="12" cy="18" r="2" /><path d="M7 6h10M6 8l5 8M18 8l-5 8" /></svg>,
  workflows: <svg viewBox="0 0 24 24" {...P}><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg>,
  health: <svg viewBox="0 0 24 24" {...P}><path d="M3 12h4l3-7 4 14 3-7h4" /></svg>,
  info: <svg viewBox="0 0 24 24" {...P}><circle cx="12" cy="12" r="9" /><path d="M12 8h.01M11 12h1v4h1" /></svg>,
  play: <svg viewBox="0 0 24 24" {...P}><path d="M7 5l11 7-11 7z" /></svg>,
  check: <svg viewBox="0 0 24 24" {...P}><path d="M5 12l5 5L19 7" /></svg>,
  x: <svg viewBox="0 0 24 24" {...P}><path d="M6 6l12 12M18 6L6 18" /></svg>,
  alert: <svg viewBox="0 0 24 24" {...P}><path d="M12 3l9 16H3z" /><path d="M12 10v4M12 17h.01" /></svg>,
  arrow: <svg viewBox="0 0 24 24" {...P}><path d="M5 12h14M13 6l6 6-6 6" /></svg>,
  back: <svg viewBox="0 0 24 24" {...P}><path d="M19 12H5M11 6l-6 6 6 6" /></svg>,
  send: <svg viewBox="0 0 24 24" {...P}><path d="M4 12l16-8-6 16-2-7z" /></svg>,
  refresh: <svg viewBox="0 0 24 24" {...P}><path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7" /></svg>,
};

export function BrandMark() {
  return (
    <svg className="brand-mark" viewBox="0 0 32 32" aria-hidden="true">
      <defs><linearGradient id="bm" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#6fd3ff" /><stop offset="0.55" stopColor="#4d8dff" /><stop offset="1" stopColor="#7b6cff" /></linearGradient></defs>
      <rect x="1" y="1" width="30" height="30" rx="8" fill="url(#bm)" />
      <path d="M8 22l8-13 8 13" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M11.5 17h9" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" />
      <circle cx="16" cy="9" r="2.4" fill="#ffd2bf" />
    </svg>
  );
}

/* ---------- state encodings ---------- */
const TIER_LEVEL: Record<string, number> = { LOW: 1, MEDIUM: 2, HIGH: 3 };

/** Tier = ordinal risk: signal-strength bars (shape) + one-hue ramp (color) + the word. */
export function TierBadge({ tier }: { tier: string }) {
  const n = TIER_LEVEL[tier] ?? 0;
  return (
    <span className={`tier tier-${tier}`} title={`Delivery risk: ${tier.toLowerCase()} priority`}>
      <svg viewBox="0 0 14 14" aria-hidden="true">
        {[0, 1, 2].map((i) => (
          <rect key={i} x={1 + i * 4.5} y={9 - i * 3.5} width="3.2" height={4 + i * 3.5} rx="0.8" className={i < n ? "on" : "b"} />
        ))}
      </svg>
      {tier}
    </span>
  );
}

const MODE_DAYS: Record<string, string> = { "Same Day": "0d", "First Class": "1d", "Second Class": "2d", "Standard Class": "4d" };
/** Shipping mode with its scheduled window (a dataset unit: scheduled shipping days). */
export const ModeLabel = ({ mode }: { mode: string }) => (
  <span className="mode" title={`${mode}: scheduled ${MODE_DAYS[mode] ?? "?"}`}>{mode}<i>{MODE_DAYS[mode] ?? "–"}</i></span>
);

export function DataMode({ mode }: { mode: "historical_replay" | "simulation" | "operational_input" | "synthetic_test" }) {
  const simulation = mode === "simulation";
  const operational = mode === "operational_input";
  return (
    <span className={`pill ${simulation ? "sim" : operational ? "good" : "replay"}`} title="record source">
      <svg viewBox="0 0 12 12" aria-hidden="true">
        {simulation
          ? <path d="M2 10l3-4 2 2 3-5" fill="none" stroke="currentColor" strokeWidth="1.6" />
          : <circle cx="6" cy="6" r="3.2" fill="currentColor" />}
      </svg>
      {simulation ? "Digital Twin simulation" : operational ? "User-entered order" : mode === "synthetic_test" ? "Synthetic test order" : "Incoming CSV test order"}
    </span>
  );
}

export function Evidence({ status }: { status: string }) {
  const kind = status === "sufficient" ? "good" : status === "partial" ? "warn" : "bad";
  return <span className={`pill ${kind}`} title="evidence status">evidence: {status}</span>;
}

export function StatusPill({ status }: { status: string }) {
  const kind = ["approved", "succeeded", "delivered"].includes(status) ? "good"
    : ["rejected", "failed"].includes(status) ? "bad" : ["pending_review", "running", "retrying"].includes(status) ? "warn" : "";
  const icon = kind === "good" ? Icon.check : kind === "bad" ? Icon.x : kind === "warn" ? Icon.alert : null;
  return <span className={`pill ${kind}`}>{icon}{status.replace(/_/g, " ")}</span>;
}

/** A model delivery-risk score, shown as a decimal; never as a percentage chance. */
export const Score = ({ value }: { value: number }) => (
  <span className="score" title="delivery-risk model score; not a probability">{value.toFixed(3)}</span>
);

export function ScoreBar({ value, tier }: { value: number; tier: string }) {
  return (
    <span className={`scorebar tier-${tier}`}>
      <span className="track"><span className="fill" style={{ width: `${value * 100}%` }} /></span>
      <Score value={value} />
    </span>
  );
}

export function Meter({ value, max, tone = "", rail = false, label }: { value: number; max: number; tone?: "" | "warn" | "bad";
  rail?: boolean; label: string }) {
  const pct = max > 0 ? Math.min(100, (value / max) * 100) : 0;
  return (
    <div className={`meter ${tone} ${rail ? "on-rail" : ""}`} role="meter" aria-valuenow={value} aria-valuemin={0}
         aria-valuemax={max} aria-label={label}>
      <span style={{ width: `${pct}%` }} />
    </div>
  );
}

/* ---------- page scaffolding ---------- */
export function PageHeader({ eyebrow, title, sub, badge, actions }: { eyebrow: string; title: ReactNode; sub?: ReactNode;
  badge?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="ph">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h1>{title} {badge}</h1>
        {sub && <p className="ph-sub">{sub}</p>}
      </div>
      {actions && <div className="ph-actions">{actions}</div>}
    </header>
  );
}

export function Stat({ label, value, foot, children }: { label: string; value: ReactNode; foot?: ReactNode; children?: ReactNode }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
      {children}
      {foot && <span className="stat-foot">{foot}</span>}
    </div>
  );
}

/** Loading / error / empty / stale around a Loadable. A refetch keeps the previous frame at reduced opacity. */
export function View<T>({ q, empty, emptyText, children }: { q: Loadable<T>; empty?: (d: T) => boolean;
  emptyText?: ReactNode; children: (d: T) => ReactNode }) {
  useTick();
  if (q.error && !q.data)
    return (
      <div className="state error" role="alert">
        <span><b>Could not load this view.</b> {q.error.message}</span>
        <button className="btn ghost sm" onClick={q.reload}>Try again</button>
      </div>
    );
  if (!q.data) return <div className="state" aria-busy="true">Loading…</div>;
  const age = q.updatedAt ? Math.round((Date.now() - q.updatedAt) / 1000) : null;
  const stale = age !== null && age * 1000 > STALE_MS;
  return (
    <>
      {empty && empty(q.data)
        ? <div className="state empty">{emptyText ?? <><b>Nothing here yet</b>Process incoming test orders from Order Processing Center to fill this view.</>}</div>
        : <div className={q.loading ? "refetching" : ""}>{children(q.data)}</div>}
      <div className="fresh">
        <span>{q.loading ? "Refreshing…" : age !== null ? `Updated ${age < 5 ? "just now" : `${age} s ago`}` : ""}</span>
        {stale && <span className="pill warn">stale</span>}
        {q.error && <span className="pill bad" title={q.error.message}>last refresh failed</span>}
        <button className="link" onClick={q.reload}>Refresh</button>
      </div>
    </>
  );
}

export const fmtDate = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—";
export const pct = (v: number | null | undefined, d = 1) => (v === null || v === undefined ? "—" : `${(v * 100).toFixed(d)}%`);
export const compact = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e4 ? `${(n / 1e3).toFixed(1)}K` : n.toLocaleString());

/* ---------- charts ---------- */
function useWidth<T extends HTMLElement>(fallback = 560) {
  const ref = useRef<T>(null);
  const [w, setW] = useState(fallback);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(260, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

interface TipState { x: number; y: number; body: ReactNode }
function useTip() {
  const [tip, setTip] = useState<TipState | null>(null);
  useEffect(() => {
    const hide = () => setTip(null);
    window.addEventListener("scroll", hide, true);
    return () => window.removeEventListener("scroll", hide, true);
  }, []);
  const show = (e: { clientX: number; clientY: number }, body: ReactNode) => setTip({ x: e.clientX, y: e.clientY, body });
  const showAt = (el: Element, body: ReactNode) => {
    const r = el.getBoundingClientRect();
    setTip({ x: r.right, y: r.top + r.height / 2, body });
  };
  const node = tip && (
    <div className="tip" role="tooltip" style={{ left: Math.min(tip.x + 14, window.innerWidth - 200), top: tip.y + 12 }}>{tip.body}</div>
  );
  return { show, showAt, hide: () => setTip(null), node };
}

function niceTicks(max: number, count = 4) {
  const raw = max / count;
  const mag = 10 ** Math.floor(Math.log10(raw || 1));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const top = Math.ceil(max / step) * step;
  return { top, ticks: Array.from({ length: Math.round(top / step) + 1 }, (_, i) => +(i * step).toFixed(6)) };
}

export interface BarRow { label: string; value: number; color?: string; detail?: ReactNode; emphasis?: boolean }

/** Horizontal bars from one baseline: <=22px thick, 4px rounded data-end, value at the tip, hover tooltip per bar. */
export function HBars({ rows, max, format, tickFormat, reference, unit, labelWidth = 128 }: { rows: BarRow[]; max?: number;
  format: (v: number) => string; tickFormat?: (v: number) => string; reference?: { value: number; label: string }; unit: string;
  labelWidth?: number }) {
  const [ref, w] = useWidth<HTMLDivElement>();
  const tip = useTip();
  const band = 34, bar = 18, top = reference ? 22 : 6, axisH = 22;
  const valueRoom = 64;
  const { top: domain, ticks } = niceTicks(max ?? Math.max(...rows.map((r) => r.value), reference?.value ?? 0, 1e-9));
  const x0 = labelWidth, x1 = w - valueRoom;
  const sx = (v: number) => x0 + (v / domain) * (x1 - x0);
  const h = top + rows.length * band + axisH;
  return (
    <div className="chart" ref={ref}>
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`${unit} by category`}>
        {ticks.map((t) => (
          <g key={t}>
            <line className="gridline" x1={sx(t)} x2={sx(t)} y1={top - 4} y2={h - axisH} />
            <text className="tick" x={sx(t)} y={h - 6} textAnchor="middle">{(tickFormat ?? format)(t)}</text>
          </g>
        ))}
        <line className="axis" x1={x0} x2={x0} y1={top - 4} y2={h - axisH} />
        {rows.map((r, i) => {
          const y = top + i * band + (band - bar) / 2;
          const wBar = Math.max(0, sx(r.value) - x0);
          const rr = Math.min(4, wBar / 2);
          const d = wBar <= 0 ? "" : `M${x0},${y} h${wBar - rr} a${rr},${rr} 0 0 1 ${rr},${rr} v${bar - 2 * rr} a${rr},${rr} 0 0 1 -${rr},${rr} h-${wBar - rr} z`;
          const body = <><strong>{format(r.value)}</strong><span className="k">{r.label} · {unit}</span>{r.detail && <div className="k">{r.detail}</div>}</>;
          return (
            <g key={r.label}>
              <text className="cat" x={x0 - 10} y={y + bar / 2 + 4} textAnchor="end">{r.label}</text>
              <path className="bar" d={d} style={{ fill: r.color ?? "var(--accent)", opacity: r.emphasis === false ? 0.38 : 1, animationDelay: `${i * 50}ms` }} />
              <rect className="mark" x={x0} y={top + i * band} width={x1 - x0 + valueRoom} height={band} fill="transparent" tabIndex={0}
                    onPointerMove={(e) => tip.show(e, body)} onPointerLeave={tip.hide}
                    onFocus={(e) => tip.showAt(e.currentTarget, body)} onBlur={tip.hide}>
                <title>{`${r.label}: ${format(r.value)}`}</title>
              </rect>
              <text className="val" x={sx(r.value) + 7} y={y + bar / 2 + 4}>{format(r.value)}</text>
            </g>
          );
        })}
        {reference && (
          <g>
            <line className="ref" x1={sx(reference.value)} x2={sx(reference.value)} y1={top - 6} y2={h - axisH} strokeDasharray="0" />
            <text className="reflabel" x={sx(reference.value)} y={top - 10} textAnchor="end">{reference.label}</text>
          </g>
        )}
      </svg>
      {tip.node}
    </div>
  );
}

export interface StackRow { label: string; parts: { key: string; value: number }[] }

/** 100% stacked bars with a 2px surface gap between segments; legend always present; tooltip lists every part. */
export function StackedBars({ rows, keys, colors, legendIcon }: { rows: StackRow[]; keys: string[]; colors: Record<string, string>;
  legendIcon?: (k: string) => ReactNode }) {
  const [ref, w] = useWidth<HTMLDivElement>();
  const tip = useTip();
  const band = 34, bar = 18, x0 = 128, x1 = w - 8, gap = 2;
  const h = rows.length * band + 22;
  return (
    <div className="chart" ref={ref}>
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label="tier mix by shipping mode">
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line className="gridline" x1={x0 + t * (x1 - x0)} x2={x0 + t * (x1 - x0)} y1={0} y2={h - 22} />
            <text className="tick" x={x0 + t * (x1 - x0)} y={h - 6} textAnchor="middle">{t * 100}%</text>
          </g>
        ))}
        {rows.map((r, i) => {
          const total = r.parts.reduce((a, p) => a + p.value, 0) || 1;
          const y = i * band + (band - bar) / 2;
          let cx = x0;
          const body = (
            <><span className="k">{r.label} · {total.toLocaleString()} orders</span>
              {keys.map((k) => {
                const v = r.parts.find((p) => p.key === k)?.value ?? 0;
                return <div className="row" key={k}><i style={{ background: colors[k] }} /><b>{pct(v / total)}</b><span className="k">{k} ({v})</span></div>;
              })}</>
          );
          return (
            <g key={r.label}>
              <text className="cat" x={x0 - 10} y={y + bar / 2 + 4} textAnchor="end">{r.label}</text>
              {keys.map((k, j) => {
                const v = r.parts.find((p) => p.key === k)?.value ?? 0;
                const wSeg = (v / total) * (x1 - x0);
                const x = cx;
                cx += wSeg;
                if (wSeg <= 0) return null;
                const last = keys.slice(j + 1).every((kk) => !(r.parts.find((p) => p.key === kk)?.value));
                const segW = Math.max(0, wSeg - (last ? 0 : gap));
                const rr = last ? Math.min(4, segW / 2) : 0;
                const d = `M${x},${y} h${segW - rr} a${rr},${rr} 0 0 1 ${rr},${rr} v${bar - 2 * rr} a${rr},${rr} 0 0 1 -${rr},${rr} h-${segW - rr} z`;
                return <path className="bar" key={k} d={d} style={{ fill: colors[k], animationDelay: `${i * 60}ms` }} />;
              })}
              <rect className="mark" x={x0} y={i * band} width={x1 - x0} height={band} fill="transparent" tabIndex={0}
                    onPointerMove={(e) => tip.show(e, body)} onPointerLeave={tip.hide}
                    onFocus={(e) => tip.showAt(e.currentTarget, body)} onBlur={tip.hide} />
            </g>
          );
        })}
      </svg>
      <div className="legend">
        {keys.map((k) => <span key={k}>{legendIcon ? legendIcon(k) : <><i style={{ background: colors[k] }} />{k}</>}</span>)}
      </div>
      {tip.node}
    </div>
  );
}

/** Reliability curve: mean score (x) vs observed late rate (y); diagonal = perfect calibration. Dots sized by count. */
export function Reliability({ rows }: { rows: { bin: string; n: number; mean_score: number; late_rate: number }[] }) {
  const [ref, w0] = useWidth<HTMLDivElement>(320);
  const tip = useTip();
  const w = Math.min(w0, 420), h = Math.round(w * 0.8), l = 40, r = 12, t = 24, b = 30;
  const sx = (v: number) => l + v * (w - l - r), sy = (v: number) => h - b - v * (h - t - b);
  const maxN = Math.max(...rows.map((x) => x.n), 1);
  return (
    <div className="chart" ref={ref}>
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label="reliability curve">
        {[0, 0.25, 0.5, 0.75, 1].map((v) => (
          <g key={v}>
            <line className="gridline" x1={l} x2={w - r} y1={sy(v)} y2={sy(v)} />
            <text className="tick" x={l - 6} y={sy(v) + 3} textAnchor="end">{v}</text>
            <text className="tick" x={sx(v)} y={h - b + 16} textAnchor="middle">{v}</text>
          </g>
        ))}
        <line x1={sx(0)} y1={sy(0)} x2={sx(1)} y2={sy(1)} style={{ stroke: "var(--muted)" }} strokeWidth="1" opacity="0.6" />
        
        <polyline fill="none" style={{ stroke: "var(--accent)" }} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"
                  points={rows.map((x) => `${sx(x.mean_score)},${sy(x.late_rate)}`).join(" ")} />
        {rows.map((x) => {
          const rad = 4 + Math.sqrt(x.n / maxN) * 7;
          const body = <><strong>{pct(x.late_rate)} late</strong><span className="k">score {x.mean_score.toFixed(3)} · bin {x.bin}</span><div className="k">{x.n.toLocaleString()} orders</div></>;
          return (
            <g key={x.bin}>
              <circle cx={sx(x.mean_score)} cy={sy(x.late_rate)} r={rad} style={{ fill: "var(--accent)", stroke: "var(--surface)" }} strokeWidth="2" />
              <circle className="mark" cx={sx(x.mean_score)} cy={sy(x.late_rate)} r={Math.max(rad, 12)} fill="transparent" tabIndex={0}
                      onPointerMove={(e) => tip.show(e, body)} onPointerLeave={tip.hide}
                      onFocus={(e) => tip.showAt(e.currentTarget, body)} onBlur={tip.hide} />
            </g>
          );
        })}
        <text className="tick" x={w - r} y={h - 2} textAnchor="end">mean score →</text>
        <text className="tick" x={l - 34} y={10} textAnchor="start">↑ observed late rate</text>
      </svg>
      <div className="legend"><span><i style={{ height: 2, background: "var(--muted)" }} />diagonal = perfect calibration</span>
        <span><i style={{ borderRadius: "50%", background: "var(--accent)" }} />score bin (size = orders)</span></div>
      {tip.node}
    </div>
  );
}

export function orderName(name?: string | null, category?: string | null, destination?: string | null) {
  return name?.trim() || [category, destination].filter(Boolean).join(" · ") || "Shipment details";
}
