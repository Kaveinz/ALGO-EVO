export const pct = (v: number | null | undefined, d = 0) => (v == null ? "—" : `${(v * 100).toFixed(d)}%`);
export const n0 = (v: number | null | undefined) => (v == null ? "—" : Math.round(v).toLocaleString("id-ID"));
export const n1 = (v: number | null | undefined) => (v == null ? "—" : v.toLocaleString("id-ID", { maximumFractionDigits: 1, minimumFractionDigits: 1 }));
export const n2 = (v: number | null | undefined) => (v == null ? "—" : v.toLocaleString("id-ID", { maximumFractionDigits: 2, minimumFractionDigits: 2 }));
export const pv = (p: number | null | undefined) => (p == null ? "—" : p < 0.001 ? "<0,001" : p.toLocaleString("id-ID", { maximumFractionDigits: 3, minimumFractionDigits: 3 }));
export const secs = (v: number | null | undefined) => (v == null ? "—" : v < 1 ? `${(v * 1000).toFixed(0)} ms` : `${v.toFixed(1)} s`);
