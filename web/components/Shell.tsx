"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useData } from "@/lib/data";
import ThemeToggle from "./ThemeToggle";

const NAV = [
  { href: "/", label: "Ringkasan" },
  { href: "/jadwal/", label: "Jadwal" },
  { href: "/replay/", label: "Replay algoritma" },
  { href: "/perbandingan/", label: "Perbandingan" },
  { href: "/itc/", label: "ITC-2007" },
];

export default function Shell({ children }: { children: ReactNode }) {
  const path = usePathname() || "/";
  const { manifest, instName, setInstName, error } = useData();
  const active = (h: string) => (h === "/" ? path === "/" : path.startsWith(h.replace(/\/$/, "")));
  return (
    <>
      <header className="top">
        <div className="top-in">
          <Link href="/" className="brand"><span className="dot" />Hibrida GA→SA <small>CB-CTT</small></Link>
          <nav aria-label="Navigasi utama">
            {NAV.map((n) => <Link key={n.href} href={n.href} className={active(n.href) ? "on" : ""}>{n.label}</Link>)}
          </nav>
          <div className="tools">
            {manifest && (
              <label className="sel">
                <span>Instance</span>
                <select value={instName} onChange={(e) => setInstName(e.target.value)}>
                  {manifest.instances.map((i) => <option key={i.name} value={i.name}>{i.name} · {i.lectures} kuliah</option>)}
                </select>
              </label>
            )}
            <ThemeToggle />
          </div>
        </div>
      </header>
      <main>
        {error ? <div className="note warn">Data gagal dimuat: {error}. Jalankan <code>python export_web.py</code> dulu dan pastikan folder <code>public/data</code> terisi.</div> : children}
      </main>
      <footer className="foot">Kelompok 5 · Algoritma Evolusi · Universitas Jember — visualisasi hasil eksperimen hibrida GA→SA untuk CB-CTT.</footer>
    </>
  );
}
