import type { Comp } from "@/lib/types";
const LABEL: Record<keyof Comp, string> = {
  H1: "H1 · course sama, periode sama", H2: "H2 · ruang ganda", H3: "H3 · bentrok kurikulum/dosen", H4: "H4 · ketersediaan",
  S1: "S1 · kapasitas ruang", S2: "S2 · hari minimum", S3: "S3 · kekompakan", S4: "S4 · stabilitas ruang",
};
export default function CompBars({ comp, prev }: { comp: Comp; prev?: Comp }) {
  return (
    <div className="compbars">
      {(Object.keys(LABEL) as (keyof Comp)[]).map((k) => {
        const v = comp[k], isH = k.startsWith("H");
        const d = prev ? v - prev[k] : 0;
        return (
          <div key={k} className={`cb${isH && v > 0 ? " h" : ""}${v === 0 ? " zero" : ""}`}>
            <b>{v}{prev && d !== 0 && <small style={{ fontSize: 11, marginLeft: 6, color: d < 0 ? "var(--good)" : "var(--bad)" }}>{d < 0 ? "▼" : "▲"}{Math.abs(d)}</small>}</b>
            <span>{LABEL[k]}</span>
          </div>
        );
      })}
    </div>
  );
}
