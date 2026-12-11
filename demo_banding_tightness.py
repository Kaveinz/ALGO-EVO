#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Demo pembuktian: perbedaan hasil berasal dari DATA DUMMY (tightness),
bukan dari algoritma. Algoritma, parameter, dan skenario IDENTIK untuk kedua data.

Jalankan:  python demo_banding_tightness.py
Keluaran:  tabel ciri data + tabel S_mean (longgar vs rapat) + selisih.
"""

import os
import pandas as pd

import hibrida_ga_sa_cbctt as H   # impor modul utama (definisi saja, main() tidak jalan)

RUNS, C = 5, 400
SCEN = ["A", "B1", "C"]          # GA saja, SA acak, Hibrida
os.makedirs("results_cmp", exist_ok=True)


def jalankan(tightness):
    """Jalankan skenario pada data dengan kerapatan tertentu. Algoritma sama persis."""
    insts, test, tune = H.prepare_data(f"data_cmp/{tightness}", tightness, ("Small",), export=True)
    df, traces, sols, sa_infos = H.run_experiments(insts, SCEN, RUNS, C, verbose=False)
    summ = H.summarize(df)
    df.to_csv(f"results_cmp/{tightness}_per_run.csv", index=False)
    summ.to_csv(f"results_cmp/{tightness}_ringkasan.csv", index=False)
    chars = pd.DataFrame([H.verify_instance(i) for i in insts])
    return insts, summ, chars


print("=" * 70)
print("PENGATURAN ALGORITMA (identik untuk kedua data)")
print("=" * 70)
print("PARAMS   :", H.PARAMS)
print("SKENARIO :", {k: H.SCENARIOS[k]["desc"] for k in SCEN})
print("runs, c  :", RUNS, C)

hasil = {}
for t in ("longgar", "rapat"):
    print(f"\n>>> menjalankan algoritma yang sama pada data '{t}' ...")
    insts, summ, chars = jalankan(t)
    hasil[t] = (summ, chars)

# ---------- Tabel 1: ciri DATA (yang berbeda) ----------
kol = ["utilization", "free_cells", "S1cap", "S2days", "S3comp", "hidden_S"]
cl = hasil["longgar"][1].set_index("instance")[kol]
cr = hasil["rapat"][1].set_index("instance")[kol]
print("\n" + "=" * 70)
print("TABEL 1 - CIRI DATA (ini yang berbeda)")
print("=" * 70)
banding = cl.join(cr, lsuffix="_longgar", rsuffix="_rapat")
print(banding.to_string())


def pivot(t):
    return hasil[t][0].pivot(index="instance", columns="scenario", values="S_mean")


pl, pr = pivot("longgar"), pivot("rapat")
print("\n" + "=" * 70)
print("TABEL 2 - HASIL (S_mean) dari ALGORITMA YANG SAMA")
print("=" * 70)
print("--- data longgar ---")
print(pl.round(1).to_string())
print("--- data rapat ---")
print(pr.round(1).to_string())
print("--- selisih (rapat - longgar) ---")
print((pr - pl).round(1).to_string())

print("\nRingkas: algoritma/parameter/skenario sama; S_mean berubah karena data berubah.")
print("Data longgar cenderung lebih kecil soft cost-nya; data rapat jauh lebih besar.")
print("Detail CSV: results_cmp/longgar_ringkasan.csv dan results_cmp/rapat_ringkasan.csv")
