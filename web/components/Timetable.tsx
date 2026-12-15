"use client";
import { useMemo } from "react";
import type { Instance } from "@/lib/types";
import { evaluate } from "@/lib/schedule";
import { courseBg, courseBorder } from "@/lib/colors";
import { useData } from "@/lib/data";

export type Filter = { kind: "all" | "curriculum" | "lecturer" | "room" | "course"; value: string };

/** Apakah kuliah (course c, ruang r) lolos filter? */
export function passes(inst: Instance, f: Filter, c: number, r: number) {
  if (f.kind === "all" || f.value === "") return true;
  const course = inst.courses[c];
  if (f.kind === "curriculum") return course.curricula.includes(Number(f.value));
  if (f.kind === "lecturer") return course.lecturerId === f.value;
  if (f.kind === "room") return r === Number(f.value);
  if (f.kind === "course") return c === Number(f.value);
  return true;
}

export default function Timetable({
  inst, per, room, filter, compareTo, compact = false,
}: {
  inst: Instance; per: number[]; room: number[]; filter: Filter; compareTo?: { per: number[]; room: number[] }; compact?: boolean;
}) {
  const { dark } = useData();
  const ev = useMemo(() => evaluate(inst, per, room), [inst, per, room]);
  const { days, slotsPerDay: spd, lectureCourse: lc } = inst;

  // pengelompokan kuliah per periode
  const byPeriod = useMemo(() => {
    const m: number[][] = Array.from({ length: inst.periods }, () => []);
    per.forEach((p, l) => m[p].push(l));
    m.forEach((arr) => arr.sort((a, b) => room[a] - room[b] || lc[a] - lc[b]));
    return m;
  }, [per, room, inst.periods, lc]);

  // kuliah yang berpindah (untuk mode bandingkan): sebuah kuliah dianggap berpindah bila (periode, ruang)-nya berbeda
  // pada indeks kuliah yang sama; indeks kuliah satu course saling tertukar sehingga dipetakan per course sebagai multiset.
  const moved = useMemo(() => {
    const set = new Set<number>();
    if (!compareTo) return set;
    for (let c = 0; c < inst.courses.length; c++) {
      const idxs = lc.map((x, l) => (x === c ? l : -1)).filter((l) => l >= 0);
      const pool = idxs.map((l) => `${compareTo.per[l]}|${compareTo.room[l]}`);
      for (const l of idxs) {
        const key = `${per[l]}|${room[l]}`;
        const at = pool.indexOf(key);
        if (at >= 0) pool.splice(at, 1); else set.add(l);
      }
    }
    return set;
  }, [compareTo, per, room, inst.courses.length, lc]);

  return (
    <div className="tt" style={{ ["--days" as string]: days, fontSize: compact ? 11 : 12 }}>
      <div className="th t">Waktu</div>
      {inst.dayNames.map((d) => <div className="th" key={d}>{d}</div>)}
      {Array.from({ length: spd }).map((_, s) => (
        <Row key={s} s={s} />
      ))}
    </div>
  );

  function Row({ s }: { s: number }) {
    return (
      <>
        <div className="tl"><b>Slot {s + 1}</b>{inst.slotTimes[s]}</div>
        {Array.from({ length: days }).map((_, d) => {
          const p = d * spd + s;
          const ls = byPeriod[p];
          const shownCourses = ls.map((l) => lc[l]);
          void shownCourses;
          return (
            <div className={`cell${filter.kind === "course" && filter.value !== "" && inst.courses[Number(filter.value)].unavailable.includes(p) ? " unav" : ""}`} key={d}>
              {ls.map((l) => {
                const c = lc[l], course = inst.courses[c], fl = ev.flags[l];
                const dim = !passes(inst, filter, c, room[l]);
                const hard = fl.h1 || fl.h2 || fl.h3 || fl.h4;
                const tags: { t: string; cls: string; title: string }[] = [];
                if (fl.h1) tags.push({ t: "H1", cls: "h", title: "Dua kuliah course yang sama di periode yang sama" });
                if (fl.h2) tags.push({ t: "H2", cls: "h", title: "Ruang dipakai lebih dari satu kuliah" });
                if (fl.h3) tags.push({ t: "H3", cls: "h", title: "Bentrok kurikulum/dosen" });
                if (fl.h4) tags.push({ t: "H4", cls: "h", title: "Course tidak tersedia di periode ini" });
                if (fl.capOver > 0) tags.push({ t: "S1", cls: "s", title: `Ruang kurang ${fl.capOver} kursi` });
                if (fl.iso) tags.push({ t: "S3", cls: "s", title: "Kuliah terisolasi dalam kurikulum" });
                return (
                  <div key={l} className={`lec${dim ? " dim" : ""}${hard ? " bad" : moved.has(l) ? " moved" : ""}`}
                    title={`${course.id} · ${course.title}\n${course.lecturer}\nRuang ${inst.rooms[room[l]].id} (kapasitas ${inst.rooms[room[l]].capacity}) · ${course.students} mhs`}
                    style={{ background: courseBg(c, dark), borderColor: courseBorder(c, dark) }}>
                    <b>{course.id}</b>
                    <span>{inst.rooms[room[l]].id} · {course.students}/{inst.rooms[room[l]].capacity}</span>
                    {tags.length > 0 && (
                      <span className="tags">{tags.slice(0, 3).map((t) => <i key={t.t} className={`tag ${t.cls}`} title={t.title} style={{ fontStyle: "normal" }}>{t.t}</i>)}</span>
                    )}
                  </div>
                );
              })}
            </div>
          );
        })}
      </>
    );
  }
}
