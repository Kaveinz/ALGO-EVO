"use client";
import { useMemo, useRef, useState, type ReactNode } from "react";

export function niceTicks(min: number, max: number, n = 5): number[] {
  if (!isFinite(min) || !isFinite(max)) return [0, 1];
  if (min === max) return [min];
  const span = max - min, raw = span / n;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const norm = raw / mag;
  const step = (norm < 1.5 ? 1 : norm < 3.5 ? 2 : norm < 7.5 ? 5 : 10) * mag;
  const out: number[] = [];
  for (let v = Math.ceil(min / step) * step; v <= max + step * 1e-6; v += step) out.push(+v.toPrecision(12));
  return out;
}
function logTicks(min: number, max: number, mults: number[] = [1, 2, 5]): number[] {
  const out: number[] = [];
  for (let e = Math.floor(Math.log10(Math.max(min, 1e-9))); e <= Math.ceil(Math.log10(max)); e++)
    for (const m of mults) { const v = m * Math.pow(10, e); if (v >= min * 0.999 && v <= max * 1.001) out.push(v); }
  return out;
}
export const fmtNum = (v: number) => (Math.abs(v) >= 10000 ? `${+(v / 1000).toFixed(1)}k` : Math.abs(v) >= 100 ? v.toFixed(0) : +v.toFixed(2) + "");

export type Series = {
  name: string; color: string; points: [number, number | null][];
  dash?: string; width?: number; opacity?: number; kind?: "line" | "dots" | "step"; r?: number;
};
export type Band = { x0: number; x1: number; color: string; label?: string; opacity?: number };

