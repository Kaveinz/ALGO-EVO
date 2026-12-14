"use client";
import { useMemo, useState } from "react";
import { useData } from "@/lib/data";
import { BoxPlot, HBars, LineChart, type BoxDatum, type Series } from "@/components/charts";
import { SCN_COLOR, SCN_LABEL } from "@/lib/colors";
import { n0, n1, n2, pct, pv, secs } from "@/lib/format";
import type { StatRow, SummaryRow } from "@/lib/types";

export default function PerbandinganPage() {
  const { inst, manifest, stats, instName, setInstName } = useData();
  const [sel, setSel] = useState<string[]>(["A", "B1", "B2", "C"]);

  const scnCodes = manifest?.scenarios.map((s) => s.code) ?? [];
  const sumBy = useMemo(() => {
    const m = new Map<string, SummaryRow>();
    inst?.summary.forEach((r) => m.set(r.scenario, r));
    return m;
  }, [inst]);

  if (!inst || !manifest || !stats) return <p className="muted">Memuat data…</p>;

  const toggle = (c: string) => setSel((s) => (s.includes(c) ? (s.length > 1 ? s.filter((x) => x !== c) : s) : [...s, c]));
  const best = [...sumBy.values()].filter((r) => r.feas_rate === 1 && r.S_mean != null).sort((a, b) => a.S_mean! - b.S_mean!)[0];
  const runsN = manifest.runs;

  // boxplot data: hanya run feasible
  const boxData: BoxDatum[] = scnCodes.map((c) => {
    const rows = inst.runs[c] ?? [];
    const f = rows.filter((r) => r.feasible);
    return { label: c, color: SCN_COLOR[c], values: f.map((r) => r.S), missing: rows.length - f.length, sub: f.length < rows.length ? `${f.length}/${rows.length} feasible` : undefined };
  });

  // kurva konvergensi (rata-rata S dari run yang sudah feasible)
  const convSeries: Series[] = sel.filter((c) => inst.curves[c]).map((c) => ({
    name: c, color: SCN_COLOR[c], width: c === "C" ? 3 : 2, kind: "step",
    points: inst.curves[c].evals.map((e, i) => [e, inst.curves[c].Smean[i]] as [number, number | null]),
  }));
  const feasSeries: Series[] = sel.filter((c) => inst.curves[c]).map((c) => ({
    name: c, color: SCN_COLOR[c], width: c === "C" ? 3 : 2, kind: "step",
    points: inst.curves[c].evals.map((e, i) => [e, inst.curves[c].feasFrac[i] * 100] as [number, number | null]),
  }));
  const allS = convSeries.flatMap((s) => s.points.map((p) => p[1]).filter((v): v is number => v != null && v > 0));

  const statsRows = inst.stats;
  const rel = stats.relImprovement;

  const verdict = (r: StatRow) => {
    if (!r.signifikan) return <span className="badge neutral">tidak signifikan</span>;
    return r.median_C < r.median_pembanding ? <span className="badge good">C lebih baik</span> : <span className="badge bad">{r.pembanding} lebih baik</span>;
  };

  // heat table lintas-instance
  const instNames = manifest.instances.map((i) => i.name);
  const cell = (n: string, c: string) => stats.summary.find((r) => r.instance === n && r.scenario === c);

  return (
    <div className="stack">
      <div className="page-head">
        <div className="eyebrow">Perbandingan · {inst.name}</div>
        <h1>Hibrida vs GA saja vs SA saja</h1>
        <p>
          Semua skenario memakai anggaran evaluasi yang sama (B = {n0(inst.budget)}) dan {runsN} run dengan seed berbeda. S adalah penalti soft
          (lebih kecil lebih baik) dan hanya dihitung dari run yang feasible; run yang tidak feasible dicatat terpisah.
        </p>
      </div>

      <div className="card">
        <div className="row">
          <label className="sel"><span>Instance</span>
            <select value={instName} onChange={(e) => setInstName(e.target.value)}>{manifest.instances.map((i) => <option key={i.name}>{i.name}</option>)}</select>
          </label>
          {best && <span className="muted" style={{ fontSize: 14 }}>S rata-rata terkecil di antara skenario yang selalu feasible: <b style={{ color: SCN_COLOR[best.scenario] }}>{best.scenario}</b> ({n1(best.S_mean)}).</span>}
          {!best && <span className="badge warn">tidak ada skenario yang feasible di semua run pada instance ini</span>}
        </div>
      </div>

      <section className="card">
        <div className="card-head"><h2>Ringkasan skenario</h2><p>{runsN} run per skenario</p></div>
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>Skenario</th><th className="num">Feasible</th><th className="num">S terbaik</th><th className="num">S rata-rata</th><th className="num">Simpangan</th><th className="num">Eval feasible pertama</th><th className="num">Waktu</th></tr></thead>
            <tbody>{manifest.scenarios.map((s) => {
              const r = sumBy.get(s.code);
              if (!r) return null;
              return (
                <tr key={s.code} className={best?.scenario === s.code ? "hl" : ""}>
                  <td><span className="swatch" style={{ background: SCN_COLOR[s.code] }} /><b>{s.code}</b> <span className="muted">{s.desc}</span></td>
                  <td className="num">{pct(r.feas_rate)}</td><td className="num">{n0(r.S_best)}</td><td className="num">{n1(r.S_mean)}</td><td className="num">{n1(r.S_std)}</td>
                  <td className="num">{n0(r.first_feas_evals)}</td><td className="num">{secs(r.time_mean)}</td>
                </tr>
              );
            })}</tbody>
          </table>
        </div>
        <p className="faint" style={{ fontSize: 12.5, margin: "8px 0 0" }}>Baris yang disorot = S rata-rata terkecil di antara skenario yang feasible di seluruh run.</p>
      </section>

      <section className="card">
        <div className="card-head"><h2>Sebaran S per skenario</h2><p>kotak = kuartil, garis tebal = median, titik = tiap run</p></div>
        <BoxPlot data={boxData} />
      </section>

      <section className="card">
        <div className="card-head"><h2>Konvergensi</h2><p>rata-rata S dari run yang sudah feasible, terhadap jumlah evaluasi</p></div>
        <div className="chips" style={{ marginBottom: 10 }}>
          {scnCodes.map((c) => (
            <button key={c} className={`chip${sel.includes(c) ? " on" : ""}`} onClick={() => toggle(c)} aria-pressed={sel.includes(c)}>
              <i style={{ background: SCN_COLOR[c] }} />{c}
            </button>
          ))}
        </div>
        <div className="grid2">
          <div>
            <h3 style={{ marginBottom: 6 }}>S rata-rata</h3>
            <LineChart series={convSeries} xDomain={[0, inst.budget]} yLog yDomain={allS.length ? [Math.pow(10, Math.floor(Math.log10(Math.min(...allS) * 0.9))), Math.pow(10, Math.ceil(Math.log10(Math.max(...allS) * 1.05)))] : undefined}
              xLabel="evaluasi" xFormat={(v) => (v >= 1000 ? `${Math.round(v / 1000)}k` : String(v))} height={260} />
          </div>
          <div>
            <h3 style={{ marginBottom: 6 }}>Persentase run yang sudah feasible</h3>
            <LineChart series={feasSeries} xDomain={[0, inst.budget]} yDomain={[0, 100]} yFormat={(v) => `${v}%`}
              xLabel="evaluasi" xFormat={(v) => (v >= 1000 ? `${Math.round(v / 1000)}k` : String(v))} height={260} />
          </div>
        </div>
      </section>

      <div className="grid2">
        <section className="card">
          <div className="card-head"><h2>Ablasi hibrida</h2><p>S rata-rata (lebih kecil lebih baik)</p></div>
          <h3 style={{ margin: "0 0 8px" }}>Elite: jumlah, keragaman, perlakuan infeasible</h3>
          <HBars rows={["C", "C1", "C2", "C3"].filter((c) => sumBy.has(c)).map((c) => ({ label: `${c} · ${c === "C" ? "k=3 beragam" : c === "C1" ? "k=1" : c === "C2" ? "k=3 biasa" : "SA-infeasible"}`, value: sumBy.get(c)!.feas_rate > 0 ? sumBy.get(c)!.S_mean : null, color: SCN_COLOR[c] }))} />
          <h3 style={{ margin: "16px 0 8px" }}>Pembagian anggaran GA/SA</h3>
          <HBars rows={["D1", "C", "D2"].filter((c) => sumBy.has(c)).map((c) => ({ label: `${c} · ${c === "D1" ? "20/80" : c === "C" ? "40/60" : "60/40"}`, value: sumBy.get(c)!.feas_rate > 0 ? sumBy.get(c)!.S_mean : null, color: SCN_COLOR[c] }))} />
          <p className="faint" style={{ fontSize: 12.5, margin: "10px 0 0" }}>Batang kosong (—) berarti tidak ada run yang feasible.</p>
        </section>
        <section className="card">
          <div className="card-head"><h2>Perbaikan relatif C terhadap A</h2><p>(S<sub>GA</sub> − S<sub>hibrida</sub>) / S<sub>GA</sub></p></div>
          <HBars max={1} fmt={(v) => `${(v * 100).toFixed(0)}%`} rows={rel.map((r) => ({ label: r.instance, value: r.perbaikan_relatif != null ? Math.max(0, r.perbaikan_relatif) : null, color: r.perbaikan_relatif != null && r.perbaikan_relatif < 0 ? "var(--bad)" : SCN_COLOR.C, note: "" }))} />
          <p className="faint" style={{ fontSize: 12.5, margin: "10px 0 0" }}>
            Tanda — berarti GA saja tidak feasible di semua run (S GA tidak terdefinisi), jadi perbaikan relatif tidak dapat dihitung.
            {rel.some((r) => r.perbaikan_relatif != null && r.perbaikan_relatif < 0) && " Batang merah: hibrida lebih buruk daripada GA."}
          </p>
          <div className="tbl-wrap" style={{ marginTop: 8 }}>
            <table className="tbl"><thead><tr><th>Instance</th><th className="num">S GA</th><th className="num">S hibrida</th><th className="num">Perbaikan</th></tr></thead>
              <tbody>{rel.map((r) => <tr key={r.instance}><td>{r.instance}</td><td className="num">{n1(r.S_GA)}</td><td className="num">{n1(r.S_hibrida)}</td><td className="num">{r.perbaikan_relatif == null ? "—" : pct(r.perbaikan_relatif, 1)}</td></tr>)}</tbody></table>
          </div>
        </section>
      </div>

      <section className="card">
        <div className="card-head"><h2>Uji statistik C vs pembanding</h2><p>Mann-Whitney per instance, koreksi Holm, ukuran efek Vargha-Delaney A12</p></div>
        {runsN < 10 && <div className="note warn" style={{ marginBottom: 12 }}>Hanya {runsN} run per skenario: uji statistik belum bermakna. Jalankan <code>--mode menengah</code> atau <code>penuh</code> (≥10, idealnya 30 run).</div>}
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>Pembanding</th><th className="num">Median F (C)</th><th className="num">Median F (pembanding)</th><th className="num">p mentah</th><th className="num">p Holm</th><th className="num">A12</th><th>Kesimpulan</th></tr></thead>
            <tbody>{statsRows.map((r) => (
              <tr key={r.pembanding}>
                <td><span className="swatch" style={{ background: SCN_COLOR[r.pembanding] }} /><b>{r.pembanding}</b> <span className="muted">{SCN_LABEL[r.pembanding]}</span></td>
                <td className="num">{n0(r.median_C)}</td><td className="num">{n0(r.median_pembanding)}</td>
                <td className="num">{pv(r.p_mentah)}</td><td className="num">{pv(r.p_Holm)}</td><td className="num">{n2(r.A12_C_lebih_baik)}</td><td>{verdict(r)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <p className="faint" style={{ fontSize: 12.5, margin: "8px 0 0" }}>
          Uji memakai F = W·H + S, jadi run yang tidak feasible ikut terhitung (dengan penalti sangat besar). A12 &gt; 0,5 berarti C cenderung mendapat F lebih kecil (lebih baik).
          Kesimpulan lintas instance bersifat deskriptif.
        </p>
      </section>

      <section className="card">
        <div className="card-head"><h2>Semua instance sekaligus</h2><p>S rata-rata (run feasible); sel tebal = terbaik per baris</p></div>
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>Instance</th>{scnCodes.map((c) => <th key={c} className="num" style={{ color: SCN_COLOR[c] }}>{c}</th>)}</tr></thead>
            <tbody>{instNames.map((n) => {
              const vals = scnCodes.map((c) => cell(n, c));
              const min = Math.min(...vals.map((v) => (v && v.feas_rate === 1 && v.S_mean != null ? v.S_mean : Infinity)));
              return (
                <tr key={n} className={n === instName ? "hl" : ""}>
                  <td><button className="chip" onClick={() => setInstName(n)} style={{ border: 0, padding: 0, background: "none", fontWeight: 600, color: "var(--ink)" }}>{n}</button></td>
                  {vals.map((v, i) => {
                    if (!v || v.feas_rate === 0) return <td key={i} className="num faint" title="tidak feasible di semua run">✕</td>;
                    const isBest = v.feas_rate === 1 && v.S_mean === min;
                    return <td key={i} className="num" style={{ fontWeight: isBest ? 700 : 400, color: isBest ? "var(--good)" : "var(--ink)" }} title={`feasible ${pct(v.feas_rate)}`}>{n0(v.S_mean)}{v.feas_rate < 1 ? <sup style={{ color: "var(--warn)" }}>*</sup> : null}</td>;
                  })}
                </tr>
              );
            })}</tbody>
          </table>
        </div>
        <p className="faint" style={{ fontSize: 12.5, margin: "8px 0 0" }}>✕ = tidak ada run feasible · * = hanya sebagian run feasible (rata-rata hanya dari yang feasible).</p>
      </section>
    </div>
  );
}
