export const SCN_COLOR: Record<string, string> = {
  A: "#8a8984", B1: "#BA7517", B2: "#E0961F", C: "#185FA5", C1: "#5B9BD5", C2: "#1D9E75", C3: "#B03A6A", D1: "#7F77DD", D2: "#534AB7",
};
export const SCN_LABEL: Record<string, string> = {
  A: "GA saja", B1: "SA (acak)", B2: "SA (greedy)", C: "Hibrida 40/60 · k=3 beragam",
  C1: "Hibrida k=1", C2: "Hibrida k=3 biasa", C3: "Hibrida SA-infeasible", D1: "Hibrida 20/80", D2: "Hibrida 60/40",
};
export const CHAIN_COLOR = ["#185FA5", "#1D9E75", "#B03A6A", "#BA7517"];
/** warna course: hue emas-sudut supaya tetangga beda jelas */
export function courseHue(i: number) { return (i * 137.508 + 18) % 360; }
export function courseBg(i: number, dark: boolean) {
  return dark ? `hsl(${courseHue(i)} 38% 24%)` : `hsl(${courseHue(i)} 62% 88%)`;
}
export function courseBorder(i: number, dark: boolean) {
  return dark ? `hsl(${courseHue(i)} 50% 52%)` : `hsl(${courseHue(i)} 48% 52%)`;
}
