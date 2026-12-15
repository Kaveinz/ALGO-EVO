import type { Comp, Instance } from "./types";

export type LecFlag = { h1: boolean; h2: boolean; h3: boolean; h4: boolean; capOver: number; iso: boolean };
export type Evaluation = { comp: Comp; H: number; S: number; flags: LecFlag[]; courseDays: number[]; courseRooms: number[] };

/**
 * Hitung ulang H1–H4 dan S1–S4 di browser (spek ITC-2007, sama dengan State._build di Python).
 * Dipakai untuk menandai pelanggaran di sel jadwal dan sebagai cek silang dengan angka dari Python.
 */
export function evaluate(inst: Instance, per: number[], room: number[]): Evaluation {
  const { courses, lectureCourse: lc, slotsPerDay: spd, days: D, periods: P, rooms, curricula } = inst;
  const C = courses.length, L = lc.length, R = rooms.length;
  const cc = Array.from({ length: C }, () => new Array(P).fill(0));
  const rc = new Array(P * R).fill(0);
  for (let l = 0; l < L; l++) { cc[lc[l]][per[l]]++; rc[per[l] * R + room[l]]++; }
  // konflik course: sekurikulum ATAU dosen sama (pasangan dihitung sekali)
  const conf = Array.from({ length: C }, () => new Array(C).fill(false));
  for (let a = 0; a < C; a++) for (let b = a + 1; b < C; b++)
    if (courses[a].lecturerId === courses[b].lecturerId) conf[a][b] = conf[b][a] = true;
  for (const q of curricula) for (const a of q.courses) for (const b of q.courses) if (a !== b) conf[a][b] = true;
  const unav = courses.map((c) => { const s = new Set(c.unavailable); return s; });

  let h1 = 0, h2 = 0, h3 = 0, h4 = 0;
  for (let c = 0; c < C; c++) for (let p = 0; p < P; p++) h1 += (cc[c][p] * (cc[c][p] - 1)) / 2;
  for (const n of rc) h2 += (n * (n - 1)) / 2;
  for (let c = 0; c < C; c++) for (let d = c + 1; d < C; d++) if (conf[c][d]) for (let p = 0; p < P; p++) h3 += cc[c][p] * cc[d][p];
  for (let l = 0; l < L; l++) if (unav[lc[l]].has(per[l])) h4++;

  let s1 = 0;
  const flags: LecFlag[] = [];
  for (let l = 0; l < L; l++) {
    const c = lc[l], p = per[l], r = room[l];
    const over = Math.max(0, courses[c].students - rooms[r].capacity);
    s1 += over;
    let h3f = false;
    for (let d = 0; d < C; d++) if (d !== c && conf[c][d] && cc[d][p] > 0) { h3f = true; break; }
    flags.push({ h1: cc[c][p] > 1, h2: rc[p * R + r] > 1, h3: h3f, h4: unav[c].has(p), capOver: over, iso: false });
  }
  // S2 hari minimum, S4 stabilitas ruang
  const courseDays: number[] = [], courseRooms: number[] = [];
  let s2 = 0, s4 = 0;
  for (let c = 0; c < C; c++) {
    const dset = new Set<number>(), rset = new Set<number>();
    for (let l = 0; l < L; l++) if (lc[l] === c) { dset.add(Math.floor(per[l] / spd)); rset.add(room[l]); }
    courseDays.push(dset.size); courseRooms.push(rset.size);
    s2 += 5 * Math.max(0, courses[c].minDays - dset.size);
    s4 += Math.max(0, rset.size - 1);
  }
  // S3 kompaktnya kurikulum: kuliah kurikulum terisolasi (tak ada tetangga slot di hari sama)
  let s3 = 0;
  const isoLec = new Set<number>();
  for (const q of curricula) {
    const qc = new Array(P).fill(0);
    for (const c of q.courses) for (let p = 0; p < P; p++) qc[p] += cc[c][p];
    for (let d = 0; d < D; d++) for (let s = 0; s < spd; s++) {
      const p = d * spd + s;
      if (qc[p] === 0) continue;
      const left = s > 0 ? qc[p - 1] : 0, right = s < spd - 1 ? qc[p + 1] : 0;
      if (left === 0 && right === 0) {
        s3 += 2 * qc[p];
        for (const c of q.courses) for (let l = 0; l < L; l++) if (lc[l] === c && per[l] === p) isoLec.add(l);
      }
    }
  }
  isoLec.forEach((l) => (flags[l].iso = true));
  const comp: Comp = { H1: h1, H2: h2, H3: h3, H4: h4, S1: s1, S2: s2, S3: s3, S4: s4 };
  return { comp, H: h1 + h2 + h3 + h4, S: s1 + s2 + s3 + s4, flags, courseDays, courseRooms };
}

export function compEqual(a: Comp, b: Comp) {
  return (Object.keys(a) as (keyof Comp)[]).every((k) => a[k] === b[k]);
}
