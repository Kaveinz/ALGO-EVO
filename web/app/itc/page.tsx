"use client";
import { useData } from "@/lib/data";
import { SCN_COLOR } from "@/lib/colors";
import { n0, n1, pct } from "@/lib/format";

export default function ItcPage() {
  const { itc, manifest } = useData();
  if (!itc || !manifest) return <p className="muted">Memuat data…</p>;
  const best = Object.entries(itc.bestKnown).filter(([k]) => !k.startsWith("_"));
  const instNames = [...new Set(itc.summary.map((r) => r.instance))];
  return (
    <div className="stack">
      <div className="page-head">
        <div className="eyebrow">Validasi akhir</div>
        <h1>Benchmark ITC-2007</h1>
        <p>
          Eksperimen utama memakai data dummy. ITC-2007 (track 3, CB-CTT) dipakai sebagai validasi terpisah: hasil dibandingkan dengan
          solusi terbaik yang diketahui di literatur (selisih = gap). Skor akhir tetap perlu diverifikasi dengan validator resmi ITC-2007.
        </p>
      </div>

      {itc.available && itc.isToy && (
        <div className="note warn">
          Yang tampil di bawah adalah instance contoh <b>toy</b> (bukan benchmark resmi) untuk mengecek alur. Untuk comp01–comp21, taruh file <code>.ctt</code> di satu folder lalu jalankan{" "}
          <code>python export_web.py --itc-dir folder_itc</code>.
        </div>
      )}
      {!itc.available && <div className="note warn">Belum ada instance ITC yang dijalankan. Jalankan <code>python export_web.py --itc-dir folder_itc</code> setelah mengunduh file <code>.ctt</code>.</div>}

      {itc.available && (
        <section className="card">
          <div className="card-head"><h2>Hasil per instance</h2><p>{itc.runs} run · c = {n0(itc.budgetC)}</p></div>
          {instNames.map((n) => (
            <div key={n} style={{ marginBottom: 14 }}>
              <h3 style={{ margin: "0 0 6px" }}>{n}{itc.instances.find((i) => i.instance === n) && <span className="faint" style={{ fontWeight: 400 }}> · {itc.instances.find((i) => i.instance === n)!.lectures} kuliah · {itc.instances.find((i) => i.instance === n)!.rooms} ruang · {itc.instances.find((i) => i.instance === n)!.periods} periode</span>}</h3>
              <div className="tbl-wrap">
                <table className="tbl">
                  <thead><tr><th>Skenario</th><th className="num">Feasible</th><th className="num">S terbaik</th><th className="num">S rata-rata</th><th className="num">Terbaik diketahui</th><th className="num">Gap</th></tr></thead>
                  <tbody>{itc.summary.filter((r) => r.instance === n).map((r) => (
                    <tr key={r.scenario}><td><span className="swatch" style={{ background: SCN_COLOR[r.scenario] }} /><b>{r.scenario}</b></td>
                      <td className="num">{pct(r.feas_rate)}</td><td className="num">{n0(r.S_best)}</td><td className="num">{n1(r.S_mean)}</td>
                      <td className="num">{r.best_known != null ? n0(r.best_known) : "—"}</td><td className="num">{r.gap_S_best != null ? n0(r.gap_S_best) : "—"}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </div>
          ))}
        </section>
      )}

      <section className="card">
        <div className="card-head"><h2>Solusi terbaik yang diketahui</h2><p>acuan Hao &amp; Benlic (2011), dari <code>itc_best_known.json</code></p></div>
        {best.length ? (
          <div className="tbl-wrap"><table className="tbl">
            <thead><tr><th>Instance</th><th className="num">Best UB (S)</th></tr></thead>
            <tbody>{best.map(([k, v]) => <tr key={k}><td>{k}</td><td className="num">{n0(v)}</td></tr>)}</tbody>
          </table></div>
        ) : <p className="muted">Berkas tidak ditemukan.</p>}
        <p className="faint" style={{ fontSize: 12.5, margin: "8px 0 0" }}>Angka ini bisa diperbarui di <code>itc_best_known.json</code>; periksa kembali dengan sumber aslinya sebelum dikutip di laporan.</p>
      </section>
    </div>
  );
}
