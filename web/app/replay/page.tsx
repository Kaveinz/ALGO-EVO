"use client";
import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useData } from "@/lib/data";
import { LineChart, Scatter, type Band, type Dot, type Series } from "@/components/charts";
import Timetable from "@/components/Timetable";
import CompBars from "@/components/CompBars";
import { CHAIN_COLOR } from "@/lib/colors";
import { n0, n2 } from "@/lib/format";

const GA_COLOR = "#6b7480";

export default function ReplayPage() {
  const { inst, manifest } = useData();
  const rp = inst?.replay;
  const B = rp?.budget ?? 1;
  const [pos, setPos] = useState(B);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(2);
  const raf = useRef<number | null>(null);
  const last = useRef(0);
  const posRef = useRef(pos);
  posRef.current = pos;

  // saat instance berganti: tampilkan hasil akhir dulu
  useEffect(() => { setPlaying(false); if (rp) setPos(rp.budget); }, [rp]);

  const tick = useCallback((t: number) => {
    const dt = (t - last.current) / 1000; last.current = t;
    const next = posRef.current + (B / 24) * speed * dt;
    if (next >= B) { setPos(B); setPlaying(false); return; }
    setPos(next);
    raf.current = requestAnimationFrame(tick);
  }, [B, speed]);
  useEffect(() => {
    if (!playing) { if (raf.current) cancelAnimationFrame(raf.current); return; }
    last.current = performance.now();
    raf.current = requestAnimationFrame(tick);
    return () => { if (raf.current) cancelAnimationFrame(raf.current); };
  }, [playing, tick]);

  const derived = useMemo(() => {
    if (!rp) return null;
    const feas: number[] = [];
    for (const [, h, s] of rp.trace) if (h === 0 && s != null) feas.push(s);
    for (const [, h, s] of rp.current) if (h === 0) feas.push(s);
    const lo = Math.min(...feas, rp.finalS), hi = Math.max(...feas, rp.finalS);
    const yd: [number, number] = [Math.pow(10, Math.floor(Math.log10(Math.max(1, lo * 0.9)))), Math.pow(10, Math.ceil(Math.log10(hi * 1.05)))];
    const hMax = Math.max(1, ...rp.trace.map((t) => (t[1] == null ? 0 : t[1])));
    return { yd, hMax };
  }, [rp]);

  if (!inst || !manifest) return <p className="muted">Memuat data…</p>;
  if (!rp || !derived) return <div className="note warn">Data replay tidak tersedia. Pastikan skenario C ikut dijalankan di <code>export_web.py</code>.</div>;

  const chains = rp.chains;
  const phaseAt = (p: number) => {
    if (p < rp.gaEnd) return { id: "GA", label: "Fase GA", color: GA_COLOR };
    for (const c of chains) if (p >= c.start && p <= c.end) return { id: `SA${c.index}`, label: `Fase SA · rantai ${c.index}`, color: CHAIN_COLOR[(c.index - 1) % 4] };
    const nxt = chains.find((c) => p < c.start);
    return { id: "CAL", label: nxt ? `Kalibrasi T₀ · elite ${nxt.index}` : "Selesai", color: "var(--ink-3)" };
  };
  const ph = phaseAt(pos);

  // best-so-far pada pos
  const traceUpTo = rp.trace.filter((t) => t[0] <= pos);
  const lastT = traceUpTo.at(-1);
  const bestH = lastT?.[1] ?? null, bestS = lastT?.[2] ?? null;
  const feasAt = bestH === 0;
  const snap = [...rp.snapshots].reverse().find((s) => s.evals <= pos) ?? rp.snapshots[0];
  const firstFeas = rp.trace.find((t) => t[1] === 0);

  // ---- seri grafik konvergensi
  const bestSeries: Series = {
    name: "Terbaik sejauh ini", color: "var(--ink)", kind: "step", width: 2.6,
    points: [...traceUpTo.map((t) => [t[0], t[1] === 0 ? t[2] : null] as [number, number | null]), [pos, feasAt ? bestS : null] as [number, number | null]],
  };
  const gaDots: Series = {
    name: "Anak GA (feasible)", color: GA_COLOR, kind: "dots", r: 2, opacity: 0.55,
    points: rp.current.filter((c) => c[3] === -1 && c[1] === 0 && c[0] <= pos).map((c) => [c[0], c[2]] as [number, number]),
  };
  const chainSeries: Series[] = chains.map((c, i) => ({
    name: `Posisi rantai SA ${c.index}`, color: CHAIN_COLOR[i % 4], width: 1.3, opacity: 0.8,
    points: rp.current.filter((x) => x[3] === i && x[1] === 0 && x[0] <= pos).map((x) => [x[0], x[2]] as [number, number]),
  }));
  const bands: Band[] = [
    { x0: 0, x1: rp.gaEnd, color: GA_COLOR, label: "GA", opacity: 0.1 },
    ...chains.map((c, i) => ({ x0: c.start, x1: c.end, color: CHAIN_COLOR[i % 4], label: `SA ${c.index}`, opacity: 0.1 })),
  ];

  const hSeries: Series = {
    name: "H terbaik (pelanggaran keras)", color: "var(--bad)", kind: "step", width: 2.2,
    points: [...traceUpTo.map((t) => [t[0], t[1]] as [number, number | null]), [pos, bestH] as [number, number | null]],
  };
  const tempSeries: Series[] = chains.map((c, i) => ({
    name: `T rantai ${c.index} (T₀=${n2(c.T0)})`, color: CHAIN_COLOR[i % 4], width: 2,
    points: c.temperature.filter((t) => t[0] <= pos),
  }));

  // ---- populasi saat serah-terima
  const eliteIdx = new Map<number, number>();
  rp.popFinal.forEach(([, , e]) => { if (e >= 0) eliteIdx.set(e, 1); });
  const dots: Dot[] = rp.popFinal.map(([h, s, e]) => ({
    x: h, y: s, color: e >= 0 ? CHAIN_COLOR[e % 4] : GA_COLOR, r: e >= 0 ? 6 : 3.2, ring: e >= 0,
    label: e >= 0 ? `Elite ${e + 1}: H=${h}, S=${s}` : `H=${h}, S=${s}`,
  }));

  const playLabel = playing ? "Jeda" : pos >= B ? "Putar ulang" : "Putar";
  const onPlay = () => { if (playing) { setPlaying(false); return; } if (pos >= B - 1) setPos(0); setPlaying(true); };

  const phaseNote = () => {
    const sAt = feasAt ? `S=${n0(bestS)}` : `H=${n0(bestH)} (belum feasible)`;
    if (ph.id === "GA") return `Populasi berevolusi lewat turnamen, crossover per course, mutasi, dan repair. Terbaik sejauh ini: ${sAt}. GA bertugas menemukan jadwal feasible lebih dulu.`;
    if (ph.id === "CAL") return `Serah-terima: elite dipilih dari populasi GA berdasarkan jarak Hamming ≥ ${rp.minDist} kuliah, lalu 100 gerakan acak dipakai untuk mengkalibrasi suhu awal T₀ (biayanya masuk anggaran SA).`;
    const c = chains[Number(ph.id.slice(2)) - 1];
    return `Rantai SA ${c.index} memperbaiki elite ${c.index} (S awal ${n0(c.startS)}). Suhu turun dari ${n2(c.T0)} ke ~0,2; gerakan yang menaikkan H selalu ditolak, gerakan yang memburuk S kadang diterima. Terbaik sejauh ini: ${sAt}.`;
  };

  return (
    <div className="stack">
      <div className="page-head">
        <div className="eyebrow">Replay · {inst.name} · skenario C · run #{rp.run}</div>
        <h1>Replay proses algoritma</h1>
        <p>
          Putar ulang satu run hibrida GA→SA dari awal sampai akhir. Garis hitam adalah solusi terbaik sejauh ini; garis berwarna adalah posisi
          tiap rantai SA yang sedang menjelajah. {rp.matchesExperiment ? "Run ini identik dengan run di eksperimen (seed sama, hasil H/S sama)." : "Perhatian: hasil replay berbeda dari run eksperimen."}
        </p>
      </div>

      <section className="card">
        <div className="row" style={{ marginBottom: 12 }}>
          <button className="btn primary" onClick={onPlay}>{playLabel}</button>
          <button className="btn" onClick={() => { setPlaying(false); setPos(0); }}>Ke awal</button>
          <button className="btn" onClick={() => { setPlaying(false); setPos(B); }}>Ke akhir</button>
          <div className="seg" role="group" aria-label="Kecepatan">
            {[1, 2, 4, 8].map((s) => <button key={s} className={speed === s ? "on" : ""} onClick={() => setSpeed(s)}>{s}×</button>)}
          </div>
          <span className="spacer" />
          <span className="badge neutral mono">eval {n0(Math.round(pos))} / {n0(B)}</span>
          <span className="badge" style={{ background: "var(--surface-2)", color: "var(--ink)" }}><i style={{ width: 8, height: 8, borderRadius: 4, background: ph.color }} />{ph.label}</span>
        </div>
        <Timeline rp={rp} pos={pos} onSeek={(p) => { setPlaying(false); setPos(p); }} />
        <input type="range" min={0} max={B} step={Math.max(1, Math.round(B / 600))} value={Math.round(pos)} aria-label="Posisi replay"
          onChange={(e) => { setPlaying(false); setPos(Number(e.target.value)); }} style={{ marginTop: 8 }} />
        <p className="phase-note" style={{ margin: "6px 0 0" }}>{phaseNote()}</p>
        <div className="kpis" style={{ marginTop: 12 }}>
          <div className="kpi"><b style={{ color: feasAt ? "var(--good)" : "var(--bad)" }}>{bestH == null ? "—" : n0(bestH)}</b><span>H terbaik {feasAt ? "(feasible)" : "(belum feasible)"}</span></div>
          <div className="kpi"><b>{feasAt ? n0(bestS) : "—"}</b><span>S terbaik sejauh ini</span></div>
          <div className="kpi"><b>{firstFeas ? n0(firstFeas[0]) : "—"}</b><span>eval saat pertama feasible</span></div>
          <div className="kpi"><b>{n0(rp.finalS)}</b><span>S akhir run ini (H={rp.finalH})</span></div>
        </div>
      </section>

      <div className="grid2">
        <section className="card">
          <div className="card-head"><h2>Kualitas jadwal (S)</h2><p>skala log · hanya solusi feasible</p></div>
          <LineChart series={[gaDots, ...chainSeries, bestSeries]} xDomain={[0, B]} yDomain={derived.yd} yLog bands={bands} cursorX={pos}
            xLabel="evaluasi" xFormat={(v) => (v >= 1000 ? `${Math.round(v / 1000)}k` : String(v))} height={290} hover={false} />
        </section>
        <section className="card">
          <div className="card-head"><h2>Pelanggaran keras (H)</h2><p>harus 0 untuk feasible</p></div>
          <LineChart series={[hSeries]} xDomain={[0, B]} yDomain={[0, Math.max(2, derived.hMax * 1.05)]} bands={[bands[0]]} cursorX={pos}
            xLabel="evaluasi" xFormat={(v) => (v >= 1000 ? `${Math.round(v / 1000)}k` : String(v))} height={150} hover={false} legend={false} />
          <div className="card-head" style={{ marginTop: 14 }}><h2>Suhu SA</h2><p>pendinginan geometrik, skala log</p></div>
          <LineChart series={tempSeries} xDomain={[rp.gaEnd, B]} yLog yDomain={[0.1, Math.pow(10, Math.ceil(Math.log10(Math.max(...chains.map((c) => c.T0)) * 1.1)))]}
            cursorX={Math.max(pos, rp.gaEnd)} xLabel="evaluasi" xFormat={(v) => (v >= 1000 ? `${Math.round(v / 1000)}k` : String(v))} height={150} hover={false} />
        </section>
      </div>

      <div className="grid2">
        <section className="card">
          <div className="card-head"><h2>Jadwal terbaik pada titik ini</h2><p>{snap.phase === "GA" ? "dari GA" : `dari ${snap.phase.replace("SA", "rantai SA ")}`} · eval {n0(snap.evals)}</p></div>
          <Timetable inst={inst} per={snap.per} room={snap.room} filter={{ kind: "all", value: "" }} compact />
          <div style={{ height: 12 }} />
          <CompBars comp={snap.comp} />
        </section>
        <div className="stack">
          <section className="card">
            <div className="card-head"><h2>Serah-terima GA → SA</h2><p>populasi akhir fase GA ({rp.popFinal.length} individu)</p></div>
            <Scatter dots={dots} xLabel="H (pelanggaran keras)" yLabel="S (penalti soft)" height={210} />
            <div className="legend" style={{ marginTop: 6 }}>
              <span className="k"><span className="sw" style={{ background: GA_COLOR }} />individu populasi</span>
              {chains.map((c, i) => <span className="k" key={c.index}><span className="sw" style={{ background: CHAIN_COLOR[i % 4] }} />elite {c.index}</span>)}
            </div>
            <p className="muted" style={{ fontSize: 13, margin: "10px 0 6px" }}>Jarak Hamming antar-elite (batas minimum {rp.minDist} kuliah dari {inst.lectures}):</p>
            <div className="heat" style={{ gridTemplateColumns: `auto repeat(${chains.length}, 1fr)`, maxWidth: 320 }}>
              <div />{chains.map((c) => <div key={c.index} style={{ fontWeight: 600 }}>E{c.index}</div>)}
              {rp.hamming.map((row, i) => (<Fragment key={i}>
                <div style={{ fontWeight: 600 }}>E{i + 1}</div>
                {row.map((v, j) => <div key={`${i}-${j}`} style={{ background: i === j ? "var(--surface-2)" : v >= rp.minDist ? "var(--good-soft)" : "var(--warn-soft)", color: i === j ? "var(--ink-3)" : "var(--ink)" }}>{i === j ? "—" : v}</div>)}
              </Fragment>))}
            </div>
          </section>
          <section className="card">
            <div className="card-head"><h2>Rantai SA</h2><p>perbaikan tiap elite</p></div>
            <div className="tbl-wrap">
              <table className="tbl">
                <thead><tr><th>Rantai</th><th className="num">T₀</th><th className="num">α</th><th className="num">Level</th><th className="num">Eval</th><th className="num">S awal</th><th className="num">S terbaik</th><th className="num">Δ</th></tr></thead>
                <tbody>{chains.map((c, i) => (
                  <tr key={c.index} className={c.bestS === rp.finalS ? "hl" : ""}>
                    <td><span className="swatch" style={{ background: CHAIN_COLOR[i % 4] }} />SA {c.index}</td>
                    <td className="num">{n2(c.T0)}</td><td className="num">{c.alpha.toFixed(4)}</td><td className="num">{c.K}</td><td className="num">{n0(c.E)}</td>
                    <td className="num">{n0(c.startS)}</td><td className="num">{n0(c.bestS)}</td>
                    <td className="num" style={{ color: "var(--good)" }}>−{c.startS ? Math.round(((c.startS - c.bestS) / c.startS) * 100) : 0}%</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
            <p className="faint" style={{ fontSize: 12.5, margin: "8px 0 0" }}>Baris yang disorot adalah rantai yang menghasilkan solusi akhir. α = faktor pendinginan per level suhu.</p>
          </section>
        </div>
      </div>
    </div>
  );
}

function Timeline({ rp, pos, onSeek }: { rp: NonNullable<ReturnType<typeof useData>["inst"]>["replay"] & object; pos: number; onSeek: (p: number) => void }) {
  const B = rp.budget;
  const segs = [{ label: "GA", from: 0, to: rp.gaEnd, color: GA_COLOR }, ...rp.chains.map((c, i) => ({ label: `SA ${c.index}`, from: i === 0 ? rp.gaEnd : rp.chains[i - 1].end, to: c.end, color: CHAIN_COLOR[i % 4] }))];
  return (
    <div className="timeline" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); onSeek(Math.max(0, Math.min(B, ((e.clientX - r.left) / r.width) * B))); }}
      role="presentation" title="Klik untuk lompat ke titik tertentu">
      {segs.map((s) => (
        <div key={s.label} className="seg-p" style={{ width: `${((s.to - s.from) / B) * 100}%`, background: s.color }}>{s.label}</div>
      ))}
      <div className="head" style={{ left: `${(pos / B) * 100}%` }} />
    </div>
  );
}