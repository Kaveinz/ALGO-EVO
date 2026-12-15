"use client";
import { useMemo, useState } from "react";
import { useData } from "@/lib/data";
import Timetable, { type Filter } from "@/components/Timetable";
import CompBars from "@/components/CompBars";
import { SCN_COLOR, SCN_LABEL, courseBg, courseBorder } from "@/lib/colors";
import { compEqual, evaluate } from "@/lib/schedule";
import type { Comp } from "@/lib/types";

type View = "satu" | "bandingkan";

export default function JadwalPage() {
  const { inst, manifest, dark } = useData();
  const [view, setView] = useState<View>("bandingkan");
  const [scn, setScn] = useState("C");
  const [fKind, setFKind] = useState<Filter["kind"]>("all");
  const [fVal, setFVal] = useState("");

  const filter: Filter = { kind: fKind, value: fVal };
  const lecturers = useMemo(() => {
    if (!inst) return [];
    const m = new Map<string, string>();
    inst.courses.forEach((c) => m.set(c.lecturerId, c.lecturer));
    return [...m.entries()];
  }, [inst]);

  if (!inst || !manifest) return <p className="muted">Memuat data…</p>;

  const scnCodes = manifest.scenarios.map((s) => s.code);
  const sol = inst.solutions[scn] ?? inst.solutions[scnCodes[0]];
  const ga = inst.replay?.snapshots.filter((s) => s.phase === "GA").at(-1);
  const hyb = inst.solutions["C"];
  const canCompare = !!ga && !!hyb;
  const fromChain = inst.replay?.chains.find((c) => c.bestS === inst.replay!.finalS);

  const options: [Filter["kind"], string][] = [["all", "Semua"], ["curriculum", "Kurikulum"], ["lecturer", "Dosen"], ["room", "Ruang"], ["course", "Course"]];
  const valueOptions = (): [string, string][] => {
    if (fKind === "curriculum") return inst.curricula.map((q) => [String(q.idx), q.title]);
    if (fKind === "lecturer") return lecturers.map(([id, n]) => [id, n]);
    if (fKind === "room") return inst.rooms.map((r) => [String(r.idx), `${r.id} (${r.capacity} kursi)`]);
    if (fKind === "course") return inst.courses.map((c) => [String(c.idx), `${c.id} · ${c.title}`]);
    return [];
  };

  return (
    <div className="stack">
      <div className="page-head">
        <div className="eyebrow">Jadwal · {inst.name}</div>
        <h1>Jadwal hasil algoritma</h1>
        <p>
          Setiap kotak adalah satu kuliah (kode course, ruang, jumlah mahasiswa / kapasitas ruang). Tanda <b>H</b> merah menandai pelanggaran keras,
          tanda <b>S</b> oranye menandai pelanggaran lunak. Filter menyorot satu kurikulum, dosen, ruang, atau course.
        </p>
      </div>

      <div className="card">
        <div className="row">
          <div className="seg" role="group" aria-label="Mode tampilan">
            <button className={view === "bandingkan" ? "on" : ""} onClick={() => setView("bandingkan")} disabled={!canCompare}>GA vs hibrida</button>
            <button className={view === "satu" ? "on" : ""} onClick={() => setView("satu")}>Satu jadwal</button>
          </div>
          {view === "satu" && (
            <label className="sel"><span>Skenario</span>
              <select value={scn} onChange={(e) => setScn(e.target.value)}>
                {scnCodes.map((c) => <option key={c} value={c}>{c} — {SCN_LABEL[c] ?? c}</option>)}
                {inst.reference && <option value="__ref">Jadwal acuan tersembunyi</option>}
              </select>
            </label>
          )}
          <span className="spacer" />
          <label className="sel"><span>Sorot</span>
            <select value={fKind} onChange={(e) => { setFKind(e.target.value as Filter["kind"]); setFVal(""); }}>
              {options.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          </label>
          {fKind !== "all" && (
            <select value={fVal} onChange={(e) => setFVal(e.target.value)} aria-label="Nilai filter">
              <option value="">— pilih —</option>
              {valueOptions().map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          )}
        </div>
      </div>

      {view === "bandingkan" && canCompare ? (
        <>
          <div className="note">
            Kiri: jadwal terbaik di <b>akhir fase GA</b> (eval {ga!.evals.toLocaleString("id-ID")}). Kanan: hasil akhir <b>hibrida</b> setelah tiga rantai SA.
            Kuliah yang bergeser ditandai garis biru di kanan. Run yang ditampilkan: run #{inst.replay!.run} (terbaik dari {manifest.runs} run skenario C).
          </div>
          <div className="grid2">
            <Panel title="Akhir fase GA" badge={<span className="badge neutral">H={ga!.H} · S={ga!.S}</span>} inst={inst} per={ga!.per} room={ga!.room} filter={filter} pyComp={ga!.comp} />
            <Panel title="Hasil akhir hibrida (C)" badge={<span className="badge good">H={hyb.H} · S={hyb.S}</span>} inst={inst} per={hyb.per} room={hyb.room} filter={filter} compareTo={{ per: ga!.per, room: ga!.room }} prev={ga!.comp} pyComp={hyb.comp} />
          </div>
          <div className="card"><div className="card-head"><h2>Peningkatan oleh SA</h2><p>S turun {ga!.S - hyb.S} poin ({ga!.S ? (((ga!.S - hyb.S) / ga!.S) * 100).toFixed(0) : 0}%) dibanding jadwal terbaik GA</p></div>
            <p className="muted" style={{ margin: 0 }}>Panah ▼ pada kotak komponen menunjukkan penurunan penalti dibanding akhir fase GA.
              {fromChain ? ` Hasil akhir berasal dari rantai SA ${fromChain.index}, yang berangkat dari elite ${fromChain.index} (S awal ${fromChain.startS}), bukan otomatis dari jadwal terbaik GA; itu sebabnya banyak kuliah yang bergeser.` : ""}</p>
          </div>
        </>
      ) : (
        <Single inst={inst} scn={scn} sol={scn === "__ref" ? null : sol} filter={filter} />
      )}

      <section className="card">
        <div className="card-head"><h2>Daftar course</h2><p>{inst.courses.length} course · warna sama dengan di grid</p></div>
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>Course</th><th>Dosen</th><th className="num">Kuliah</th><th className="num">Mhs</th><th className="num">Hari min.</th><th>Kurikulum</th></tr></thead>
            <tbody>{inst.courses.map((c) => (
              <tr key={c.idx}>
                <td><span className="swatch" style={{ background: courseBg(c.idx, dark), border: `1px solid ${courseBorder(c.idx, dark)}` }} /><b>{c.id}</b> {c.title}</td>
                <td>{c.lecturer}</td><td className="num">{c.lectures}</td><td className="num">{c.students}</td><td className="num">{c.minDays}</td>
                <td>{c.curricula.map((q) => inst.curricula[q].id).join(", ")}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function Single({ inst, scn, sol, filter }: { inst: NonNullable<ReturnType<typeof useData>["inst"]>; scn: string; sol: { per: number[]; room: number[]; H: number; S: number; run: number; comp: Comp } | null; filter: Filter }) {
  const ref = inst.reference;
  const per = scn === "__ref" ? ref!.per : sol!.per;
  const room = scn === "__ref" ? ref!.room : sol!.room;
  const title = scn === "__ref" ? "Jadwal acuan tersembunyi (dasar pembangkit data)" : `${scn} — ${SCN_LABEL[scn] ?? scn}`;
  const ev = useMemo(() => evaluate(inst, per, room), [inst, per, room]);
  const badge = (
    <>
      <span className="badge" style={{ background: "var(--surface-2)", color: "var(--ink-2)" }}>
        <i style={{ width: 8, height: 8, borderRadius: 4, background: SCN_COLOR[scn] ?? "var(--ink-3)" }} />{scn === "__ref" ? "acuan" : `run #${sol!.run}`}
      </span>{" "}
      <span className={`badge ${ev.H === 0 ? "good" : "bad"}`}>H={ev.H} · S={ev.S}</span>
    </>
  );
  return <Panel title={title} badge={badge} inst={inst} per={per} room={room} filter={filter} full pyComp={sol?.comp} />;
}

function Panel({ title, badge, inst, per, room, filter, compareTo, prev, full, pyComp }: {
  title: string; badge: React.ReactNode; inst: NonNullable<ReturnType<typeof useData>["inst"]>; per: number[]; room: number[];
  filter: Filter; compareTo?: { per: number[]; room: number[] }; prev?: Comp; full?: boolean; pyComp?: Comp;
}) {
  const ev = useMemo(() => evaluate(inst, per, room), [inst, per, room]);
  return (
    <section className="card">
      <div className="card-head"><h2>{title}</h2><div>{badge}</div></div>
      <Timetable inst={inst} per={per} room={room} filter={filter} compareTo={compareTo} compact={!full} />
      <div style={{ height: 14 }} />
      <CompBars comp={ev.comp} prev={prev} />
      <p className="faint" style={{ fontSize: 12, margin: "10px 0 0" }}>
        Nilai dihitung ulang di browser dari jadwal ini.{" "}
        {pyComp ? (compEqual(pyComp, ev.comp) ? <span style={{ color: "var(--good)" }}>Cocok dengan angka dari Python ✓</span> : <span style={{ color: "var(--bad)" }}>Berbeda dari angka Python — periksa data.</span>) : null}
      </p>
    </section>
  );
}
