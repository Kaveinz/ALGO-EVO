#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Hibrida GA -> SA untuk Curriculum-Based Course Timetabling (CB-CTT)
Kelompok 5 - Algoritma Evolusi, Universitas Jember.

Versi skrip Python murni (pengganti notebook `Hibrida_GA_SA_CBCTT_v4.ipynb`).

Perbaikan utama dibanding notebook:
  1. SATU sumber data. Generator lama (v1) dihapus; hanya ada satu generator.
     Data SELALU dibangkitkan ulang dari kode terbaru (tidak pernah memuat CSV
     lama), sehingga hasil tidak lagi "nyangkut" di data dummy lama. Versi
     generator dicap di `manifest.json`.
  2. Tidak ada sel/lapisan redundan: satu `Instance`, satu `run_experiments`,
     satu `run_scenario`, dan metrik 4.4 (waktu CPU, % repair, % kalibrasi)
     diintegrasikan langsung ke `Tracker` (tanpa monkeypatch).
  3. Kalibrasi T0 menghormati batas anggaran total (menghitung evaluasi yang
     benar-benar terpakai).
  4. Neighbourhood N2 (tukar) tidak lagi menukar dua kuliah dari course yang sama.
  5. Tidak memakai `display()` (jalan di luar Colab). Grafik disimpan sebagai PNG.
  6. Batasan soft data dummy dibuat bertekanan (kapasitas ruang, minimum hari, dsb.)
     agar soft cost non-trivial dan menyebar, bukan ~0-2. Kapasitas ruang & ukuran
     kelas ditetapkan per ukuran (identik untuk 60/75/90%), jadi kesulitan naik
     monoton terhadap utilisasi. Kerapatan diatur via TIGHTNESS
     (santai/padat/sangat_padat).

Cara pakai:
    python hibrida_ga_sa_cbctt.py --mode demo        # cepat (Small saja)
    python hibrida_ga_sa_cbctt.py --mode menengah    # 3 ukuran, 10 run, c=800
    python hibrida_ga_sa_cbctt.py --mode penuh       # sesuai proposal, c=4000
    python hibrida_ga_sa_cbctt.py --mode penuh --plots
    python hibrida_ga_sa_cbctt.py --mode menengah --tuning   # tuning 12 konfigurasi dulu

ITC-2007 (validasi akhir, proses terpisah dari data dummy):
    python hibrida_ga_sa_cbctt.py --itc comp01.ctt comp02.ctt --itc-runs 10
    python hibrida_ga_sa_cbctt.py --itc-dir instances_itc --itc-best known   # pakai itc_best_known.json
    python hibrida_ga_sa_cbctt.py --itc-only --itc-dir instances_itc          # dummy dilewati
    python hibrida_ga_sa_cbctt.py --itc-only --itc-dir itc_contoh --itc-best "toy=1"  # demo cepat

Semua hasil ditulis ke folder `results/`, semua data dummy ke folder `data/`
(selalu dibangkitkan ulang dari kode terbaru; `data/manifest.json` mencatat versi
generator). Data lama di folder lain (mis. `data_dummy_v2/`) tidak dipakai lagi.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shutil
import sys
import time
import warnings
from itertools import product as _product

import numpy as np
import pandas as pd

# Peringatan statistik yang wajar (mis. tidak ada run feasible sama sekali) tidak perlu ditampilkan.
warnings.filterwarnings("ignore", message="Mean of empty slice")
warnings.filterwarnings("ignore", message="All-NaN slice encountered")

# ============================================================================
# KONFIGURASI
# ============================================================================

GENERATOR_VERSION = "3.3.0"          # naikkan bila generator berubah -> data regenerasi
BASE_SEED = 2026

MODES = {
    "demo":     dict(sizes=("Small",),                    runs=10, c=800),
    "menengah": dict(sizes=("Small", "Medium", "Large"),  runs=10, c=800),
    "penuh":    dict(sizes=("Small", "Medium", "Large"),  runs=30, c=4000),
}

SIZE_SPEC = {  # sesuai tabel 3.2 proposal
    "Small":  dict(n_courses=10, n_rooms=3, spd=4, n_curricula=3),
    "Medium": dict(n_courses=20, n_rooms=4, spd=5, n_curricula=5),
    "Large":  dict(n_courses=30, n_rooms=5, spd=6, n_curricula=7),
}

UTILS = (0.60, 0.75, 0.90)

# Parameter awal (tabel 3.7). pm = None -> 1/|L|
PARAMS = dict(
    pop=50, pc=0.8, pm=None, tour=3, elit=2, R_max=10,          # GA
    T_end=0.2, steps_factor=1.0, p_n1=0.5, lam_factor=5.0,      # SA
    n_calib=100, min_dist=0.10,                                 # kalibrasi & elite
)

# Definisi skenario (tabel 4.3)
SCENARIOS = {
    "A":  dict(kind="ga",     desc="GA saja"),
    "B1": dict(kind="sa",     init="random", desc="SA saja (acak)"),
    "B2": dict(kind="sa",     init="greedy", desc="SA saja (konstruktif)"),
    "C":  dict(kind="hybrid", split=0.4, k=3, diverse=True,  mode="feasible",   desc="Hibrida 40/60, k=3 beragam"),
    "C1": dict(kind="hybrid", split=0.4, k=1, diverse=True,  mode="feasible",   desc="Hibrida k=1"),
    "C2": dict(kind="hybrid", split=0.4, k=3, diverse=False, mode="feasible",   desc="Hibrida k=3 terbaik biasa"),
    "C3": dict(kind="hybrid", split=0.4, k=3, diverse=True,  mode="infeasible", desc="Hibrida SA-infeasible"),
    "D1": dict(kind="hybrid", split=0.2, k=3, diverse=True,  mode="feasible",   desc="Hibrida 20/80"),
    "D2": dict(kind="hybrid", split=0.6, k=3, diverse=True,  mode="feasible",   desc="Hibrida 60/40"),
}

# Hasil tuning (diisi oleh --tuning). Struktur: {"ga": {...}, "sa": {...}, "hybrid": {...}}
TUNED = {"ga": {}, "sa": {}, "hybrid": {}}

# Kerapatan/realisme data dummy (nama sengaja beda dari istilah utilisasi
# proposal "longgar/sedang/ketat" agar tidak rancu).
#   unav_frac   : porsi periode non-jadwal-tersembunyi yang dinyatakan tidak tersedia
#   teacher_max : maksimum course per dosen (semakin besar -> konflik makin padat)
#   curr_min/max: ukuran kurikulum (jumlah course per kurikulum)
#   reuse       : boleh 1 course masuk beberapa kurikulum (seperti data nyata)
#   cap_lo/cap_hi: rentang kapasitas ruang  -> makin kecil, batasan S1 (kapasitas) makin ketat
#   students_hi : ukuran kelas maksimum     -> makin besar, S1 makin berat/menyebar
# Catatan: kapasitas ruang & ukuran kelas DITETAPKAN PER UKURAN (sama untuk 60/75/90%),
# sehingga naiknya utilisasi murni menambah jumlah kuliah -> kesulitan 60<75<90 monoton.
TIGHTNESS = {
    "santai":       dict(unav_frac=0.15, teacher_max=2, curr_min=3, curr_max=4, reuse=False,
                         cap_lo=35, cap_hi=85, students_hi=72),
    "padat":        dict(unav_frac=0.40, teacher_max=4, curr_min=4, curr_max=6, reuse=True,
                         cap_lo=28, cap_hi=82, students_hi=84),
    "sangat_padat": dict(unav_frac=0.55, teacher_max=5, curr_min=5, curr_max=7, reuse=True,
                         cap_lo=24, cap_hi=74, students_hi=90),
}
DEFAULT_TIGHTNESS = "padat"

# ============================================================================
# KATALOG NAMA (agar data dummy mudah dibaca)
# ============================================================================

DAY_NAMES = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"]
SLOT_TIMES = ["07:30-09:10", "09:20-11:00", "11:10-12:50", "13:00-14:40",
              "14:50-16:30", "16:40-18:20", "18:30-20:10", "20:20-22:00"]

