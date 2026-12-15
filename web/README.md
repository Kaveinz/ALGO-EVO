# Visualisasi Web — Hibrida GA→SA untuk CB-CTT (Kelompok 5)

Web (Next.js, static export) yang menampilkan hasil eksperimen dari `hibrida_ga_sa_cbctt.py`.
Python tetap menjadi "mesin"; web hanya membaca JSON hasil ekspor, jadi tidak perlu server Python.

## Menjalankan web (lokal)
```bash
cd web
npm install
npm run dev          # http://localhost:3000
```
Build statis: `npm run build` → folder `out/` (bisa di-host di Vercel / GitHub Pages / `npx serve out`).

## Memperbarui data dari Python
`export_web.py` diletakkan **di folder yang sama** dengan `hibrida_ga_sa_cbctt.py` (folder `ALGO-EVO`).
```bash
cd ALGO-EVO
python export_web.py --mode menengah --out ../web/public/data     # 3 ukuran, 10 run, c=800
python export_web.py --mode penuh    --out ../web/public/data     # sesuai proposal: 30 run, c=4000 (lama)
python export_web.py --mode demo --runs 3 --budget 200 --out ../web/public/data   # uji cepat
python export_web.py --itc-dir instances_itc --out ../web/public/data             # + ITC-2007 resmi (comp01..)
```
`export_web.py` **tidak mengubah** logic di file Python utama: ia memanggil fungsi yang sama (`run_experiments`, `summarize`,
`compare_to_reference`, `run_ga`, `run_sa`, ...). Halaman Replay merekam ulang satu run skenario C dengan seed yang sama,
dan skrip memeriksa bahwa hasilnya identik dengan run di eksperimen (`matchesExperiment`).

## Halaman
| Rute | Isi |
|---|---|
| `/` | Ringkasan masalah, alur hibrida, definisi H/S, daftar instance |
| `/jadwal` | Grid hari × slot, sorot kurikulum/dosen/ruang/course, **GA vs hibrida** berdampingan, tanda pelanggaran H/S |
| `/replay` | Putar proses: fase GA → serah-terima 3 elite → 3 rantai SA (kurva S, H, suhu, jadwal terbaik, jarak Hamming) |
| `/perbandingan` | Tabel ringkasan, boxplot, konvergensi, ablasi (k, keragaman, 20/80–60/40), uji statistik Holm + A12, matriks semua instance |
| `/itc` | Hasil ITC-2007 + solusi terbaik yang diketahui |

Jadwal selalu **dihitung ulang di browser** (`lib/schedule.ts`) dan dicocokkan dengan angka H1–H4/S1–S4 dari Python
(badge "Cocok dengan angka dari Python ✓") sebagai cek silang.

## Struktur
```
web/
  app/               halaman (App Router)
  components/        Timetable, grafik SVG (tanpa library), CompBars, Shell, ThemeToggle
  lib/               tipe data, loader JSON, evaluator jadwal, warna
  public/data/       JSON hasil export_web.py (manifest, stats, itc, instances/*.json)
```
Tema terang/gelap/otomatis ada di pojok kanan atas. Antarmuka berbahasa Indonesia.
