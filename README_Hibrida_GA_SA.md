# Hibrida GA -> SA untuk CB-CTT (Kelompok 5)

Implementasi Python murni (bukan notebook) dari proposal
*Hibrida Genetic Algorithm dan Simulated Annealing untuk Curriculum-Based Course Timetabling*.

## Berkas
- `hibrida_ga_sa_cbctt.py` — mesin utama (data, GA, SA, hibrida, eksperimen, statistik, grafik).
- `export_web.py` — mengekspor hasil eksperimen ke JSON untuk web (memakai fungsi yang sama).
- `requirements.txt` — dependensi Python (`numpy`, `pandas`, `scipy`, `matplotlib`).
- `data/` — data dummy yang **selalu dibangkitkan ulang** dari kode terbaru (CSV + `.ctt`).
  `data/manifest.json` mencatat versi generator, jadi tidak mungkin memakai data lama.
- `instances_itc/` — 3 instance ITC-2007 asli (`comp01`, `comp08`, `comp18`) untuk validasi.
- `results/` — keluaran eksperimen (`hasil_per_run.csv`, `ringkasan.csv`, `uji_statistik.csv`, dan `itc_*.csv`).
- `web/` — aplikasi Next.js (static export) yang menampilkan hasil dari `web/public/data/*.json`.
- `MINDMAP_Hibrida_GA_SA.md` — mind map desain & temuan.

## Cara menjalankan
Butuh **Python 3.7+** (diuji pada 3.13.1).
```bash
python -m pip install -r requirements.txt             # sekali saja
python hibrida_ga_sa_cbctt.py --mode demo             # cepat, Small saja
python hibrida_ga_sa_cbctt.py --mode menengah         # 3 ukuran, 10 run, c=800 (dipakai sekarang)
python hibrida_ga_sa_cbctt.py --mode penuh            # protokol proposal: 30 run, c=4000
python hibrida_ga_sa_cbctt.py --mode penuh --plots     # + grafik PNG
python hibrida_ga_sa_cbctt.py --mode menengah --tuning # tuning 12 konfigurasi dulu
```

Opsi berguna:
- `--runs N`, `--budget C` — override jumlah run dan anggaran (`anggaran = C x |L|`).
- `--scenarios A,C` — jalankan sebagian skenario saja.
- `--tightness santai|padat|sangat_padat` — kerapatan/realisme data dummy.
- `--no-export` — jangan menulis CSV data dummy.
- `--tune-runs`, `--tune-budget` — setelan tuning.

> Catatan: `--mode penuh` (9 instance x 9 skenario x 30 run x c=4000) bisa berjalan
> sangat lama. Mulai dari `demo`, lalu `menengah`.

## ITC-2007 (validasi akhir)
Data dummy adalah **eksperimen utama**; ITC-2007 dijalankan sebagai **validasi terpisah**
(tidak mencampuri alur dummy). Tiga instance asli sudah disertakan di `instances_itc/`
(`comp01`, `comp08`, `comp18`); `comp01..comp21` lainnya bisa diunduh dari situs ITC-2007.
```bash
# jalankan dummy DAN ITC
python hibrida_ga_sa_cbctt.py --mode menengah --itc-dir instances_itc

# hanya ITC + laporkan selisih ke solusi terbaik (itc_best_known.json)
python hibrida_ga_sa_cbctt.py --itc-only --itc-dir instances_itc \
  --itc-runs 10 --itc-scenarios A,B1,B2,C --budget 800 --itc-best known
```
Opsi: `--itc-runs` (default 10), `--itc-scenarios` (default `A,B1,B2,C`),
`--itc-best` (`known` = pakai `itc_best_known.json`, atau `nama=skor` dipisah koma,
atau file `.json`/`.csv`). Bila `--itc-best` tidak diisi dan `itc_best_known.json` ada,
berkas itu otomatis dipakai. Nama instance memakai nama file (`comp01`); nama asli di
header `.ctt` disimpan di `Instance.header_name`.

Berkas bawaan:
- `itc_best_known.json` — solusi terbaik ITC-2007 yang diketahui (acuan Hao & Benlic 2011;
  bisa diperbarui). Kunci berawalan `_` diabaikan.
- `instances_itc/` — `comp01.ctt`, `comp08.ctt`, `comp18.ctt`.

Keluaran ITC: `results/itc_ringkasan.csv` (kolom `best_known` dan `gap_S_best`),
`results/itc_hasil_per_run.csv`, `results/itc_uji_statistik.csv`.
> Skor akhir tetap sebaiknya diverifikasi dengan **validator resmi ITC-2007**.

