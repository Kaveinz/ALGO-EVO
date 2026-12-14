export type Scenario = {
  code: string; desc: string; kind: "ga" | "sa" | "hybrid";
  split: number | null; k: number | null; diverse: boolean | null; mode: string | null;
};
export type InstMeta = {
  name: string; size: string; util: number; courses: number; rooms: number; lectures: number;
  periods: number; curricula: number; utilization: number; budget: number;
};
export type Manifest = {
  generated: string; generatorVersion: string; mode: string; tightness: string; runs: number; c: number;
  baseSeed: number; elapsedSec: number; scenarios: Scenario[]; params: Record<string, number | null>;
  instances: InstMeta[];
};
export type Course = {
  idx: number; id: string; title: string; program: string; lecturerId: string; lecturer: string;
  lectures: number; students: number; minDays: number; curricula: number[]; unavailable: number[];
};
export type Room = { idx: number; id: string; name: string; capacity: number };
export type Curriculum = { idx: number; id: string; title: string; courses: number[] };
export type Comp = { H1: number; H2: number; H3: number; H4: number; S1: number; S2: number; S3: number; S4: number };
export type Sol = { run: number; H: number; S: number; F: number; per: number[]; room: number[]; comp: Comp };
export type RunRow = { run: number; H: number; S: number; F: number; feasible: boolean; time: number; first_feas_evals: number | null };
export type Curve = { evals: number[]; feasFrac: number[]; Smean: (number | null)[]; Hmean: (number | null)[] };
export type SummaryRow = {
  instance: string; scenario: string; feas_rate: number; S_best: number | null; S_mean: number | null;
  S_std: number | null; F_mean: number; time_mean: number; cpu_mean: number; first_feas_evals: number | null;
  ga_fail_rate: number | null; best_known?: number | null; gap_S_best?: number | null;
};
export type StatRow = {
  instance: string; pembanding: string; median_C: number; median_pembanding: number;
  p_mentah: number; p_Holm: number; A12_C_lebih_baik: number; signifikan: boolean;
};
export type RelRow = { instance: string; S_GA: number | null; S_hibrida: number | null; perbaikan_relatif: number | null };
export type Snapshot = { evals: number; phase: string; H: number; S: number; per: number[]; room: number[]; comp: Comp };
export type Chain = {
  index: number; start: number; end: number; T0: number; alpha: number; K: number; E: number; steps: number;
  startH: number; startS: number; endH: number; endS: number; bestH: number; bestS: number;
  temperature: [number, number][]; per: number[]; room: number[]; comp: Comp;
};
export type Replay = {
  scenario: string; budget: number; gaEnd: number; finalH: number; finalS: number; gaFeasible: boolean;
  popFinal: [number, number, number][]; minDist: number; hamming: number[][]; chains: Chain[];
  snapshots: Snapshot[]; current: [number, number, number, number][]; trace: [number, number | null, number | null][];
  run: number; matchesExperiment: boolean;
};
export type Instance = {
  name: string; days: number; slotsPerDay: number; periods: number; lectures: number; utilization: number;
  W: number; SMax: number; SBounds: { S1: number; S2: number; S3: number; S4: number };
  dayNames: string[]; slotTimes: string[]; courses: Course[]; rooms: Room[]; curricula: Curriculum[];
  lectureCourse: number[]; reference?: { per: number[]; room: number[] }; budget: number;
  solutions: Record<string, Sol>; runs: Record<string, RunRow[]>; curves: Record<string, Curve>;
  summary: SummaryRow[]; stats: StatRow[]; replay?: Replay;
};
export type Stats = { summary: SummaryRow[]; stats: StatRow[]; relImprovement: RelRow[] };
export type Itc = {
  available: boolean; instances: { instance: string; courses: number; lectures: number; rooms: number; periods: number; curricula: number }[];
  summary: SummaryRow[]; stats: StatRow[]; bestKnown: Record<string, number>; note: string; isToy?: boolean; runs?: number; budgetC?: number;
};