export function LineChart({
  series, xDomain, yDomain, yLog = false, bands = [], xLabel, yLabel, height = 280, xFormat = fmtNum, yFormat = fmtNum,
  cursorX, hover = true, legend = true, yTicksOverride,
}: {
  series: Series[]; xDomain?: [number, number]; yDomain?: [number, number]; yLog?: boolean; bands?: Band[];
  xLabel?: string; yLabel?: string; height?: number; xFormat?: (v: number) => string; yFormat?: (v: number) => string;
  cursorX?: number; hover?: boolean; legend?: boolean; yTicksOverride?: number[];
}) {
  const W = 720, H = height, m = { l: 52, r: 14, t: 12, b: xLabel ? 40 : 28 };
  const ref = useRef<SVGSVGElement>(null);
  const [hx, setHx] = useState<number | null>(null);
  const [tipPos, setTipPos] = useState<{ x: number; y: number } | null>(null);

  const dom = useMemo(() => {
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const s of series) for (const [x, y] of s.points) {
      if (y == null || !isFinite(y)) continue;
      if (yLog && y <= 0) continue;
      x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    }
    if (!isFinite(x0)) { x0 = 0; x1 = 1; y0 = 0; y1 = 1; }
    const xd: [number, number] = xDomain ?? [x0, x1];
    let yd: [number, number] = yDomain ?? [y0, y1];
    if (!yDomain) {
      if (yLog) yd = [Math.pow(10, Math.floor(Math.log10(y0))), Math.pow(10, Math.ceil(Math.log10(y1 * 1.05)))];
      else { const pad = (y1 - y0) * 0.06 || 1; yd = [Math.min(0, y0 - pad > 0 ? Math.max(0, y0 - pad) : y0), y1 + pad]; if (y0 > 0 && y0 - pad > 0) yd[0] = Math.max(0, y0 - pad); }
    }
    if (yd[0] === yd[1]) yd = [yd[0] - 1, yd[1] + 1];
    return { xd, yd };
  }, [series, xDomain, yDomain, yLog]);

  const sx = (x: number) => m.l + ((x - dom.xd[0]) / (dom.xd[1] - dom.xd[0] || 1)) * (W - m.l - m.r);
  const sy = (y: number) => {
    const [a, b] = dom.yd;
    const t = yLog ? (Math.log10(Math.max(y, a)) - Math.log10(a)) / (Math.log10(b) - Math.log10(a) || 1) : (y - a) / (b - a || 1);
    return H - m.b - t * (H - m.t - m.b);
  };
  const xt = niceTicks(dom.xd[0], dom.xd[1], 6);
  const yt = yTicksOverride ?? (yLog ? logTicks(dom.yd[0], dom.yd[1], height < 200 ? [1] : [1, 2, 5]) : niceTicks(dom.yd[0], dom.yd[1], 5));

  const path = (s: Series) => {
    let d = "", pen = false, last: [number, number] | null = null;
    for (const [x, y] of s.points) {
      if (y == null || !isFinite(y) || (yLog && y <= 0)) { pen = false; last = null; continue; }
      const X = sx(x), Y = sy(y);
      if (s.kind === "step" && last && pen) d += `L${X.toFixed(1)} ${last[1].toFixed(1)}`;
      d += `${pen ? "L" : "M"}${X.toFixed(1)} ${Y.toFixed(1)}`;
      pen = true; last = [X, Y];
    }
    return d;
  };

  const onMove = (e: React.MouseEvent) => {
    if (!hover || !ref.current) return;
    const r = ref.current.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    if (px < m.l || px > W - m.r) { setHx(null); return; }
    setHx(dom.xd[0] + ((px - m.l) / (W - m.l - m.r)) * (dom.xd[1] - dom.xd[0]));
    setTipPos({ x: e.clientX, y: e.clientY });
  };
  const tipRows = useMemo(() => {
    if (hx == null) return [];
    return series.filter((s) => s.kind !== "dots").map((s) => {
      let best: [number, number | null] | null = null, bd = Infinity;
      for (const p of s.points) { const d = Math.abs(p[0] - hx); if (p[1] != null && d < bd) { bd = d; best = p; } }
      return best ? { name: s.name, color: s.color, y: best[1] as number, x: best[0] } : null;
    }).filter(Boolean) as { name: string; color: string; y: number; x: number }[];
  }, [hx, series]);

  return (
    <div>
      <svg ref={ref} className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={yLabel ?? "grafik"}
        onMouseMove={onMove} onMouseLeave={() => { setHx(null); setTipPos(null); }}>
        {bands.map((b, i) => (
          <g key={i}>
            <rect x={sx(b.x0)} y={m.t} width={Math.max(0, sx(b.x1) - sx(b.x0))} height={H - m.t - m.b} fill={b.color} opacity={b.opacity ?? 0.08} />
            {b.label && <text x={(sx(b.x0) + sx(b.x1)) / 2} y={m.t + 11} textAnchor="middle" className="t-strong" style={{ fontSize: 10.5 }}>{b.label}</text>}
          </g>
        ))}
        {yt.map((v) => (
          <g key={`y${v}`}>
            <line className="gridl" x1={m.l} x2={W - m.r} y1={sy(v)} y2={sy(v)} />
            <text x={m.l - 7} y={sy(v) + 3.5} textAnchor="end">{yFormat(v)}</text>
          </g>
        ))}
        {xt.map((v) => (
          <g key={`x${v}`}>
            <line className="axis" x1={sx(v)} x2={sx(v)} y1={H - m.b} y2={H - m.b + 4} />
            <text x={sx(v)} y={H - m.b + 16} textAnchor="middle">{xFormat(v)}</text>
          </g>
        ))}
        <line className="axis" x1={m.l} x2={W - m.r} y1={H - m.b} y2={H - m.b} />
        {xLabel && <text x={(m.l + W - m.r) / 2} y={H - 4} textAnchor="middle">{xLabel}</text>}
        {yLabel && <text transform={`translate(12 ${(m.t + H - m.b) / 2}) rotate(-90)`} textAnchor="middle">{yLabel}</text>}
        {series.map((s, i) =>
          s.kind === "dots" ? (
            <g key={i} opacity={s.opacity ?? 0.5}>
              {s.points.filter(([, y]) => y != null && isFinite(y as number) && !(yLog && (y as number) <= 0)).map(([x, y], j) => (
                <circle key={j} cx={sx(x)} cy={sy(y as number)} r={s.r ?? 2} fill={s.color} />
              ))}
            </g>
          ) : (
            <path key={i} d={path(s)} fill="none" stroke={s.color} strokeWidth={s.width ?? 2} strokeDasharray={s.dash}
              opacity={s.opacity ?? 1} strokeLinejoin="round" strokeLinecap="round" />
          ),
        )}
        {cursorX != null && (
          <line x1={sx(cursorX)} x2={sx(cursorX)} y1={m.t} y2={H - m.b} stroke="var(--ink)" strokeWidth={1.2} strokeDasharray="3 3" />
        )}
        {hx != null && <line x1={sx(hx)} x2={sx(hx)} y1={m.t} y2={H - m.b} stroke="var(--ink-3)" strokeWidth={1} />}
      </svg>
      {legend && series.some((s) => s.name) && (
        <div className="legend" style={{ marginTop: 6 }}>
          {series.filter((s) => s.name).map((s, i) => (
            <span className="k" key={i}><span className="sw" style={{ background: s.color, opacity: s.opacity ?? 1 }} />{s.name}</span>
          ))}
        </div>
      )}
      {hx != null && tipPos && tipRows.length > 0 && (
        <div className="tip" style={{ left: Math.min(tipPos.x + 14, (typeof window !== "undefined" ? window.innerWidth : 2000) - 270), top: tipPos.y + 14 }}>
          <div style={{ opacity: 0.7 }}>{xLabel ? `${xLabel}: ` : ""}{xFormat(hx)}</div>
          {tipRows.map((r) => <div key={r.name}><span style={{ color: r.color, filter: "brightness(1.5)" }}>●</span> {r.name}: <b>{yFormat(r.y)}</b></div>)}
        </div>
      )}
    </div>
  );
}

