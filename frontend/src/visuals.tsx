/* Signature visuals: pipeline flow, ring meter, count-up, risk arc gauge, supply-network map. */
import { useEffect, useLayoutEffect, useRef, useState } from "react";

function useWidth<T extends HTMLElement>(fallback = 760) {
  const ref = useRef<T>(null);
  const [w, setW] = useState(fallback);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(280, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

const reducedMotion = () => typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** Counts up to `value` (reduced motion: shows it at once). */
export function CountUp({ value, ms = 900 }: { value: number; ms?: number }) {
  const [v, setV] = useState(reducedMotion() ? value : 0);
  const from = useRef(0);
  useEffect(() => {
    if (reducedMotion()) { setV(value); return; }
    const start = performance.now(), a = from.current;
    let raf = 0;
    const step = (t: number) => {
      const k = Math.min(1, (t - start) / ms), e = 1 - (1 - k) ** 3;
      setV(Math.round(a + (value - a) * e));
      if (k < 1) raf = requestAnimationFrame(step); else from.current = value;
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [value, ms]);
  return <>{v.toLocaleString()}</>;
}

export interface FlowStage { label: string; short: string; value: number; sub?: string; tone?: "accent" | "risk" | "good" }

/** Pipeline flow: one glowing column per stage (height ~ sqrt(count)), ribbons between, particles travelling along. */
export function PipelineFlow({ stages }: { stages: FlowStage[] }) {
  const [ref, w] = useWidth<HTMLDivElement>();
  const h = 236, top = 34, bandH = 136, colW = 12;
  const max = Math.max(...stages.map((s) => s.value), 1);
  const gap = (w - colW) / Math.max(1, stages.length - 1);
  const hOf = (v: number) => (v <= 0 ? 4 : Math.max(10, Math.sqrt(v / max) * bandH));
  const color = (t?: string) => (t === "risk" ? "var(--tier-high)" : t === "good" ? "var(--good)" : "var(--accent)");
  const cols = stages.map((s, i) => { const hh = hOf(s.value); return { ...s, x: i * gap, y: top + (bandH - hh) / 2, hh }; });
  const anchor = (i: number) => (i === cols.length - 1 ? "end" : i === 0 ? "start" : "middle");
  const ax = (c: { x: number }, i: number) => (i === cols.length - 1 ? c.x + colW : i === 0 ? c.x : c.x + colW / 2);
  const motion = !reducedMotion();
  const compact = w < 620;
  return (
    <div className={`flow ${compact ? "compact" : ""}`} ref={ref}>
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label="order pipeline from assessment to follow-up">
        <defs>
          {cols.slice(1).map((c, i) => (
            <linearGradient key={i} id={`rib${i}`} x1="0" x2="1">
              <stop offset="0" style={{ stopColor: color(cols[i].tone) }} /><stop offset="1" style={{ stopColor: color(c.tone) }} />
            </linearGradient>
          ))}
        </defs>
        {cols.slice(1).map((c, i) => {
          const a = cols[i], x0 = a.x + colW, x1 = c.x, mx = (x0 + x1) / 2;
          const d = `M${x0},${a.y} C${mx},${a.y} ${mx},${c.y} ${x1},${c.y} L${x1},${c.y + c.hh} C${mx},${c.y + c.hh} ${mx},${a.y + a.hh} ${x0},${a.y + a.hh} Z`;
          const mid = `M${x0},${a.y + a.hh / 2} C${mx},${a.y + a.hh / 2} ${mx},${c.y + c.hh / 2} ${x1},${c.y + c.hh / 2}`;
          const n = c.value > 0 ? Math.min(5, 1 + Math.round(Math.log10(c.value + 1) * 2)) : 0;
          return (
            <g key={i}>
              <path d={d} fill={`url(#rib${i})`} opacity={c.value > 0 ? 0.26 : 0.07} />
              {motion && Array.from({ length: n }, (_, k) => (
                <circle key={k} r="2.6" style={{ fill: color(c.tone) }}>
                  <animateMotion dur={`${2.1 + (k % 3) * 0.45}s`} begin={`${k * 0.42}s`} repeatCount="indefinite" path={mid} />
                </circle>
              ))}
            </g>
          );
        })}
        {cols.map((c, i) => (
          <g key={c.label}>
            <rect x={c.x} y={c.y} width={colW} height={c.hh} rx="4" style={{ fill: color(c.tone), filter: `drop-shadow(0 0 9px ${color(c.tone)})` }} />
            <text className="stage-label" x={ax(c, i)} y={14} textAnchor={anchor(i)}>{(compact ? c.short : c.label).toUpperCase()}</text>
            <text className="stage-num" x={ax(c, i)} y={top + bandH + 38} textAnchor={anchor(i)}>{c.value.toLocaleString()}</text>
            {c.sub && !compact && <text className="stage-sub" x={ax(c, i)} y={top + bandH + 56} textAnchor={anchor(i)}>{c.sub}</text>}
          </g>
        ))}
      </svg>
    </div>
  );
}

/** 240-degree arc gauge for one risk score, ramp-coloured, with the mode thresholds marked. */
export function ArcGauge({ value, medium, high, tier }: { value: number; medium?: number; high?: number; tier: string | null }) {
  const cx = 150, cy = 138, r = 108, a0 = 150, sweep = 240;
  const pt = (v: number, rr = r): [number, number] => {
    const a = ((a0 + sweep * v) * Math.PI) / 180;
    return [cx + rr * Math.cos(a), cy + rr * Math.sin(a)];
  };
  const arc = (v0: number, v1: number) => {
    const [x0, y0] = pt(v0), [x1, y1] = pt(v1);
    return `M${x0},${y0} A${r},${r} 0 ${sweep * (v1 - v0) > 180 ? 1 : 0} 1 ${x1},${y1}`;
  };
  const tc = tier === "HIGH" ? "var(--tier-high)" : tier === "MEDIUM" ? "var(--tier-med)" : "var(--tier-low)";
  const [nx, ny] = pt(value);
  return (
    <svg className="arc-gauge" viewBox="0 0 300 236" role="img" aria-label={`benchmark-model risk score ${value.toFixed(3)}`}>
      <defs>
        <linearGradient id="gaugeg" x1="0" x2="1">
          <stop offset="0" style={{ stopColor: "var(--tier-low)" }} /><stop offset="0.55" style={{ stopColor: "var(--tier-med)" }} />
          <stop offset="1" style={{ stopColor: "var(--tier-high)" }} />
        </linearGradient>
      </defs>
      <path className="g-track" d={arc(0, 1)} fill="none" strokeWidth="14" strokeLinecap="round" />
      <path d={arc(0, Math.max(0.002, value))} fill="none" stroke="url(#gaugeg)" strokeWidth="14" strokeLinecap="round"
            style={{ filter: `drop-shadow(0 0 10px ${tc})` }} />
      {[medium, high].filter((t): t is number => t !== undefined).map((t, i) => {
        const [x0, y0] = pt(t, r - 14), [x1, y1] = pt(t, r + 14);
        return <line key={i} className="g-thr" x1={x0} y1={y0} x2={x1} y2={y1}><title>{i === 0 ? "MEDIUM threshold" : "HIGH threshold"}</title></line>;
      })}
      <circle cx={nx} cy={ny} r="9" style={{ fill: "var(--surface)", stroke: tc }} strokeWidth="4" />
      <text className="g-val" x={cx} y={cy + 6} textAnchor="middle">{value.toFixed(3)}</text>
      <text className="g-cap" x={cx} y={cy + 28} textAnchor="middle">BENCHMARK-MODEL RISK SCORE</text>
      <text className="g-tick" x={pt(0)[0]} y={pt(0)[1] + 24} textAnchor="middle">0</text>
      <text className="g-tick" x={pt(1)[0]} y={pt(1)[1] + 24} textAnchor="middle">1</text>
    </svg>
  );
}

export interface NetNode { id: string; type: string; name: string }
export interface NetLink { source: string; target: string; type: string; product: string | null; primary: boolean }

/** Supply network: suppliers, factories, warehouses, markets. Disrupted nodes pulse; recovery routes animate. */
export function NetworkMap({ nodes, links, down = [], affected = [] }: { nodes: NetNode[]; links: NetLink[]; down?: string[]; affected?: string[] }) {
  const [ref, w] = useWidth<HTMLDivElement>();
  const h = 380, top = 30, bottom = 16;
  const byType = (t: string) => nodes.filter((n) => n.type === t).sort((a, b) => a.id.localeCompare(b.id));
  const primSup = new Set(links.filter((l) => l.type === "supplier_to_factory" && l.primary).map((l) => l.source));
  const sups = [...byType("supplier").filter((n) => primSup.has(n.id)), ...byType("supplier").filter((n) => !primSup.has(n.id))];
  const hubs: NetNode[][] = [byType("factory"), byType("warehouse"), byType("market")];
  const supCols = 5, supW = Math.min(160, w * 0.24);
  const xs = [0, supW + (w - supW) * 0.3, supW + (w - supW) * 0.63, w - 30];
  const pos = new Map<string, [number, number]>();
  const rows = Math.ceil(sups.length / supCols);
  sups.forEach((n, i) => pos.set(n.id, [8 + (i % supCols) * ((supW - 16) / (supCols - 1)),
    top + 8 + Math.floor(i / supCols) * ((h - top - bottom - 16) / Math.max(1, rows - 1))]));
  hubs.forEach((list, ci) => list.forEach((n, i) => pos.set(n.id, [xs[ci + 1], top + ((i + 0.5) * (h - top - bottom)) / list.length])));
  const downSet = new Set(down), aff = new Set(affected), focus = downSet.size > 0;
  const kind = (l: NetLink) => {
    if (!focus) return "edge";
    if (downSet.has(l.source) || downSet.has(l.target)) return "edge hit";
    if (l.product && aff.has(l.product) && !l.primary && l.type === "supplier_to_factory") return "edge alt";
    return "edge";
  };
  const recovering = new Set(links.filter((l) => kind(l) === "edge alt").map((l) => l.source));
  const path = (l: NetLink) => {
    const a = pos.get(l.source), b = pos.get(l.target);
    if (!a || !b) return "";
    const mx = (a[0] + b[0]) / 2;
    return `M${a[0]},${a[1]} C${mx},${a[1]} ${mx},${b[1]} ${b[0]},${b[1]}`;
  };
  const ordered = [...links].sort((a, b) => (kind(a) === "edge" ? 0 : 1) - (kind(b) === "edge" ? 0 : 1));
  const heads = ["SUPPLIERS · " + sups.length, "FACTORIES", "WAREHOUSES", "MARKETS"];
  return (
    <div className={`netmap ${focus ? "has-focus" : ""}`} ref={ref}>
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label="supply network map">
        {heads.map((t, i) => (
          <text key={t} className="col-label" x={i === 0 ? 4 : xs[i]} y={12} textAnchor={i === 0 ? "start" : i === 3 ? "end" : "middle"}>{t}</text>
        ))}
        {ordered.map((l, i) => <path key={i} className={kind(l)} d={path(l)} />)}
        {sups.map((n) => {
          const [x, y] = pos.get(n.id)!;
          const isDown = downSet.has(n.id), rec = recovering.has(n.id);
          return (
            <g key={n.id}>
              {isDown && <circle className="halo" cx={x} cy={y} r="6" />}
              <circle className={`node ${isDown ? "down" : rec ? "recover" : primSup.has(n.id) ? "sup" : "alt-sup"}`} cx={x} cy={y} r={isDown || rec ? 4.5 : 2.6}>
                <title>{n.id + (isDown ? " (disrupted)" : rec ? " (recovery source)" : "")}</title>
              </circle>
            </g>
          );
        })}
        {hubs.flat().map((n) => {
          const [x, y] = pos.get(n.id)!;
          const isDown = downSet.has(n.id);
          return (
            <g key={n.id}>
              {isDown && <circle className="halo" cx={x} cy={y} r="11" />}
              <circle className={`node hub ${isDown ? "down" : ""}`} cx={x} cy={y} r="9"><title>{n.id}</title></circle>
              <text className="node-label" x={x + (n.type === "market" ? -15 : 14)} y={y + 3.5} textAnchor={n.type === "market" ? "end" : "start"}>{n.id.split(":").pop()}</text>
            </g>
          );
        })}
      </svg>
      <div className="netmap-legend">
        <span><i style={{ background: "var(--accent)" }} />primary supplier</span>
        <span><i style={{ background: "var(--sim)", opacity: 0.55 }} />qualified alternate</span>
        {focus && <>
          <span><i style={{ background: "var(--bad)" }} />disrupted</span>
          <span><i className="line" style={{ color: "var(--bad)" }} />cut routes</span>
          <span><i className="line" style={{ color: "var(--sim)" }} />recovery routes</span>
        </>}
      </div>
    </div>
  );
}