CATALOG = {
    "IF": ("Teknik Informatika", ["Algoritma dan Pemrograman", "Struktur Data", "Basis Data", "Sistem Operasi", "Jaringan Komputer",
           "Rekayasa Perangkat Lunak", "Kecerdasan Buatan", "Pemrograman Web", "Pemrograman Mobile", "Keamanan Informasi",
           "Komputasi Awan", "Interaksi Manusia dan Komputer", "Pengolahan Citra Digital", "Machine Learning", "Pengantar Data Science"]),
    "SI": ("Sistem Informasi", ["Sistem Informasi Manajemen", "Analisis dan Perancangan Sistem", "Pemodelan Proses Bisnis", "Basis Data Lanjut",
           "Penambangan Data", "Visualisasi Data", "Tata Kelola TI", "Manajemen Proyek TI", "Enterprise Resource Planning",
           "Business Intelligence", "Audit Sistem Informasi", "E-Commerce"]),
    "ST": ("Statistika", ["Probabilitas", "Statistika Matematika", "Analisis Regresi", "Analisis Multivariat", "Deret Waktu",
           "Komputasi Statistik", "Metode Survei", "Rancangan Percobaan", "Statistika Nonparametrik", "Data Science",
           "Analisis Data Kategorik", "Statistika Bayesian"]),
    "MA": ("Matematika", ["Kalkulus I", "Kalkulus II", "Aljabar Linear", "Persamaan Diferensial", "Analisis Real", "Metode Numerik",
           "Teori Graf", "Pemodelan Matematika", "Riset Operasi", "Aljabar Abstrak", "Matematika Diskrit", "Optimisasi"]),
    "FI": ("Fisika", ["Mekanika", "Termodinamika", "Fisika Modern", "Elektromagnetika", "Fisika Kuantum", "Optika",
           "Fisika Zat Padat", "Fisika Komputasi", "Gelombang", "Fisika Inti"]),
    "BI": ("Biologi", ["Genetika", "Ekologi", "Mikrobiologi", "Biokimia", "Fisiologi Tumbuhan", "Bioinformatika",
           "Biologi Molekuler", "Zoologi", "Botani", "Biologi Sel"]),
    "KI": ("Kimia", ["Kimia Organik", "Kimia Anorganik", "Kimia Fisika", "Kimia Analitik", "Biokimia Dasar", "Kimia Lingkungan",
           "Spektroskopi", "Kimia Polimer", "Elektrokimia", "Kimia Material"]),
    "MD": ("Mata Kuliah Dasar", ["Matematika Dasar", "Statistika Dasar", "Fisika Dasar", "Kimia Dasar", "Biologi Dasar",
           "Bahasa Inggris", "Logika dan Himpunan", "Pengantar Teknologi Informasi", "Algoritma Dasar", "Ilmu Pengetahuan Alam Dasar"]),
    "MKU": ("Mata Kuliah Umum", ["Pendidikan Pancasila", "Kewarganegaraan", "Bahasa Indonesia", "Pendidikan Agama", "Kewirausahaan",
            "Etika Profesi", "Metodologi Penelitian", "Penulisan Ilmiah", "Kuliah Kerja Nyata", "Seminar"]),
}
PROGRAM_KEYS = ["IF", "SI", "ST", "MA", "FI", "BI", "KI"]
FIRST = ["Tony", "Budi", "Siti", "Ahmad", "Dewi", "Rina", "Agus", "Wahyu", "Ratna", "Hendra", "Fitri", "Joko",
         "Lestari", "Bambang", "Maya", "Rizki", "Yusuf", "Nina", "Eko", "Putri", "Dimas", "Ayu", "Rudi", "Sri",
         "Andi", "Indah", "Fajar", "Citra", "Hadi", "Nur"]
LAST = ["Wijaya", "Santoso", "Rahayu", "Pratama", "Hidayat", "Kusuma", "Saputra", "Lestari", "Wibowo", "Nugroho",
        "Setiawan", "Permata", "Utami", "Firmansyah", "Handoko", "Susanto", "Purnama", "Ramadhan", "Kurniawan", "Maharani"]
DEGREE = {"IF": ["M.Kom.", "M.T.", "Ph.D."], "SI": ["M.Kom.", "M.M.", "Ph.D."], "ST": ["M.Si.", "M.Stat.", "Ph.D."],
          "MA": ["M.Si.", "M.Sc.", "Ph.D."], "FI": ["M.Si.", "M.Sc.", "Ph.D."], "BI": ["M.Si.", "M.P.", "Ph.D."],
          "KI": ["M.Si.", "M.Sc.", "Ph.D."], "MD": ["M.Si.", "M.Pd.", "M.Sc."], "MKU": ["M.Pd.", "M.Hum.", "M.Si."]}


def _pick_title(rng, pool, used):
    free = [t for t in pool if t not in used]
    if free:
        t = free[int(rng.integers(len(free)))]
    else:
        base, k = pool[int(rng.integers(len(pool)))], 1
        t = f"{base} Lanjut"
        while t in used:
            k += 1
            t = f"{base} Lanjut {k}"
    used.add(t)
    return t


def _lecturer_name(rng, prog, used):
    for _ in range(300):
        nm = f"{FIRST[int(rng.integers(len(FIRST)))]} {LAST[int(rng.integers(len(LAST)))]}"
        if nm not in used:
            break
    used.add(nm)
    r = rng.random()
    title = "Prof. Dr. " if r < 0.12 else ("Dr. " if r < 0.60 else "")
    return f"{title}{nm}, {DEGREE[prog][int(rng.integers(len(DEGREE[prog])))]}"


# ============================================================================
# MODEL DATA
# ============================================================================