/* ---------------- boxplot ---------------- */
export type BoxDatum = { label: string; color: string; values: number[]; missing?: number; sub?: string };
function quant(a: number[], q: number) {
  const s = [...a].sort((x, y) => x - y); const pos = (s.length - 1) * q; const lo = Math.floor(pos), hi = Math.ceil(pos);
  return s[lo] + (s[hi] - s[lo]) * (pos - lo);
}
export function BoxPlot({ data, height = 300, yLabel = "S (penalti soft)", highlight }: { data: BoxDatum[]; height?: number; yLabel?: string; highlight?: string }) {
  const W = 720, H = height, m = { l: 52, r: 12, t: 12, b: 46 };
  const all = data.flatMap((d) => d.values);
  const y1 = all.length ? Math.max(...all) : 1, y0 = all.length ? Math.min(...all) : 0;
  const pad = (y1 - y0) * 0.08 || 1;
  const lo = Math.max(0, y0 - pad), hi = y1 + pad;
  const sy = (v: number) => H - m.b - ((v - lo) / (hi - lo)) * (H - m.t - m.b);
  const bw = (W - m.l - m.r) / data.length;
  const [tip, setTip] = useState<{ x: number; y: number; d: BoxDatum } | null>(null);
  return (
    <div>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Boxplot S per skenario">
        {niceTicks(lo, hi, 5).map((v) => (
          <g key={v}><line className="gridl" x1={m.l} x2={W - m.r} y1={sy(v)} y2={sy(v)} /><text x={m.l - 7} y={sy(v) + 3.5} textAnchor="end">{fmtNum(v)}</text></g>
        ))}
        <line className="axis" x1={m.l} x2={W - m.r} y1={H - m.b} y2={H - m.b} />
        <text transform={`translate(12 ${(m.t + H - m.b) / 2}) rotate(-90)`} textAnchor="middle">{yLabel}</text>
        {data.map((d, i) => {
          const cx = m.l + bw * (i + 0.5), w = Math.min(34, bw * 0.5);
          const has = d.values.length > 0;
          const q1 = has ? quant(d.values, 0.25) : 0, q2 = has ? quant(d.values, 0.5) : 0, q3 = has ? quant(d.values, 0.75) : 0;
          const mn = has ? Math.min(...d.values) : 0, mx = has ? Math.max(...d.values) : 0;
          return (
            <g key={d.label} onMouseMove={(e) => setTip({ x: e.clientX, y: e.clientY, d })} onMouseLeave={() => setTip(null)} opacity={highlight && highlight !== d.label ? 0.55 : 1}>
              <rect x={cx - bw / 2} y={m.t} width={bw} height={H - m.t - m.b} fill="transparent" />
              {has ? (
                <>
                  <line x1={cx} x2={cx} y1={sy(mn)} y2={sy(mx)} stroke={d.color} strokeWidth={1.6} />
                  <line x1={cx - w / 3} x2={cx + w / 3} y1={sy(mn)} y2={sy(mn)} stroke={d.color} strokeWidth={1.6} />
                  <line x1={cx - w / 3} x2={cx + w / 3} y1={sy(mx)} y2={sy(mx)} stroke={d.color} strokeWidth={1.6} />
                  <rect x={cx - w / 2} y={sy(q3)} width={w} height={Math.max(2, sy(q1) - sy(q3))} fill={d.color} fillOpacity={0.28} stroke={d.color} strokeWidth={1.6} rx={3} />
                  <line x1={cx - w / 2} x2={cx + w / 2} y1={sy(q2)} y2={sy(q2)} stroke={d.color} strokeWidth={2.6} />
                  {d.values.map((v, j) => <circle key={j} cx={cx + ((j % 5) - 2) * 3.2} cy={sy(v)} r={2.2} fill={d.color} opacity={0.75} />)}
                </>
              ) : (
                <text x={cx} y={(H - m.b + m.t) / 2} textAnchor="middle" className="t-strong" style={{ fill: "var(--bad)" }}>tak feasible</text>
              )}
              <text x={cx} y={H - m.b + 16} textAnchor="middle" className="t-strong" style={{ fontWeight: 600 }}>{d.label}</text>
              {d.sub && <text x={cx} y={H - m.b + 30} textAnchor="middle" style={{ fontSize: 10.5 }}>{d.sub}</text>}
            </g>
          );
        })}
      </svg>
      {tip && (
        <div className="tip" style={{ left: tip.x + 14, top: tip.y + 14 }}>
          <b>{tip.d.label}</b>{tip.d.values.length ? <> · median {fmtNum(quant(tip.d.values, 0.5))}<br />min {fmtNum(Math.min(...tip.d.values))} · maks {fmtNum(Math.max(...tip.d.values))}</> : null}
          {tip.d.missing ? <><br />{tip.d.missing} run tidak feasible</> : null}
        </div>
      )}
    </div>
  );
}

