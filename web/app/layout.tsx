import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { DataProvider } from "@/lib/data";
import Shell from "@/components/Shell";

export const metadata: Metadata = {
  title: "Hibrida GA→SA untuk CB-CTT · Kelompok 5",
  description: "Visualisasi hasil eksperimen hibrida Genetic Algorithm dan Simulated Annealing untuk penjadwalan mata kuliah berbasis kurikulum.",
};

const themeScript = `(function(){try{var m=localStorage.getItem('theme')||'system';var d=m==='dark'||(m==='system'&&window.matchMedia('(prefers-color-scheme: dark)').matches);var e=document.documentElement;e.dataset.theme=m;e.dataset.resolved=d?'dark':'light';}catch(_){}})();`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="id" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: themeScript }} /></head>
      <body>
        <DataProvider><Shell>{children}</Shell></DataProvider>
      </body>
    </html>
  );
}