class Instance:
    """Satu instance CB-CTT (formulasi ITC-2007)."""

    def __init__(self, name, days, spd, cap, teacher, l_c, m_c, n_c, curricula, unav,
                 course_names=None, hidden=None):
        self.name, self.D, self.spd = name, days, spd
        self.P = days * spd
        self.cap = np.asarray(cap, int)
        self.R = len(self.cap)
        self.teacher = list(teacher)
        self.l_c = np.asarray(l_c, int)
        self.m_c = np.asarray(m_c, int)
        self.n_c = np.asarray(n_c, int)
        self.C = len(self.l_c)
        self.curricula = [list(q) for q in curricula]
        self.Q = len(self.curricula)
        self.unav = np.asarray(unav, bool).reshape(self.C, self.P)
        self.course_names = course_names or [f"c{c:02d}" for c in range(self.C)]
        self.hidden = hidden
        self._derive()

    def _derive(self):
        C, P, R, D, spd, Q = self.C, self.P, self.R, self.D, self.spd, max(self.Q, 1)
        self.lec_course = np.repeat(np.arange(C), self.l_c)
        self.L = len(self.lec_course)
        self.lec_course_l = self.lec_course.tolist()
        self.curr_of = [[] for _ in range(C)]
        self.mem = np.zeros((Q, C), int)
        for q, members in enumerate(self.curricula):
            for c in members:
                self.curr_of[c].append(q)
                self.mem[q, c] = 1
        # H3 mencakup konflik kurikulum DAN dosen; pasangan dihitung sekali
        conf = np.zeros((C, C), bool)
        for a in range(C):
            for b in range(a + 1, C):
                if self.teacher[a] == self.teacher[b]:
                    conf[a, b] = conf[b, a] = True
        for members in self.curricula:
            for a in members:
                for b in members:
                    if a != b:
                        conf[a, b] = True
        self.confI = conf.astype(int)
        self.conf_list = [np.flatnonzero(conf[c]).tolist() for c in range(C)]
        self.allowed = []
        self.allowed_l = []
        for c in range(C):
            al = np.flatnonzero(~self.unav[c])
            if len(al) == 0:
                al = np.arange(P)
            self.allowed.append(al)
            self.allowed_l.append(al.tolist())
        self.unav_l = self.unav.astype(int).tolist()
        self.pen = [[max(0, int(self.n_c[c] - self.cap[r])) for r in range(R)] for c in range(C)]
        self.nbr = [tuple(t for t in (p - 1, p, p + 1) if 0 <= t < P and t // spd == p // spd) for p in range(P)]
        self.m_c_l = self.m_c.tolist()
        # daftar kuliah per course (dipakai neighbourhood N2)
        self.lec_by_course = [np.flatnonzero(self.lec_course == c) for c in range(C)]
        # ---- batas atas soft yang ketat (3.1) ----
        capmin = int(self.cap.min())
        s1 = int(np.maximum(0, self.n_c[self.lec_course] - capmin).sum())
        s2 = 5 * int(np.maximum(0, self.m_c - 1).sum())
        s3 = 2 * int(sum(len(self.curr_of[c]) * self.l_c[c] for c in range(C)))
        s4 = int(np.maximum(0, self.l_c - 1).sum())
        self.S_bounds = dict(S1=s1, S2=s2, S3=s3, S4=s4)
        self.S_max = s1 + s2 + s3 + s4
        self.W = self.S_max + 1

    @property
    def utilization(self):
        return self.L / (self.P * self.R)

    def summary(self):
        return dict(instance=self.name, courses=self.C, lectures=self.L, rooms=self.R, periods=self.P,
                    curricula=self.Q, utilization=round(self.utilization, 3), S_max=self.S_max, W=self.W)


# ============================================================================
# GENERATOR DATA DUMMY (satu-satunya generator)
# ============================================================================

def generate_instance(name, n_courses, n_rooms, spd, n_curricula, util, seed, days=5,
                      tightness=DEFAULT_TIGHTNESS, struct_seed=None):
    """Instance dummy dari jadwal feasible tersembunyi:
    data (dosen, kurikulum, ketersediaan) diturunkan dari jadwal itu sehingga
    instance dijamin punya solusi feasible. Ukuran kurikulum dan beban dosen
    dibatasi agar tingkat konflik tidak paradoks terhadap utilisasi.

    `struct_seed` mengatur struktur kapasitas ruang & ukuran kelas. Bila diisi
    dengan seed yang sama untuk ketiga tingkat utilisasi, struktur itu identik,
    sehingga naiknya utilisasi (jumlah kuliah) membuat kesulitan monoton naik."""
    tp = TIGHTNESS[tightness]
    rng = np.random.default_rng(seed)
    srng = np.random.default_rng(seed if struct_seed is None else struct_seed)
    P = days * spd
    L_target = int(round(util * P * n_rooms))

    # --- 1. jumlah kuliah per course + jadwal feasible tersembunyi ---
    for attempt in range(500):
        l_c = np.full(n_courses, 2)
        while l_c.sum() < L_target:
            c = rng.integers(n_courses)
            if l_c[c] < min(7, P):
                l_c[c] += 1
        cells = [(p, r) for p in range(P) for r in range(n_rooms)]
        used = [cells[i] for i in rng.permutation(len(cells))[:L_target]]
        per_sets, hid, ok = [set() for _ in range(n_courses)], [], True
        for c in np.argsort(-l_c):
            for _ in range(l_c[c]):
                cand = [i for i, (p, r) in enumerate(used) if p not in per_sets[c]]
                if not cand:
                    ok = False
                    break
                p, r = used.pop(cand[rng.integers(len(cand))])
                per_sets[c].add(p)
                hid.append((c, p, r))
            if not ok:
                break
        if ok:
            break
    else:
        raise RuntimeError("Gagal membangkitkan jadwal tersembunyi; turunkan utilisasi.")

    # --- 2. course dan ruang (lebih realistis: S1 & S2 bertekanan) ---
    # m_c: kuliah diusahakan tersebar di banyak hari (minimum working days ketat)
    m_c = [int(min(l, days) if rng.random() < 0.7 else max(1, min(l, days) - 1)) for l in l_c]
    # kapasitas ruang & ukuran kelas: dari srng -> SAMA untuk 60/75/90% pada ukuran sama
    cap = sorted(int(x) for x in srng.integers(tp["cap_lo"], tp["cap_hi"] + 1, size=n_rooms))
    n_c = [int(srng.integers(20, tp["students_hi"] + 1)) for _ in range(n_courses)]
    cap[-1] = max(cap[-1], max(n_c))     # ruang terbesar selalu memuat kelas terbesar

    # --- 3. kurikulum: anggota harus periodenya saling lepas (agar jadwal
    #        tersembunyi tetap feasible) dan ukuran dibatasi curr_min/curr_max ---
    curricula, occ_q, load_q, covered = [], [], [], np.zeros(n_courses, int)
    n_curr = n_curricula
    for q in range(n_curr):
        members, occ, load = [], set(), 0
        # urut: course yang jarang terpakai dulu, lalu paling banyak kuliah
        order = sorted(rng.permutation(n_courses), key=lambda c: (covered[c] if tp["reuse"] else 0, -int(l_c[c])))
        for c in order:
            if len(members) >= tp["curr_max"]:
                break
            if not tp["reuse"] and covered[c] > 0:
                continue
            if not (per_sets[c] & occ) and load + l_c[c] <= 0.9 * P:
                members.append(int(c))
                occ |= per_sets[c]
                load += int(l_c[c])
        # pastikan minimal curr_min bila memungkinkan (longgarkan syarat beban)
        if len(members) < tp["curr_min"]:
            order = sorted(rng.permutation(n_courses), key=lambda c: -int(l_c[c]))
            for c in order:
                if len(members) >= tp["curr_min"]:
                    break
                if c in members or (not tp["reuse"] and covered[c] > 0):
                    continue
                if not (per_sets[c] & occ):
                    members.append(int(c))
                    occ |= per_sets[c]
        for c in members:
            covered[c] += 1
        curricula.append(members)
        occ_q.append(occ)
        load_q.append(load)

    # --- 4. penamaan (program studi + semester) ---
    prog_order = [PROGRAM_KEYS[int(i)] for i in rng.permutation(len(PROGRAM_KEYS))]
    cur_prog, cur_id, cur_title = [], [], []
    for q in range(n_curr):
        pk, sem = prog_order[q % len(prog_order)], int(rng.choice([1, 3, 5, 7]))
        while f"{pk}-S{sem}" in cur_id:
            sem += 2
        cur_prog.append(pk)
        cur_id.append(f"{pk}-S{sem}")
        cur_title.append(f"{CATALOG[pk][0]} - Semester {sem}")
    member_of = [[q for q, m in enumerate(curricula) if c in m] for c in range(n_courses)]
    cprog = ["MKU" if not mq else (cur_prog[mq[0]] if len(mq) == 1 else "MD") for mq in member_of]
    used_titles, counters, titles, codes = set(), {}, [], []
    for c in range(n_courses):
        titles.append(_pick_title(rng, CATALOG[cprog[c]][1], used_titles))
        counters[cprog[c]] = counters.get(cprog[c], 100) + 1
        codes.append(f"{cprog[c]}{counters[cprog[c]]}")

    # --- 5. dosen: periodenya saling lepas, beban dibatasi teacher_max,
    #        program studi berdekatan ---
    near = lambda p, q: p == q or {p, q} <= {"IF", "SI", "ST", "MA"} or {p, q} <= {"FI", "KI", "BI", "MA"}
    teachers, teacher = [], [0] * n_courses
    for c in rng.permutation(n_courses):
        opts = [t for t, d in enumerate(teachers)
                if len(d["members"]) < tp["teacher_max"]
                and not (d["per"] & per_sets[c])
                and d["load"] + l_c[c] <= 0.9 * P
                and (cprog[c] in ("MD", "MKU") or all(near(cprog[c], p) for p in d["progs"]))]
        if opts:
            same = [t for t in opts if cprog[c] in teachers[t]["progs"]]
            pool = same if same else opts
            t = pool[int(rng.integers(len(pool)))]
            teachers[t]["per"] |= per_sets[c]
            teachers[t]["load"] += int(l_c[c])
            teachers[t]["members"].add(int(c))
            if cprog[c] not in ("MD", "MKU"):
                teachers[t]["progs"].add(cprog[c])
        else:
            teachers.append(dict(per=set(per_sets[c]), load=int(l_c[c]), members={int(c)},
                                 progs=set() if cprog[c] in ("MD", "MKU") else {cprog[c]}, prog=cprog[c]))
            t = len(teachers) - 1
        teacher[c] = t
    used_names = set()
    lec_ids = [f"D{t + 1:03d}" for t in range(len(teachers))]
    lec_names = {lec_ids[t]: _lecturer_name(rng, sorted(d["progs"])[0] if d["progs"] else d["prog"], used_names)
                 for t, d in enumerate(teachers)}

    # --- 6. ketersediaan: sebagian periode di luar jadwal tersembunyi dilarang ---
    unav = np.zeros((n_courses, P), bool)
    for c in range(n_courses):
        free = [p for p in range(P) if p not in per_sets[c]]
        k = int(round(tp["unav_frac"] * len(free)))
        if k:
            for p in rng.choice(free, size=k, replace=False):
                unav[c, p] = True

    order = sorted(hid, key=lambda t: t[0])
    hidden = (np.array([p for _, p, _ in order]), np.array([r for _, _, r in order]))
    inst = Instance(name, days, spd, cap, [lec_ids[t] for t in teacher], l_c, m_c, n_c, curricula, unav,
                    course_names=codes, hidden=hidden)
    inst.course_titles, inst.course_programs = titles, [CATALOG[p][0] for p in cprog]
    inst.lecturer_names = lec_names
    inst.room_ids = [f"{'ABCDEFGH'[(r // 4) % 8]}{101 + r % 4}" for r in range(n_rooms)]
    inst.room_names = [f"Ruang {x}" for x in inst.room_ids]
    inst.curriculum_ids, inst.curriculum_titles = cur_id, cur_title
    inst.tightness = tightness
    return inst


def build_dataset(tightness=DEFAULT_TIGHTNESS):
    """9 instance uji + 9 instance tuning (ukuran & utilisasi sama, seed terpisah).
    Struktur ruang & ukuran kelas ditetapkan per ukuran (struct_seed sama untuk
    60/75/90%), agar kesulitan naik monoton terhadap utilisasi."""
    test, tune = [], []
    for si, size in enumerate(("Small", "Medium", "Large")):
        struct_test = BASE_SEED + 500000 + 100 * si
        struct_tune = BASE_SEED + 509000 + 100 * si
        for ui, u in enumerate(UTILS):
            tag = f"{size}-{int(round(u * 100))}"
            test.append(generate_instance(tag, util=u, seed=BASE_SEED + 100 * si + ui,
                                          tightness=tightness, struct_seed=struct_test, **SIZE_SPEC[size]))
            tune.append(generate_instance(f"tune-{tag}", util=u, seed=BASE_SEED + 9000 + 100 * si + ui,
                                          tightness=tightness, struct_seed=struct_tune, **SIZE_SPEC[size]))
    return test, tune


def verify_instance(inst):
    """Pastikan jadwal tersembunyi feasible + laporkan ciri kerapatan."""
    st = State(inst, *inst.hidden)
    assert st.H == 0, f"{inst.name}: jadwal tersembunyi tidak feasible (H={st.H})"
    C = inst.C
    free_cells = inst.P * inst.R - inst.L
    return dict(instance=inst.name, **{k: v for k, v in inst.summary().items() if k != "instance"},
                free_cells=free_cells, avg_lectures=round(float(np.mean(inst.l_c)), 2),
                S1cap=inst.S_bounds["S1"], S2days=inst.S_bounds["S2"],
                S3comp=inst.S_bounds["S3"], S4stab=inst.S_bounds["S4"],
                hidden_S=st.S, konflik_per_course=round(float(np.mean([len(x) for x in inst.conf_list])), 1),
                kurikulum_per_course=round(float(np.mean([len(inst.curr_of[c]) for c in range(C)])), 2),
                tidak_tersedia_pct=round(float(inst.unav.mean() * 100), 1),
                course_per_dosen=round(C / len(set(inst.teacher)), 2))


# ============================================================================
# CSV / CTT
# ============================================================================

def _names(inst):
    return dict(
        titles=getattr(inst, "course_titles", list(inst.course_names)),
        progs=getattr(inst, "course_programs", [""] * inst.C),
        lec=getattr(inst, "lecturer_names", {}),
        rooms=getattr(inst, "room_ids", [f"R{r:03d}" for r in range(inst.R)]),
        room_names=getattr(inst, "room_names", [f"R{r:03d}" for r in range(inst.R)]),
        cur_ids=getattr(inst, "curriculum_ids", [f"Q{q:03d}" for q in range(inst.Q)]),
        cur_titles=getattr(inst, "curriculum_titles", [f"Kurikulum {q}" for q in range(inst.Q)]))


def to_ctt(inst):
    """Tulis instance ke format .ctt ITC-2007."""
    out = [f"Name: {inst.name}", f"Courses: {inst.C}", f"Rooms: {inst.R}", f"Days: {inst.D}",
           f"Periods_per_day: {inst.spd}", f"Curricula: {inst.Q}", f"Constraints: {int(inst.unav.sum())}",
           "", "COURSES:"]
    for c in range(inst.C):
        out.append(f"{inst.course_names[c]} T{inst.teacher[c]} {inst.l_c[c]} {inst.m_c[c]} {inst.n_c[c]}")
    out += ["", "ROOMS:"] + [f"R{r} {inst.cap[r]}" for r in range(inst.R)] + ["", "CURRICULA:"]
    for q, m in enumerate(inst.curricula):
        out.append(f"Cur{q} {len(m)} " + " ".join(inst.course_names[c] for c in m))
    out += ["", "UNAVAILABILITY_CONSTRAINTS:"]
    for c in range(inst.C):
        for p in np.flatnonzero(inst.unav[c]):
            out.append(f"{inst.course_names[c]} {p // inst.spd} {p % inst.spd}")
    out += ["", "END."]
    return "\n".join(out)


def parse_ctt(text, name=None):
    """Baca file .ctt (mis. comp01.ctt) dari teks."""
    hdr, sec = {}, None
    data = {k: [] for k in ("COURSES", "ROOMS", "CURRICULA", "UNAVAILABILITY_CONSTRAINTS")}
    for ln in (x.strip() for x in text.splitlines()):
        if not ln or ln == "END.":
            continue
        if ln.endswith(":") and ln[:-1] in data:
            sec = ln[:-1]
            continue
        if sec is None and ":" in ln:
            k, v = ln.split(":", 1)
            hdr[k.strip()] = v.strip()
        elif sec:
            data[sec].append(ln.split())
    days, spd = int(hdr["Days"]), int(hdr["Periods_per_day"])
    cid = {row[0]: i for i, row in enumerate(data["COURSES"])}
    teacher = [row[1] for row in data["COURSES"]]
    l_c = [int(r[2]) for r in data["COURSES"]]
    m_c = [int(r[3]) for r in data["COURSES"]]
    n_c = [int(r[4]) for r in data["COURSES"]]
    cap = [int(r[1]) for r in data["ROOMS"]]
    curricula = [[cid[x] for x in r[2:2 + int(r[1])]] for r in data["CURRICULA"]]
    unav = np.zeros((len(l_c), days * spd), bool)
    for r in data["UNAVAILABILITY_CONSTRAINTS"]:
        unav[cid[r[0]], int(r[1]) * spd + int(r[2])] = True
    inst = Instance(name or hdr.get("Name", "ctt"), days, spd, cap, teacher, l_c, m_c, n_c, curricula, unav,
                    course_names=[r[0] for r in data["COURSES"]])
    inst.header_name = hdr.get("Name", inst.name)   # nama asli di header (mis. "Fis0506-2")
    return inst


def export_csv(inst, folder):
    """Tulis CSV (courses, rooms, curricula, unavailability, meta, jadwal acuan) + .ctt."""
    os.makedirs(folder, exist_ok=True)
    n = _names(inst)

    def w(fn, head, rows):
        with open(os.path.join(folder, fn), "w", newline="", encoding="utf-8") as f:
            cw = csv.writer(f)
            cw.writerow(head)
            cw.writerows(rows)

    ids = inst.course_names
    w("courses.csv", ["course_id", "course_name", "program", "lecturer_id", "lecturer_name", "lectures", "students", "min_days"],
      [(ids[c], n["titles"][c], n["progs"][c], inst.teacher[c], n["lec"].get(inst.teacher[c], ""),
        inst.l_c[c], inst.n_c[c], inst.m_c[c]) for c in range(inst.C)])
    w("rooms.csv", ["room_id", "room_name", "capacity"],
      [(n["rooms"][r], n["room_names"][r], inst.cap[r]) for r in range(inst.R)])
    w("curricula.csv", ["curriculum_id", "curriculum_name", "course_id", "course_name"],
      [(n["cur_ids"][q], n["cur_titles"][q], ids[c], n["titles"][c])
       for q, m in enumerate(inst.curricula) for c in m])
    w("unavailability.csv", ["course_id", "course_name", "day", "day_name", "period", "time"],
      [(ids[c], n["titles"][c], p // inst.spd, DAY_NAMES[(p // inst.spd) % 6], p % inst.spd,
        SLOT_TIMES[(p % inst.spd) % 8]) for c in range(inst.C) for p in np.flatnonzero(inst.unav[c])])
    w("meta.csv", ["instance_name", "days", "periods_per_day", "n_courses", "n_rooms", "n_curricula",
                   "total_lectures", "utilization"],
      [(inst.name, inst.D, inst.spd, inst.C, inst.R, inst.Q, inst.L, round(inst.utilization, 4))])
    if inst.hidden is not None:
        per, room = inst.hidden
        w("jadwal_acuan_feasible.csv", ["course_id", "course_name", "lecturer_name", "day_name", "time", "room_name"],
          [(ids[inst.lec_course_l[l]], n["titles"][inst.lec_course_l[l]],
            n["lec"].get(inst.teacher[inst.lec_course_l[l]], ""), DAY_NAMES[(int(per[l]) // inst.spd) % 6],
            SLOT_TIMES[(int(per[l]) % inst.spd) % 8], n["room_names"][int(room[l])]) for l in range(inst.L)])
    with open(os.path.join(folder, f"{inst.name}.ctt"), "w", encoding="utf-8") as f:
        f.write(to_ctt(inst))


def tabel_course(inst):
    n = _names(inst)
    return pd.DataFrame([dict(kode=inst.course_names[c], mata_kuliah=n["titles"][c], program=n["progs"][c],
                              dosen=n["lec"].get(inst.teacher[c], inst.teacher[c]),
                              pertemuan=int(inst.l_c[c]), min_hari=int(inst.m_c[c]), mahasiswa=int(inst.n_c[c]),
                              kurikulum=", ".join(n["cur_ids"][q] for q in inst.curr_of[c]) or "-")
                         for c in range(inst.C)])


# ============================================================================
# EVALUASI CONSTRAINT (penuh dan inkremental)
# ============================================================================

class State:
    """Jadwal (periode, ruang tiap kuliah) + struktur bantu untuk evaluasi inkremental."""

    def __init__(self, inst, per, room):
        self.inst = inst
        self.per = [int(x) for x in per]
        self.room = [int(x) for x in room]
        self._build()

    def _build(self):
        i = self.inst
        C, P, R, D, spd, Q = i.C, i.P, i.R, i.D, i.spd, max(i.Q, 1)
        per, room, lc = np.array(self.per), np.array(self.room), i.lec_course
        cc = np.bincount(lc * P + per, minlength=C * P).reshape(C, P)
        rc = np.bincount(per * R + room, minlength=P * R)
        cd = np.bincount(lc * D + per // spd, minlength=C * D).reshape(C, D)
        rm = np.bincount(lc * R + room, minlength=C * R).reshape(C, R)
        qc = i.mem @ cc
        h1 = int((cc * (cc - 1) // 2).sum())
        h2 = int((rc * (rc - 1) // 2).sum())
        h3 = int(((i.confI @ cc) * cc).sum() // 2)
        h4 = int(i.unav[lc, per].sum())
        s1 = int(np.maximum(0, i.n_c[lc] - i.cap[room]).sum())
        used = (cd > 0).sum(1)
        s2 = 5 * int(np.maximum(0, i.m_c - used).sum())
        q3 = qc.reshape(Q, D, spd)
        left, right = np.zeros_like(q3), np.zeros_like(q3)
        left[:, :, 1:], right[:, :, :-1] = q3[:, :, :-1], q3[:, :, 1:]
        s3 = 2 * int((q3 * ((q3 > 0) & (left == 0) & (right == 0))).sum())
        dist = (rm > 0).sum(1)
        s4 = int(np.maximum(0, dist - 1).sum())
        self.comp = dict(H1=h1, H2=h2, H3=h3, H4=h4, S1=s1, S2=s2, S3=s3, S4=s4)
        self.H, self.S = h1 + h2 + h3 + h4, s1 + s2 + s3 + s4
        self.cc, self.rc, self.cd, self.rm, self.qc = cc.tolist(), rc.tolist(), cd.tolist(), rm.tolist(), qc.tolist()
        self.used, self.dist = used.tolist(), dist.tolist()

    @property
    def F(self):
        return self.inst.W * self.H + self.S

    def key(self):
        return (self.H, self.S)

    def _iso(self, row, p):
        if row[p] == 0:
            return 0
        s = p % self.inst.spd
        left = row[p - 1] if s > 0 else 0
        right = row[p + 1] if s < self.inst.spd - 1 else 0
        return 2 * row[p] if (left == 0 and right == 0) else 0

    def move(self, l, p1, r1):
        """Pindahkan kuliah l ke (p1, r1). Mengembalikan (dH, dS) dan memperbarui state."""
        i = self.inst
        c = i.lec_course_l[l]
        p0, r0 = self.per[l], self.room[l]
        if p0 == p1 and r0 == r1:
            return 0, 0
        R, spd = i.R, i.spd
        dH = dS = 0
        if p0 != p1:
            ccc = self.cc[c]
            dH += ccc[p1] - (ccc[p0] - 1)                                   # H1
            for c2 in i.conf_list[c]:                                       # H3
                row = self.cc[c2]
                dH += row[p1] - row[p0]
            dH += i.unav_l[c][p1] - i.unav_l[c][p0]                         # H4
            ccc[p0] -= 1
            ccc[p1] += 1
            d0, d1 = p0 // spd, p1 // spd
            if d0 != d1:                                                    # S2
                cdc, u, m = self.cd[c], self.used[c], i.m_c_l[c]
                before = 5 * max(0, m - u)
                cdc[d0] -= 1
                if cdc[d0] == 0:
                    u -= 1
                if cdc[d1] == 0:
                    u += 1
                cdc[d1] += 1
                self.used[c] = u
                dS += 5 * max(0, m - u) - before
            aff = set(i.nbr[p0]) | set(i.nbr[p1])                           # S3
            for q in i.curr_of[c]:
                row = self.qc[q]
                before = sum(self._iso(row, t) for t in aff)
                row[p0] -= 1
                row[p1] += 1
                dS += sum(self._iso(row, t) for t in aff) - before
        rc = self.rc
        i0, i1 = p0 * R + r0, p1 * R + r1
        if i0 != i1:                                                        # H2
            dH += rc[i1] - (rc[i0] - 1)
            rc[i0] -= 1
            rc[i1] += 1
        dS += i.pen[c][r1] - i.pen[c][r0]                                   # S1
        if r0 != r1:                                                        # S4
            rmc, dist = self.rm[c], self.dist[c]
            before = max(0, dist - 1)
            rmc[r0] -= 1
            if rmc[r0] == 0:
                dist -= 1
            if rmc[r1] == 0:
                dist += 1
            rmc[r1] += 1
            self.dist[c] = dist
            dS += max(0, dist - 1) - before
        self.per[l], self.room[l] = p1, r1
        self.H += dH
        self.S += dS
        return dH, dS

    def conflicting_lectures(self):
        i = self.inst
        out = []
        for l in range(i.L):
            c, p, r = i.lec_course_l[l], self.per[l], self.room[l]
            if (self.cc[c][p] > 1 or i.unav_l[c][p] or self.rc[p * i.R + r] > 1
                    or any(self.cc[c2][p] > 0 for c2 in i.conf_list[c])):
                out.append(l)
        return out


def random_solution(inst, rng):
    per = np.array([inst.allowed[c][rng.integers(len(inst.allowed[c]))] for c in inst.lec_course_l])
    room = rng.integers(0, inst.R, size=inst.L)
    return per, room


# ============================================================================
# TRACKER (integrasi metrik 4.4)
# ============================================================================

class Tracker:
    """Hitung evaluasi, simpan solusi terbaik (leksikografis H lalu S), kurva
    konvergensi, dan metrik 4.4 (repair_evals, calib_evals, cpu_time)."""

    def __init__(self, budget, n_log=200):
        self.budget, self.evals = int(budget), 0
        self.log_every = max(1, self.budget // n_log)
        self.next_log = 0
        self.bestH = self.bestS = math.inf
        self.best_sol = None
        self.log = []
        self.first_feas_evals = self.first_feas_time = None
        self.repair_evals = 0
        self.calib_evals = 0
        self.prog_evals = 0
        self.ga_feasible = None
        self.sa_info = []
        self.t0 = time.time()
        self.cpu0 = time.process_time()

    def tick(self, n=1):
        self.evals += n
        while self.evals >= self.next_log:
            self.log.append((self.evals, self.bestH, self.bestS))
            self.next_log += self.log_every

    def update(self, st):
        if (st.H, st.S) < (self.bestH, self.bestS):
            self.bestH, self.bestS = st.H, st.S
            self.best_sol = (list(st.per), list(st.room))
            if st.H == 0 and self.first_feas_evals is None:
                self.first_feas_evals, self.first_feas_time = self.evals, time.time() - self.t0

    def cpu_time(self):
        return time.process_time() - self.cpu0


def hamming(a, b):
    return int(np.sum((np.array(a.per) != np.array(b.per)) | (np.array(a.room) != np.array(b.room))))


# ============================================================================
# GA
# ============================================================================

def repair(st, tr, limit, R_max, rng):
    """Repair ringan: kuliah bentrok dicoba dipindahkan (maks R_max percobaan, tiap percobaan = 1 eval)."""
    inst = st.inst
    bad = st.conflicting_lectures()
    rng.shuffle(bad)
    e0 = tr.evals
    for l in bad:
        if tr.evals >= limit:
            break
        c, p0, r0 = inst.lec_course_l[l], st.per[l], st.room[l]
        if not (st.cc[c][p0] > 1 or inst.unav_l[c][p0] or st.rc[p0 * inst.R + r0] > 1
                or any(st.cc[c2][p0] > 0 for c2 in inst.conf_list[c])):
            continue
        for _ in range(R_max):
            if tr.evals >= limit:
                break
            al = inst.allowed[c]
            p, r = int(al[rng.integers(len(al))]), int(rng.integers(inst.R))
            tr.tick()
            dH, dS = st.move(l, p, r)
            if dH < 0:
                break
            st.move(l, p0, r0)   # batalkan (tidak dihitung)
    tr.repair_evals += tr.evals - e0


def run_ga(inst, tr, budget_ga, prm, rng):
    """GA hingga evaluasi mencapai budget_ga. Mengembalikan populasi akhir."""
    pop_size, pc, tour, elit, R_max = prm["pop"], prm["pc"], prm["tour"], prm["elit"], prm["R_max"]
    pm = prm["pm"] if prm["pm"] else 1.0 / inst.L
    pop = []
    while len(pop) < pop_size and (tr.evals < budget_ga or len(pop) < 2):
        st = State(inst, *random_solution(inst, rng))
        tr.tick()
        tr.update(st)
        pop.append(st)

    def tournament():
        idx = rng.integers(len(pop), size=tour)
        return pop[min(idx, key=lambda j: pop[j].F)]

    while tr.evals < budget_ga:
        pop.sort(key=lambda s: s.F)
        new, children = list(pop[:elit]), []
        while len(new) + len(children) < pop_size and tr.evals < budget_ga:
            p1, p2 = tournament(), tournament()
            a1, a2 = (np.array(p1.per), np.array(p1.room)), (np.array(p2.per), np.array(p2.room))
            if rng.random() < pc:   # crossover per course
                mk = (rng.random(inst.C) < 0.5)[inst.lec_course]
                kids = [(np.where(mk, a1[0], a2[0]), np.where(mk, a1[1], a2[1])),
                        (np.where(mk, a2[0], a1[0]), np.where(mk, a2[1], a1[1]))]
            else:
                kids = [(a1[0].copy(), a1[1].copy()), (a2[0].copy(), a2[1].copy())]
            for per, room in kids:
                if len(new) + len(children) >= pop_size or tr.evals >= budget_ga:
                    break
                for l in np.flatnonzero(rng.random(inst.L) < pm):   # mutasi
                    if rng.random() < 0.5:
                        al = inst.allowed[inst.lec_course_l[l]]
                        per[l] = al[rng.integers(len(al))]
                    else:
                        room[l] = rng.integers(inst.R)
                st = State(inst, per, room)
                tr.tick()
                repair(st, tr, budget_ga, R_max, rng)
                tr.update(st)
                children.append(st)
        merged = new + children
        if len(merged) < pop_size:
            ids = {id(s) for s in merged}
            merged += [s for s in pop if id(s) not in ids][: pop_size - len(merged)]
        pop = merged
    pop.sort(key=lambda s: s.F)
    return pop


# ============================================================================
# SA
# ============================================================================

def try_move(st, rng, p_n1):
    """Terapkan satu gerakan acak (N1 pindah / N2 tukar antarcourse).
    Mengembalikan (dH, dS, daftar_undo)."""
    inst = st.inst
    if rng.random() < p_n1:                      # N1
        l = int(rng.integers(inst.L))
        al = inst.allowed[inst.lec_course_l[l]]
        p, r = int(al[rng.integers(len(al))]), int(rng.integers(inst.R))
        old = (l, st.per[l], st.room[l])
        dH, dS = st.move(l, p, r)
        return dH, dS, [old]
    # N2: tukar dua kuliah dari course BERBEDA
    l1 = int(rng.integers(inst.L))
    c1 = inst.lec_course_l[l1]
    if inst.C > 1:
        c2 = int(rng.integers(inst.C - 1))
        if c2 >= c1:
            c2 += 1
        l2 = int(inst.lec_by_course[c2][rng.integers(len(inst.lec_by_course[c2]))])
    else:
        l2 = int(inst.lec_by_course[c1][rng.integers(len(inst.lec_by_course[c1]))])
    p1, r1, p2, r2 = st.per[l1], st.room[l1], st.per[l2], st.room[l2]
    a, b = st.move(l1, p2, r2)
    c, d = st.move(l2, p1, r1)
    return a + c, b + d, [(l2, p2, r2), (l1, p1, r1)]


def undo_move(st, undo):
    for l, p, r in undo:
        st.move(l, p, r)


def calibrate_T0(st, tr, rng, prm, cap=None):
    """T0 = rata-rata ΔS>0 dari gerakan acak yang tidak menaikkan H.
    Fallback: rata-rata |ΔS|; batas minimum T_min = 2·T_akhir.
    Menghormati batas anggaran `cap` (default = anggaran total)."""
    cap = tr.budget if cap is None else cap
    T_min = 2.0 * prm["T_end"]
    deltas = []
    for _ in range(prm["n_calib"]):
        if tr.evals >= cap:
            break
        dH, dS, u = try_move(st, rng, prm["p_n1"])
        undo_move(st, u)
        tr.tick()
        tr.calib_evals += 1
        if dH <= 0:
            deltas.append(dS)
    pos = [d for d in deltas if d > 0]
    if pos:
        T0 = float(np.mean(pos))
    else:
        nz = [abs(d) for d in deltas if d != 0]
        T0 = float(np.mean(nz)) if nz else T_min
    return max(T0, T_min)


def run_sa(st, tr, E, T0, prm, rng, mode="feasible"):
    """SA dengan anggaran E. α otomatis agar suhu tepat sampai T_akhir saat anggaran habis.
    mode='feasible'  : gerakan yang menaikkan H selalu ditolak.
    mode='infeasible': F' = λ·H + S dengan λ = lam_factor·T0."""
    inst = st.inst
    steps = max(1, int(prm["steps_factor"] * inst.L))
    K = max(2, E // steps)
    alpha = (prm["T_end"] / T0) ** (1.0 / (K - 1))
    lam = prm["lam_factor"] * T0
    T, level, in_level, done = T0, 0, 0, 0
    tr.sa_info.append(dict(T0=T0, alpha=alpha, K=K, E=E, steps=steps))
    tr.update(st)
    while done < E and tr.evals < tr.budget:
        dH, dS, u = try_move(st, rng, prm["p_n1"])
        tr.tick()
        done += 1
        if mode == "feasible":
            if dH > 0:
                ok = False
            elif dH < 0:
                ok = True
            else:
                ok = dS <= 0 or rng.random() < math.exp(-min(dS / T, 50.0))
        else:
            d = lam * dH + dS
            ok = d <= 0 or rng.random() < math.exp(-min(d / T, 50.0))
        if ok:
            tr.update(st)
        else:
            undo_move(st, u)
        in_level += 1
        if in_level >= steps and level < K - 1:
            T *= alpha
            level += 1
            in_level = 0


def greedy_construct(st, tr, rng, max_evals):
    """Solusi awal konstruktif (skenario B2)."""
    inst = st.inst
    order = sorted(range(inst.L), key=lambda l: (-len(inst.conf_list[inst.lec_course_l[l]]),
                                                 len(inst.allowed[inst.lec_course_l[l]])))
    n_cand = int(min(inst.P * inst.R, max(5, max_evals // inst.L)))
    for l in order:
        if tr.evals >= min(tr.budget, max_evals):
            break
        c = inst.lec_course_l[l]
        p0, r0 = st.per[l], st.room[l]
        best, best_key = (p0, r0), (0, 0)
        for _ in range(n_cand):
            al = inst.allowed[c]
            p, r = int(al[rng.integers(len(al))]), int(rng.integers(inst.R))
            dH, dS = st.move(l, p, r)
            tr.tick()
            st.move(l, p0, r0)
            if (dH, dS) < best_key:
                best, best_key = (p, r), (dH, dS)
        st.move(l, *best)
        tr.update(st)


# ============================================================================
# HIBRIDA & SKENARIO
# ============================================================================

def select_elites(pop, k, diverse, min_frac):
    """Elite pertama = terbaik. Berikutnya = terbaik dengan jarak Hamming >= min_frac·|L|.
    Bila kurang, diisi individu terbaik yang tersisa."""
    pop = sorted(pop, key=lambda s: s.F)
    sel = [pop[0]]
    if diverse:
        dmin = min_frac * pop[0].inst.L
        for s in pop[1:]:
            if len(sel) >= k:
                break
            if all(hamming(s, e) >= dmin for e in sel):
                sel.append(s)
    for s in pop:
        if len(sel) >= k:
            break
        if all(s is not e for e in sel):
            sel.append(s)
    return sel[:k]


def run_hybrid(inst, tr, B, prm, rng, split=0.4, k=3, diverse=True, mode="feasible"):
    B_GA = int(split * B)
    pop = run_ga(inst, tr, B_GA, prm, rng)                       # fase GA
    tr.ga_feasible = any(s.H == 0 for s in pop)
    elites = select_elites(pop, k, diverse, prm["min_dist"])     # serah-terima
    B_SA = B - tr.evals
    k_eff = max(1, len(elites))
    E = max(1, (B_SA - prm["n_calib"] * k_eff) // k_eff)         # kalibrasi dibebankan ke anggaran SA
    for el in elites:
        st = State(inst, el.per, el.room)
        T0 = calibrate_T0(st, tr, rng, prm, cap=B)
        run_sa(st, tr, E, T0, prm, rng, mode)
    return elites


def run_scenario(inst, scn, B, rng, prm=None):
    """Jalankan satu skenario pada satu instance dengan satu seed."""
    cfg = SCENARIOS[scn]
    kind = cfg["kind"]
    prm = {**PARAMS, **TUNED.get(kind, {}), **(prm or {})}
    tr = Tracker(B)
    if kind == "ga":
        run_ga(inst, tr, B, prm, rng)
    elif kind == "sa":
        st = State(inst, *random_solution(inst, rng))
        tr.tick()
        tr.update(st)
        if cfg["init"] == "greedy":
            greedy_construct(st, tr, rng, max_evals=int(0.3 * B))
        T0 = calibrate_T0(st, tr, rng, prm, cap=B)
        run_sa(st, tr, B - tr.evals, T0, prm, rng, "feasible")
    else:
        run_hybrid(inst, tr, B, prm, rng, cfg["split"], cfg["k"], cfg["diverse"], cfg["mode"])
    tr.log.append((tr.evals, tr.bestH, tr.bestS))
    per, room = tr.best_sol
    B_ga = B if kind == "ga" else (int(cfg["split"] * B) if kind == "hybrid" else 0)
    B_sa = B - B_ga
    return dict(H=tr.bestH, S=tr.bestS, F=inst.W * tr.bestH + tr.bestS, feasible=tr.bestH == 0,
                evals=tr.evals, time=time.time() - tr.t0, cpu_time=tr.cpu_time(),
                first_feas_evals=tr.first_feas_evals, first_feas_time=tr.first_feas_time,
                ga_feasible=tr.ga_feasible, trace=np.array(tr.log, float), sa_info=tr.sa_info,
                repair_pct=100.0 * tr.repair_evals / B_ga if B_ga else float("nan"),
                calib_pct=100.0 * tr.calib_evals / B_sa if B_sa else float("nan"),
                sol=(per, room))


# ============================================================================
# PELARI EKSPERIMEN
# ============================================================================

def make_grids(L):
    """Grid 12 konfigurasi per metode (tabel 3.7)."""
    grid_ga = [dict(pop=a, pc=b, pm=c) for a, b, c in _product((50, 100), (0.7, 0.8, 0.9), (1.0 / L, 0.05))]
    grid_sa = [dict(T_end=a, steps_factor=b, p_n1=c) for a, b, c in _product((0.1, 0.2, 0.5), (0.5, 1.0), (0.5, 0.7))]
    grid_hy = [dict(pop=a, T_end=b, pm=c) for a, b, c in _product((50, 100), (0.1, 0.2, 0.5), (1.0 / L, 0.05))]
    return {"ga": ("A", grid_ga), "sa": ("B1", grid_sa), "hybrid": ("C", grid_hy)}


def run_tuning(tune_inst, c_budget, n_runs=2, seed=777, verbose=True):
    """Tuning 12 konfigurasi per metode pada instance tuning dengan seed terpisah."""
    B = int(c_budget * tune_inst.L)
    for method, (scn, grid) in make_grids(tune_inst.L).items():
        scores = []
        for cfg in grid:
            f = [run_scenario(tune_inst, scn, B, np.random.default_rng([seed, r]), cfg)["F"] for r in range(n_runs)]
            scores.append(float(np.mean(f)))
        best = grid[int(np.argmin(scores))]
        TUNED[method] = {k: (None if k == "pm" and abs(v - 1.0 / tune_inst.L) < 1e-12 else v)
                         for k, v in best.items()}
        if verbose:
            print(f"tuning {method:<6} terbaik: {TUNED[method]}  (F rata-rata = {min(scores):,.1f})", flush=True)
    return TUNED


def run_experiments(insts, scenarios, n_runs, c_budget, verbose=True):
    rows, traces, sols, sa_infos = [], {}, {}, {}
    total = len(insts) * len(scenarios) * n_runs
    done, t0 = 0, time.time()
    for ii, inst in enumerate(insts):
        B = int(c_budget * inst.L)
        for si, scn in enumerate(scenarios):
            for run in range(n_runs):
                seed = [BASE_SEED, ii, si, run]
                res = run_scenario(inst, scn, B, np.random.default_rng(seed))
                rows.append(dict(instance=inst.name, scenario=scn, run=run, seed=str(seed), budget=B,
                                 **{k: res[k] for k in ("H", "S", "F", "feasible", "evals", "time", "cpu_time",
                                                        "first_feas_evals", "first_feas_time", "ga_feasible",
                                                        "repair_pct", "calib_pct")}))
                traces.setdefault((inst.name, scn), []).append(res["trace"])
                sols[(inst.name, scn, run)] = res["sol"]
                sa_infos[(inst.name, scn, run)] = res["sa_info"]
                done += 1
            if verbose:
                el = time.time() - t0
                print(f"[{done}/{total}] {inst.name} {scn:<2} selesai | {el:5.0f}s | "
                      f"sisa ~ {el / done * (total - done):5.0f}s", flush=True)
    return pd.DataFrame(rows), traces, sols, sa_infos


def summarize(df):
    out = []
    for (ins, scn), g in df.groupby(["instance", "scenario"], sort=False):
        f = g[g.feasible]
        out.append(dict(instance=ins, scenario=scn, feas_rate=g.feasible.mean(),
                        S_best=f.S.min() if len(f) else np.nan, S_mean=f.S.mean() if len(f) else np.nan,
                        S_std=f.S.std(ddof=0) if len(f) else np.nan, F_mean=g.F.mean(),
                        time_mean=g.time.mean(), cpu_mean=g.cpu_time.mean(),
                        first_feas_evals=g.first_feas_evals.median(),
                        ga_fail_rate=(1 - g.ga_feasible.astype(float)).mean() if g.ga_feasible.notna().any() else np.nan))
    return pd.DataFrame(out)


def relative_improvement(summary, hyb="C"):
    rows = []
    for ins, g in summary.groupby("instance", sort=False):
        a = g[g.scenario == "A"].S_mean.values
        h = g[g.scenario == hyb].S_mean.values
        if len(a) and len(h) and a[0] and not np.isnan(a[0]) and not np.isnan(h[0]):
            rows.append(dict(instance=ins, S_GA=a[0], S_hibrida=h[0], perbaikan_relatif=(a[0] - h[0]) / a[0]))
        else:
            rows.append(dict(instance=ins, S_GA=np.nan, S_hibrida=np.nan, perbaikan_relatif=np.nan))
    return pd.DataFrame(rows)


# ============================================================================
# STATISTIK
# ============================================================================

def a12(ref, other):
    x, y = np.asarray(ref, float), np.asarray(other, float)
    return (np.sum(x[:, None] < y[None, :]) + 0.5 * np.sum(x[:, None] == y[None, :])) / (len(x) * len(y))


def holm(pvals):
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m)
    run_max = 0.0
    for rank, idx in enumerate(order):
        run_max = max(run_max, min(1.0, (m - rank) * pvals[idx]))
        adj[idx] = run_max
    return adj


def compare_to_reference(df, ref="C"):
    from scipy import stats
    rows = []
    for ins, g in df.groupby("instance", sort=False):
        x = g[g.scenario == ref].F.values
        part = []
        for scn in g.scenario.unique():
            if scn == ref:
                continue
            y = g[g.scenario == scn].F.values
            try:
                p = stats.mannwhitneyu(x, y, alternative="two-sided").pvalue
            except ValueError:
                p = 1.0
            part.append([ins, scn, np.median(x), np.median(y), p, a12(x, y)])
        if part:
            adj = holm(np.array([r[4] for r in part]))
            for r, a in zip(part, adj):
                rows.append(dict(instance=r[0], pembanding=r[1], median_C=r[2], median_pembanding=r[3],
                                 p_mentah=r[4], p_Holm=a, A12_C_lebih_baik=r[5], signifikan=a < 0.05))
    return pd.DataFrame(rows)


# ============================================================================
# VISUALISASI (disimpan sebagai PNG)
# ============================================================================

COLORS = {"A": "#888780", "B1": "#BA7517", "B2": "#EF9F27", "C": "#185FA5", "C1": "#85B7EB",
          "C2": "#1D9E75", "C3": "#993556", "D1": "#7F77DD", "D2": "#534AB7"}


def _grid_curves(trace_list, B, n=150):
    g = np.linspace(0, B, n)
    Hs, Ss = [], []
    for tr_ in trace_list:
        e, H, S = tr_[:, 0], tr_[:, 1], tr_[:, 2]
        idx = np.searchsorted(e, g, side="right") - 1
        h = np.where(idx >= 0, H[np.clip(idx, 0, None)], np.inf)
        s = np.where(idx >= 0, S[np.clip(idx, 0, None)], np.inf)
        Hs.append(h)
        Ss.append(s)
    return g, np.array(Hs), np.array(Ss)


def make_plots(df, summary, traces, sols, sa_infos, insts, outdir, c_budget):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"figure.dpi": 110, "axes.grid": True, "grid.alpha": 0.25})
    os.makedirs(outdir, exist_ok=True)

    inst_name = insts[min(1, len(insts) - 1)].name
    inst = next(i for i in insts if i.name == inst_name)
    B = int(c_budget * inst.L)

    # konvergensi
    scen = [s for s in ("A", "B1", "B2", "C") if (inst_name, s) in traces]
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.3))
    for s in scen:
        g, H, S = _grid_curves(traces[(inst_name, s)], B)
        feas = (H == 0).mean(0)
        Sf = np.where(H == 0, S, np.nan)
        med = np.nanmedian(Sf, axis=0) if np.isfinite(Sf).any() else np.full(g.shape, np.nan)
        med[feas < 0.5] = np.nan
        ax[0].plot(g, med, label=s, color=COLORS[s], lw=2)
        ax[1].plot(g, feas * 100, label=s, color=COLORS[s], lw=2)
    ax[0].set(title=f"Konvergensi soft cost (median) - {inst_name}", xlabel="Evaluasi", ylabel="S terbaik")
    ax[1].set(title="Persentase run feasible", xlabel="Evaluasi", ylabel="% run")
    for a in ax:
        a.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, f"konvergensi_{inst_name}.png"))
    plt.close(fig)

    # boxplot + feasibility
    g = df[df.instance == inst_name]
    scenarios = list(SCENARIOS.keys())
    data = [g[(g.scenario == s) & g.feasible].S.values for s in scenarios]
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.3), gridspec_kw={"width_ratios": [2.2, 1]})
    bp = ax[0].boxplot([d if len(d) else [np.nan] for d in data], patch_artist=True)
    ax[0].set_xticklabels(scenarios)
    for patch, s in zip(bp["boxes"], scenarios):
        patch.set_facecolor(COLORS[s])
        patch.set_alpha(0.6)
    ax[0].set(title=f"Soft cost akhir (run feasible) - {inst_name}", ylabel="S")
    rate = [g[g.scenario == s].feasible.mean() * 100 for s in scenarios]
    ax[1].bar(scenarios, rate, color=[COLORS[s] for s in scenarios])
    ax[1].set(title="Tingkat feasibility", ylabel="% run H = 0", ylim=(0, 105))
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, f"boxplot_{inst_name}.png"))
    plt.close(fig)

    # heatmap perbaikan relatif
    imp = relative_improvement(summary)
    fig = plt.figure(figsize=(max(5, 1.0 * len(imp)), 2.6))
    vals = imp.perbaikan_relatif.values[None, :] * 100
    im = plt.imshow(vals, cmap="RdYlGn", vmin=-50, vmax=50, aspect="auto")
    plt.xticks(range(len(imp)), imp.instance, rotation=30)
    plt.yticks([0], ["C vs A"])
    for j, v in enumerate(vals[0]):
        plt.text(j, 0, "n/a" if np.isnan(v) else f"{v:.0f}%", ha="center", va="center")
    plt.colorbar(im, label="perbaikan S terhadap GA (%)")
    plt.title("Perbaikan relatif hibrida terhadap GA")
    plt.grid(False)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, "perbaikan_relatif.png"))
    plt.close(fig)

    # jadwal terbaik hibrida + pendinginan
    cands = df[(df.instance == inst_name) & (df.scenario == "C")].sort_values(["feasible", "F"], ascending=[False, True])
    if len(cands):
        best_run = int(cands.iloc[0].run)
        per, room = sols[(inst_name, "C", best_run)]
        st = State(inst, per, room)
        bad = set(st.conflicting_lectures())
        cmap = plt.get_cmap("tab20")
        fig, axes = plt.subplots(1, inst.R, figsize=(4.2 * inst.R, 3.3), squeeze=False)
        days = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"][:inst.D]
        for r in range(inst.R):
            ax = axes[0][r]
            ax.set_xlim(0, inst.D)
            ax.set_ylim(inst.spd, 0)
            ax.set_xticks(np.arange(inst.D) + 0.5)
            ax.set_xticklabels(days)
            ax.set_yticks(np.arange(inst.spd) + 0.5)
            ax.set_yticklabels([f"S{s + 1}" for s in range(inst.spd)])
            ax.grid(False)
            for d in range(inst.D + 1):
                ax.axvline(d, color="#ccc", lw=0.6)
            for s in range(inst.spd + 1):
                ax.axhline(s, color="#ccc", lw=0.6)
            for l in range(inst.L):
                if st.room[l] != r:
                    continue
                c, p = inst.lec_course_l[l], st.per[l]
                d, s = p // inst.spd, p % inst.spd
                ax.add_patch(plt.Rectangle((d + 0.04, s + 0.06), 0.92, 0.88, facecolor=cmap(c % 20), alpha=0.8,
                                           edgecolor="red" if l in bad else "none", lw=2.2 if l in bad else 0))
                ax.text(d + 0.5, s + 0.5, inst.course_names[c], ha="center", va="center", fontsize=8)
            ax.set_title(f"Ruang {r} (kap. {inst.cap[r]})", fontsize=10)
        fig.suptitle(f"{inst.name}: H={st.H}, S={st.S}", y=1.03)
        plt.tight_layout()
        plt.savefig(os.path.join(outdir, f"jadwal_{inst_name}.png"))
        plt.close(fig)

        info = sa_infos.get((inst_name, "C", best_run), [])
        if info:
            fig = plt.figure(figsize=(7, 4))
            for n, inf in enumerate(info, 1):
                k = np.arange(inf["K"])
                plt.semilogy(k, inf["T0"] * inf["alpha"] ** k, lw=2,
                             label=f"elite {n}: T0={inf['T0']:.2f}, alpha={inf['alpha']:.4f}")
            plt.xlabel("Tingkat suhu")
            plt.ylabel("T (skala log)")
            plt.title("Jadwal pendinginan SA per elite (hibrida)")
            plt.legend()
            plt.tight_layout()
            plt.savefig(os.path.join(outdir, f"pendinginan_{inst_name}.png"))
            plt.close(fig)
    return outdir


# ============================================================================
# ALUR UTAMA
# ============================================================================

def prepare_data(data_dir, tightness, sizes, export=True):
    """SELALU bangkitkan ulang data dari kode terbaru (satu-satunya sumber).
    Stempel versi generator ditulis ke manifest.json. Folder hanya dihapus/ditulis
    ketika `export=True` (jangan menghapus data lama saat --no-export)."""
    test, tune = build_dataset(tightness)
    utils = {int(round(u * 100)) for u in UTILS}
    insts = [i for i in test if i.name.split("-")[0] in sizes and int(i.name.split("-")[-1]) in utils]
    if export:
        if os.path.isdir(data_dir):
            shutil.rmtree(data_dir, ignore_errors=True)
        for i in test + tune:
            export_csv(i, os.path.join(data_dir, tightness, i.name))
        os.makedirs(os.path.join(data_dir, tightness), exist_ok=True)
        pd.DataFrame([verify_instance(i) for i in test + tune]).to_csv(
            os.path.join(data_dir, tightness, "ringkasan_instance.csv"), index=False)
        with open(os.path.join(data_dir, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(dict(generator_version=GENERATOR_VERSION, tightness=tightness,
                           sizes=list(sizes), utils=list(UTILS), base_seed=BASE_SEED,
                           n_test=len(test), n_tuning=len(tune)), f, indent=2)
    return insts, test, tune


# ============================================================================
# ITC-2007 (validasi akhir)  --  proses TERPISAH dari data dummy
# ============================================================================

def load_itc(paths=None, folder=None):
    """Muat instance ITC-2007 dari file .ctt (beberapa file atau sebuah folder)."""
    import glob
    files = []
    if paths:
        files += list(paths)
    if folder:
        files += sorted(glob.glob(os.path.join(folder, "*.ctt")))
    insts = []
    for p in files:
        with open(p, "rb") as f:
            raw = f.read()
        try:
            txt = raw.decode("utf-8")
        except UnicodeDecodeError:
            txt = raw.decode("latin-1")
        stem = os.path.splitext(os.path.basename(p))[0]
        # Pakai nama file (comp01) sebagai identitas: cocok dengan itc_best_known.json
        # dan nama resmi ITC-2007. Nama asli di header disimpan di .header_name.
        inst = parse_ctt(txt, name=stem)
        inst.file_stem = stem
        insts.append(inst)
    if not insts:
        raise SystemExit("Tidak ada file .ctt yang ditemukan. Cek --itc / --itc-dir.")
    return insts


def parse_best_map(spec):
    """Solusi terbaik yang diketahui: 'comp01=5,comp02=10' atau file .json / .csv."""
    if not spec:
        return {}
    if os.path.isfile(spec):
        if spec.lower().endswith(".json"):
            with open(spec, encoding="utf-8") as f:
                return {k: float(v) for k, v in json.load(f).items() if not str(k).startswith("_")}
        m = {}
        with open(spec, encoding="utf-8") as f:
            for row in csv.reader(f):
                if len(row) >= 2 and row[0].lower() not in ("instance", "name"):
                    m[row[0].strip()] = float(row[1])
        return m
    m = {}
    for part in spec.split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            m[k.strip()] = float(v)
    return m


def _default_best_path():
    """Lokasi berkas solusi terbaik ITC-2007 bawaan (di samping skrip)."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "itc_best_known.json")


def run_itc_experiments(insts, scenarios, n_runs, c_budget, best_map=None, outdir="results", verbose=True):
    """Jalankan skenario pada instance ITC-2007 dan laporkan selisih ke solusi terbaik diketahui."""
    df, traces, sols, sa_infos = run_experiments(insts, scenarios, n_runs, c_budget, verbose=verbose)
    summ = summarize(df)
    if best_map:
        alias = {i.name: getattr(i, "file_stem", i.name) for i in insts}
        summ["best_known"] = summ["instance"].map(
            lambda n: best_map.get(alias.get(n, n), best_map.get(n, np.nan)))
        summ["gap_S_best"] = summ["S_best"] - summ["best_known"]
    os.makedirs(outdir, exist_ok=True)
    df.to_csv(os.path.join(outdir, "itc_hasil_per_run.csv"), index=False)
    summ.to_csv(os.path.join(outdir, "itc_ringkasan.csv"), index=False)
    if "C" in scenarios:
        compare_to_reference(df, ref="C").to_csv(os.path.join(outdir, "itc_uji_statistik.csv"), index=False)
    return df, summ, traces, sols, sa_infos


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Hibrida GA->SA untuk CB-CTT (Kelompok 5).")
    ap.add_argument("--mode", choices=list(MODES), default="demo")
    ap.add_argument("--tightness", choices=list(TIGHTNESS), default=DEFAULT_TIGHTNESS)
    ap.add_argument("--runs", type=int, default=None, help="override jumlah run per skenario")
    ap.add_argument("--budget", type=int, default=None, help="override c (anggaran = c x |L|)")
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--results-dir", default="results")
    ap.add_argument("--scenarios", default=None, help="daftar skenario dipisah koma, mis. A,C")
    ap.add_argument("--plots", action="store_true", help="hasilkan grafik PNG")
    ap.add_argument("--no-export", action="store_true", help="jangan tulis CSV data dummy")
    ap.add_argument("--tuning", action="store_true", help="jalankan tuning 12 konfigurasi per metode dulu")
    ap.add_argument("--tune-budget", type=int, default=300, help="c untuk tuning (anggaran = c x |L|)")
    ap.add_argument("--tune-runs", type=int, default=2, help="jumlah run per konfigurasi tuning")
    ap.add_argument("--itc", nargs="*", default=None, help="file .ctt ITC-2007 (boleh beberapa)")
    ap.add_argument("--itc-dir", default=None, help="folder berisi *.ctt ITC-2007")
    ap.add_argument("--itc-runs", type=int, default=10, help="jumlah run per skenario pada ITC-2007")
    ap.add_argument("--itc-scenarios", default="A,B1,B2,C", help="skenario untuk ITC-2007")
    ap.add_argument("--itc-best", default=None, help="solusi terbaik diketahui: 'comp01=5,comp02=10' atau file .json/.csv")
    ap.add_argument("--itc-only", action="store_true", help="hanya jalankan ITC-2007 (lewati data dummy)")
    args = ap.parse_args()

    cfg = MODES[args.mode]
    sizes = cfg["sizes"]
    n_runs = args.runs if args.runs is not None else cfg["runs"]
    c_budget = args.budget if args.budget is not None else cfg["c"]
    scenarios = args.scenarios.split(",") if args.scenarios else list(SCENARIOS)
    os.makedirs(args.results_dir, exist_ok=True)

    print(f"=== Hibrida GA->SA CB-CTT | generator v{GENERATOR_VERSION} ===")

    if not args.itc_only:
        print(f"mode={args.mode} sizes={sizes} runs={n_runs} c={c_budget} tightness={args.tightness}")
        print("Membangkitkan ulang data dari kode terbaru (bukan memuat CSV lama)...")
        insts, test, tune = prepare_data(args.data_dir, args.tightness, sizes, export=not args.no_export)
        print(f"{len(insts)} instance uji dipakai; {len(test) + len(tune)} instance ditulis ke '{args.data_dir}/'.")

        print("\nCiri instance yang dipakai:")
        with pd.option_context("display.width", 200, "display.max_columns", 30):
            print(pd.DataFrame([verify_instance(i) for i in insts]).to_string(index=False))

        if args.tuning:
            print("\nMenjalankan tuning (seed terpisah)...")
            tune_inst = next(i for i in tune if i.name == f"tune-{sizes[0]}-75")
            run_tuning(tune_inst, args.tune_budget, args.tune_runs)

        print("\nMenjalankan eksperimen (data dummy)...")
        df, traces, sols, sa_infos = run_experiments(insts, scenarios, n_runs, c_budget)
        summary = summarize(df)
        stat_table = compare_to_reference(df, ref="C") if "C" in scenarios else pd.DataFrame()

        df.to_csv(os.path.join(args.results_dir, "hasil_per_run.csv"), index=False)
        summary.to_csv(os.path.join(args.results_dir, "ringkasan.csv"), index=False)
        if len(stat_table):
            stat_table.to_csv(os.path.join(args.results_dir, "uji_statistik.csv"), index=False)

        print("\n=== Ringkasan data dummy (per instance, per skenario) ===")
        with pd.option_context("display.width", 220, "display.max_columns", 30,
                               "display.float_format", lambda x: f"{x:,.2f}"):
            print(summary.to_string(index=False))
        print("\n=== Perbaikan relatif hibrida (C) terhadap GA (A) ===")
        print(relative_improvement(summary).to_string(index=False))
        if args.plots:
            out = make_plots(df, summary, traces, sols, sa_infos, insts, args.results_dir, c_budget)
            print(f"Grafik disimpan ke '{out}/'.")

    if args.itc or args.itc_dir:
        print("\n=== ITC-2007 (validasi akhir) ===")
        itc = load_itc(args.itc, args.itc_dir)
        itc_scn = args.itc_scenarios.split(",")
        if args.itc_best is None and os.path.isfile(_default_best_path()):
            best_vec = _default_best_path()
            print(f"(memakai solusi terbaik bawaan: {os.path.basename(best_vec)})")
        elif args.itc_best == "known":
            best_vec = _default_best_path()
        else:
            best_vec = args.itc_best
        best_map = parse_best_map(best_vec)
        print(f"{len(itc)} instance ITC: {', '.join(i.name for i in itc)}")
        print(f"skenario={itc_scn} runs={args.itc_runs} c={c_budget}")
        with pd.option_context("display.width", 200, "display.max_columns", 30):
            print(pd.DataFrame([i.summary() for i in itc]).to_string(index=False))
        _, summ_itc, _, _, _ = run_itc_experiments(itc, itc_scn, args.itc_runs, c_budget,
                                                   best_map=best_map, outdir=args.results_dir)
        print("\n=== Ringkasan ITC-2007 ===")
        with pd.option_context("display.width", 220, "display.max_columns", 30,
                               "display.float_format", lambda x: f"{x:,.2f}"):
            print(summ_itc.to_string(index=False))
        print(f"Hasil ITC disimpan ke '{args.results_dir}/itc_*.csv'.")
    elif args.itc_only:
        raise SystemExit("--itc-only dipakai tetapi --itc/--itc-dir tidak diberikan.")

    print("\nSelesai.")


if __name__ == "__main__":
    main()