/* ---------------- scatter populasi (H vs S) ---------------- */
export type Dot = { x: number; y: number; color: string; r?: number; label?: string; ring?: boolean };
export function Scatter({ dots, xLabel, yLabel, height = 240 }: { dots: Dot[]; xLabel: string; yLabel: string; height?: number }) {
  const W = 480, H = height, m = { l: 52, r: 14, t: 12, b: 38 };
  const xs = dots.map((d) => d.x), ys = dots.map((d) => d.y);
  const x0 = Math.min(...xs, 0), x1 = Math.max(...xs, 1), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const px = (v: number) => m.l + ((v - x0) / (x1 - x0 || 1)) * (W - m.l - m.r);
  const py = (v: number) => H - m.b - ((v - y0) / (y1 - y0 || 1)) * (H - m.t - m.b);
  const [tip, setTip] = useState<{ x: number; y: number; t: ReactNode } | null>(null);
  return (
    <div>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Sebaran populasi">
        {niceTicks(y0, y1, 4).map((v) => <g key={`y${v}`}><line className="gridl" x1={m.l} x2={W - m.r} y1={py(v)} y2={py(v)} /><text x={m.l - 7} y={py(v) + 3.5} textAnchor="end">{fmtNum(v)}</text></g>)}
        {niceTicks(x0, x1, 5).map((v) => <g key={`x${v}`}><line className="axis" x1={px(v)} x2={px(v)} y1={H - m.b} y2={H - m.b + 4} /><text x={px(v)} y={H - m.b + 16} textAnchor="middle">{fmtNum(v)}</text></g>)}
        <line className="axis" x1={m.l} x2={W - m.r} y1={H - m.b} y2={H - m.b} />
        <text x={(m.l + W - m.r) / 2} y={H - 3} textAnchor="middle">{xLabel}</text>
        <text transform={`translate(12 ${(m.t + H - m.b) / 2}) rotate(-90)`} textAnchor="middle">{yLabel}</text>
        {dots.map((d, i) => (
          <g key={i} onMouseMove={(e) => setTip({ x: e.clientX, y: e.clientY, t: d.label ?? `H=${d.x}, S=${d.y}` })} onMouseLeave={() => setTip(null)}>
            <circle cx={px(d.x)} cy={py(d.y)} r={d.r ?? 3.4} fill={d.color} opacity={d.ring ? 1 : 0.55} stroke={d.ring ? "var(--ink)" : "none"} strokeWidth={d.ring ? 1.8 : 0} />
          </g>
        ))}
      </svg>
      {tip && <div className="tip" style={{ left: tip.x + 14, top: tip.y + 14 }}>{tip.t}</div>}
    </div>
  );
}

/* ---------------- bar horizontal sederhana ---------------- */
export function HBars({ rows, unit = "", max, fmt }: { rows: { label: string; value: number | null; color: string; note?: string }[]; unit?: string; max?: number; fmt?: (v: number) => string }) {
  const mx = max ?? Math.max(1, ...rows.map((r) => r.value ?? 0));
  return (
    <div style={{ display: "grid", gap: 7 }}>
      {rows.map((r) => (
        <div key={r.label} style={{ display: "grid", gridTemplateColumns: "120px 1fr 74px", alignItems: "center", gap: 10, fontSize: 13 }}>
          <span className="muted">{r.label}</span>
          <div style={{ background: "var(--surface-2)", borderRadius: 5, height: 14, position: "relative" }}>
            {r.value != null && <div style={{ width: `${Math.max(1.5, (r.value / mx) * 100)}%`, height: "100%", background: r.color, borderRadius: 5 }} />}
          </div>
          <span className="mono" style={{ textAlign: "right" }}>{r.value == null ? "—" : (fmt ? fmt(r.value) : fmtNum(r.value)) + unit}</span>
        </div>
      ))}
    </div>
  );
}
