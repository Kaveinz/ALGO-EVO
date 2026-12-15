"use client";
import { Fragment } from "react";
import Link from "next/link";
import { useData } from "@/lib/data";
import { SCN_COLOR } from "@/lib/colors";
import { n0, pct } from "@/lib/format";

const HARD = [
  ["H1", "Kuliah satu course di periode berbeda", "dua sesi course yang sama tidak boleh sejam"],
  ["H2", "Satu ruang, satu kuliah per periode", "tidak boleh ada dua kuliah di ruang & waktu yang sama"],
  ["H3", "Tanpa bentrok kurikulum atau dosen", "course sekurikulum / satu dosen tidak boleh bersamaan"],
  ["H4", "Ketersediaan", "course tidak dijadwalkan di periode yang dilarang"],
];
const SOFT = [
  ["S1", "Kapasitas ruang", "1 poin per mahasiswa yang melebihi kapasitas"],
  ["S2", "Hari kerja minimum", "5 poin per hari kurang dari minimum course"],
  ["S3", "Kekompakan kurikulum", "2 poin per kuliah terisolasi (tak ada tetangga slot)"],
  ["S4", "Stabilitas ruang", "1 poin per ruang tambahan yang dipakai satu course"],
];

export default function Home() {
  const { manifest, stats } = useData();
  if (!manifest || !stats) return <p className="muted">Memuat data…</p>;
  const names = manifest.instances.map((i) => i.name);
  const get = (n: string, s: string) => stats.summary.find((r) => r.instance === n && r.scenario === s);
  const feasCount = (s: string) => names.filter((n) => (get(n, s)?.feas_rate ?? 0) >= 1).length;
  const feasRate = (s: string) => stats.summary.filter((r) => r.scenario === s).reduce((a, r) => a + r.feas_rate, 0) / names.length;
  const hasA = manifest.scenarios.some((s) => s.code === "A");
  const saBeatsC = names.filter((n) => { const b = get(n, "B1"), c = get(n, "C"); return b && c && b.feas_rate === 1 && c.feas_rate === 1 && (b.S_mean ?? Infinity) < (c.S_mean ?? Infinity); }).length;
  const betterC = names.filter((n) => { const a = get(n, "A"), c = get(n, "C"); return a && c && c.feas_rate > 0 && (a.feas_rate === 0 || (c.S_mean ?? Infinity) < (a.S_mean ?? Infinity)); }).length;

  return (
    <div className="stack">
      <div className="page-head">
        <div className="eyebrow">Proyek akhir Algoritma Evolusi · Kelompok 5</div>
        <h1>Hibrida Genetic Algorithm dan Simulated Annealing untuk penjadwalan kuliah</h1>
        <p>
          Curriculum-Based Course Timetabling (CB-CTT) menempatkan setiap sesi kuliah ke pasangan <i>periode × ruang</i> tanpa melanggar
          batasan keras, sambil meminimalkan pelanggaran batasan lunak. Situs ini menampilkan jadwal yang dihasilkan, proses algoritmanya
          langkah demi langkah, dan perbandingan dengan GA saja atau SA saja pada anggaran evaluasi yang sama.
        </p>
      </div>

      <div className="kpis">
        <div className="kpi"><b>{manifest.instances.length}</b><span>instance data dummy (3 ukuran × 3 utilisasi)</span></div>
        <div className="kpi"><b>{manifest.scenarios.length}</b><span>skenario pengujian (A, B, C, D)</span></div>
        <div className="kpi"><b>{manifest.runs}</b><span>run per skenario per instance</span></div>
        <div className="kpi"><b>c = {n0(manifest.c)}</b><span>anggaran = c × |L| evaluasi</span></div>
        {hasA && <div className="kpi"><b>{pct(feasRate("C"))} vs {pct(feasRate("A"))}</b><span>rata-rata run feasible: hibrida (C) vs GA saja (A)</span></div>}
      </div>

      <section className="card">
        <div className="card-head"><h2>Cara kerja hibrida (skenario C)</h2><p>External hybrid sekuensial</p></div>
        <div className="flow">
          <div className="st"><span className="n">1 · Fase GA (40%)</span><b>Jelajah global</b><span>Populasi 50, turnamen 3, crossover per course, mutasi, repair ringan. Tujuan: menemukan jadwal feasible.</span></div>
          <div className="st"><span className="n">2 · Serah-terima</span><b>3 elite beragam</b><span>Elite terbaik + dua berikutnya yang berjarak Hamming ≥ 10% dari |L|.</span></div>
          <div className="st"><span className="n">3 · Kalibrasi</span><b>Suhu awal T₀</b><span>100 gerakan acak dari tiap elite → rata-rata ΔS &gt; 0 jadi T₀. Biayanya dihitung dari anggaran SA.</span></div>
          <div className="st"><span className="n">4 · Fase SA (60%)</span><b>Perbaikan lokal</b><span>Satu rantai SA per elite (gerakan pindah/tukar), pendinginan geometrik sadar anggaran. Hasil terbaik dari ketiganya.</span></div>
        </div>
      </section>

      <div className="grid2">
        <section className="card">
          <div className="card-head"><h2>Batasan keras (H)</h2><p>wajib 0 agar jadwal feasible</p></div>
          <dl className="def">{HARD.map(([k, t, d]) => (<Fragment key={k}><dt>{k}</dt><dd><b style={{ color: "var(--ink)", fontWeight: 600 }}>{t}</b> — {d}</dd></Fragment>))}</dl>
        </section>
        <section className="card">
          <div className="card-head"><h2>Batasan lunak (S)</h2><p>diminimalkan</p></div>
          <dl className="def">{SOFT.map(([k, t, d]) => (<Fragment key={k}><dt>{k}</dt><dd><b style={{ color: "var(--ink)", fontWeight: 600 }}>{t}</b> — {d}</dd></Fragment>))}</dl>
        </section>
      </div>
      <div className="note">
        Fungsi tujuan: <code>F(x) = W·H(x) + S(x)</code> dengan <code>W = S<sub>max</sub> + 1</code>, sehingga satu pelanggaran keras selalu lebih buruk daripada
        solusi feasible mana pun.
      </div>

      {hasA && (
        <section className="card">
          <div className="card-head"><h2>Sekilas hasil</h2><p>dari {manifest.instances.length} instance · {manifest.runs} run per skenario</p></div>
          <p className="muted" style={{ margin: 0 }}>
            Run feasible di semua run: hibrida (C) pada <b>{feasCount("C")}</b> instance, GA saja (A) pada <b>{feasCount("A")}</b> instance, SA acak (B1) pada <b>{feasCount("B1")}</b> instance.
            Pada <b>{betterC}</b> dari {names.length} instance, C lebih baik daripada A (feasible saat A tidak, atau S rata-rata lebih kecil).
            Sebaliknya, SA acak (B1) punya S rata-rata lebih kecil daripada C pada <b>{saBeatsC}</b> dari {names.length} instance, jadi keunggulan hibrida bergantung pada pembanding dan kondisi anggaran.
            Rincian per instance, uji statistik, dan kapan hibrida tidak unggul ada di halaman <Link href="/perbandingan/">Perbandingan</Link>.
          </p>
        </section>
      )}

      <section className="card">
        <div className="card-head"><h2>Instance yang dipakai</h2><p>dibangkitkan dari jadwal feasible tersembunyi, sehingga solusi feasible dijamin ada</p></div>
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>Instance</th><th className="num">Course</th><th className="num">Kuliah |L|</th><th className="num">Ruang</th><th className="num">Periode</th><th className="num">Kurikulum</th><th className="num">Utilisasi</th><th className="num">Anggaran B</th></tr></thead>
            <tbody>{manifest.instances.map((i) => (
              <tr key={i.name}><td><b>{i.name}</b></td><td className="num">{i.courses}</td><td className="num">{i.lectures}</td><td className="num">{i.rooms}</td><td className="num">{i.periods}</td><td className="num">{i.curricula}</td><td className="num">{pct(i.utilization)}</td><td className="num">{n0(i.budget)}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </section>

      <div className="grid3">
        {[
          ["/jadwal/", "Jadwal", "Grid hari × slot, filter per kurikulum/dosen/ruang, dan perbandingan hasil GA vs hasil akhir hibrida."],
          ["/replay/", "Replay algoritma", "Putar proses GA → serah-terima elite → tiga rantai SA lengkap dengan kurva dan suhu."],
          ["/perbandingan/", "Perbandingan", "Boxplot, konvergensi, uji statistik (Holm, A12), dan ablasi semua skenario."],
        ].map(([h, t, d]) => (
          <Link key={h} href={h} className="card" style={{ textDecoration: "none", color: "inherit", display: "block", marginTop: 0 }}>
            <h3 style={{ color: "var(--accent)" }}>{t} →</h3><p className="muted" style={{ margin: "6px 0 0", fontSize: 14 }}>{d}</p>
          </Link>
        ))}
      </div>
      <p className="faint" style={{ fontSize: 13 }}>
        <span className="legend"><span className="k"><span className="sw" style={{ background: SCN_COLOR.A }} />A GA</span><span className="k"><span className="sw" style={{ background: SCN_COLOR.B1 }} />B SA</span><span className="k"><span className="sw" style={{ background: SCN_COLOR.C }} />C hibrida</span><span className="k"><span className="sw" style={{ background: SCN_COLOR.D1 }} />D sensitivitas anggaran</span></span>
      </p>
    </div>
  );
}