## Web (Next.js)
Web hanya membaca JSON hasil ekspor; Python tetap mesinnya.
```bash
python export_web.py --mode menengah --out web/public/data    # data dummy + ITC
cd web && npm install && npm run dev                          # http://localhost:3000
npm run build                                                 # static export -> web/out/
```
Butuh **Node.js >= 20.9** (Next 16). Halaman: `/` ringkasan, `/jadwal`, `/replay`,
`/perbandingan`, `/itc`. Loader ada di `web/lib/data.tsx`, dan jadwal dihitung ulang di
`web/lib/schedule.ts` lalu dicocokkan dengan angka Python (badge "Cocok dengan angka dari Python").

## Skenario (tabel 4.3)
| Kode | Konfigurasi |
|---|---|
| A | GA saja |
| B1 / B2 | SA dari solusi acak / konstruktif (greedy) |
| C | Hibrida 40/60, k=3 elite beragam (usulan) |
| C1 / C2 | Hibrida k=1 / k=3 terbaik biasa |
| C3 | Hibrida SA-infeasible |
| D1 / D2 | Hibrida 20/80 dan 60/40 |

## Perbaikan dibanding notebook `Hibrida_GA_SA_CBCTT_v4.ipynb`
1. **Satu sumber data.** Generator lama dihapus; data selalu dibangkitkan ulang
   (tidak pernah memuat CSV lama) -> memperbaiki masalah "nyangkut di data dummy lama".
2. **Tanpa sel/lapisan redundan**: satu `Instance`, satu `run_experiments`,
   satu `run_scenario`; metrik 4.4 diintegrasikan ke `Tracker` (tanpa monkeypatch).
3. **Kalibrasi T0 menghormati anggaran total** (evaluasi yang benar-benar terpakai).
4. **N2 tidak lagi menukar dua kuliah dari course yang sama.**
5. **Tanpa `display()`** (jalan di luar Colab); grafik disimpan sebagai PNG.
6. Generator dirapikan (ukuran kurikulum & beban dosen dibatasi) agar tingkat
   kesulitan lebih terkendali; batasan soft (kapasitas ruang S1, minimum hari S2,
   dsb.) dibuat bertekanan agar soft cost non-trivial dan menyebar, bukan ~0-2.
   Kerapatan diatur per `TIGHTNESS` (santai/padat/sangat_padat).

## Catatan ciri data
Kesulitan instance naik seiring utilisasi karena **slot (periode x ruang) makin sempit**
(lihat `free_cells` di `data/<tightness>/ringkasan_instance.csv`). Soft cost kini
non-trivial dan menyebar (bukan ~0-2): pada mode demo `S_mean` berkisar puluhan
(Small-60) sampai ratusan (Small-75/90). Kolom `S1cap`/`S2days`/`S3comp`/`S4stab`
menunjukkan batas atas tiap komponen soft; pada data ini **S1 (kapasitas ruang)**
umumnya dominan — ini wajar karena ruang memang sempit (bandingkan ITC `comp05`).

Kerapatan/realisme diatur lewat `TIGHTNESS` (lihat komentar di skrip):
`--tightness santai|padat|sangat_padat`. Semakin "padat", kapasitas ruang makin ketat
(`cap_lo`/`cap_hi`), kelas makin besar (`students_hi`), dan konflik makin padat.
Kapasitas ruang & ukuran kelas **ditetapkan per ukuran** (sama untuk 60/75/90%),
sehingga kesulitan naik **monoton** terhadap utilisasi (60 < 75 < 90).
Turunkan `students_hi` / naikkan `cap_lo` bila ingin data lebih longgar.

`konflik_per_course` bisa menurun pada utilisasi tinggi — sifat struktural
(kurikulum hanya memuat course yang periodenya saling lepas), bukan bug. Nilai
instance lewat `free_cells` + `utilization`, bukan hanya jumlah konflik.

## Reproduksibilitas
Seed tiap run = `[BASE_SEED, indeks_instance, indeks_skenario, run]` dan dicatat di
`hasil_per_run.csv`. Menjalankan ulang perintah yang sama menghasilkan `H`, `S`, `F`,
`evals`, dan `first_feas_evals` yang identik (yang berbeda hanya waktu dinding
`time_mean`/`cpu_mean`). `export_web.py` memakai fungsi dan seed yang sama, sehingga
angka di web identik dengan `results/`.

## Catatan protokol
Hasil yang tersimpan memakai `--mode menengah` (10 run, c=800). Protokol penuh proposal
(30 run, c=4000) belum dijalankan, dan `--tuning` belum dieksekusi (parameter masih nilai
awal). Gap ITC di atas belum diverifikasi dengan validator resmi ITC-2007.
