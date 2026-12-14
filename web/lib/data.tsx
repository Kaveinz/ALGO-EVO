"use client";
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Instance, Itc, Manifest, Stats } from "./types";

const cache = new Map<string, Promise<unknown>>();
function load<T>(path: string): Promise<T> {
  if (!cache.has(path)) {
    cache.set(path, fetch(path).then((r) => { if (!r.ok) throw new Error(`${path}: ${r.status}`); return r.json(); }));
  }
  return cache.get(path) as Promise<T>;
}

type Ctx = {
  manifest: Manifest | null; stats: Stats | null; itc: Itc | null;
  instName: string; setInstName: (n: string) => void; inst: Instance | null;
  error: string | null; dark: boolean;
};
const DataCtx = createContext<Ctx>({ manifest: null, stats: null, itc: null, instName: "", setInstName: () => {}, inst: null, error: null, dark: false });
export const useData = () => useContext(DataCtx);

export function DataProvider({ children }: { children: ReactNode }) {
  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [itc, setItc] = useState<Itc | null>(null);
  const [instName, setInstNameState] = useState("");
  const [inst, setInst] = useState<Instance | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dark, setDark] = useState(false);

  useEffect(() => {
    Promise.all([load<Manifest>("/data/manifest.json"), load<Stats>("/data/stats.json"), load<Itc>("/data/itc.json")])
      .then(([m, s, i]) => {
        setManifest(m); setStats(s); setItc(i);
        let saved = "";
        try { saved = localStorage.getItem("instance") || ""; } catch {}
        const names = m.instances.map((x) => x.name);
        setInstNameState(names.includes(saved) ? saved : names.includes("Small-75") ? "Small-75" : names[0]);
      })
      .catch((e) => setError(String(e)));
  }, []);

  useEffect(() => {
    if (!instName) return;
    let alive = true;
    load<Instance>(`/data/instances/${instName}.json`).then((d) => alive && setInst(d)).catch((e) => setError(String(e)));
    return () => { alive = false; };
  }, [instName]);

  useEffect(() => {
    const el = document.documentElement;
    const sync = () => setDark(el.dataset.resolved === "dark");
    sync();
    const mo = new MutationObserver(sync);
    mo.observe(el, { attributes: true, attributeFilter: ["data-resolved"] });
    return () => mo.disconnect();
  }, []);

  const value = useMemo<Ctx>(() => ({
    manifest, stats, itc, instName, inst, error, dark,
    setInstName: (n: string) => { setInstNameState(n); try { localStorage.setItem("instance", n); } catch {} },
  }), [manifest, stats, itc, instName, inst, error, dark]);
  return <DataCtx.Provider value={value}>{children}</DataCtx.Provider>;
}
