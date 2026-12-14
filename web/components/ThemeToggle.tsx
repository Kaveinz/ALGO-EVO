"use client";
import { useEffect, useState } from "react";

type Mode = "system" | "light" | "dark";
function apply(mode: Mode) {
  const el = document.documentElement;
  const dark = mode === "dark" || (mode === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  el.dataset.theme = mode;
  el.dataset.resolved = dark ? "dark" : "light";
}
export default function ThemeToggle() {
  const [mode, setMode] = useState<Mode>("system");
  useEffect(() => {
    let m: Mode = "system";
    try { m = (localStorage.getItem("theme") as Mode) || "system"; } catch {}
    setMode(m); apply(m);
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const h = () => { try { if ((localStorage.getItem("theme") || "system") === "system") apply("system"); } catch { apply("system"); } };
    mq.addEventListener("change", h);
    return () => mq.removeEventListener("change", h);
  }, []);
  const pick = (m: Mode) => { setMode(m); try { localStorage.setItem("theme", m); } catch {} apply(m); };
  const items: [Mode, string][] = [["light", "Terang"], ["dark", "Gelap"], ["system", "Otomatis"]];
  return (
    <div className="seg" role="group" aria-label="Tema tampilan">
      {items.map(([m, label]) => (
        <button key={m} className={mode === m ? "on" : ""} onClick={() => pick(m)} aria-pressed={mode === m}>{label}</button>
      ))}
    </div>
  );
}
