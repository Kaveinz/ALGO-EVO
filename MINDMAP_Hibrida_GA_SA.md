# Mind Map — Hibrida GA → SA untuk CB-CTT (Kelompok 5, Algoritma Evolusi, Univ. Jember)

> Sumber: `KELOMPOK 05 - PROPOSAL ...md`, `Hibrida_GA_SA_CBCTT_v4.ipynb`, `data_dummy_v2/`.

## 1. Inti Proyek (akar)
- **Judul:** Hibrida *Genetic Algorithm* dan *Simulated Annealing* untuk *Curriculum-Based Course Timetabling* (CB-CTT)
- **Jenis hibrida:** External Hybrid **sekuensial** dengan transfer informasi (GA dulu → SA kemudian)
- **Aturan tugas:** Internal = metode disisipkan ke mekanisme AE; External = tiap metode jalan sendiri, disambung lewat hasil/tahapan berurutan
- **Kebaruan (klaim):** bukan metode baru; yang ditekankan = perancangan + evaluasi **terkontrol** transfer elite beragam + kalibrasi suhu awal + analisis sensitivitas pembagian anggaran
- **Bukan perbandingan angka** dengan paper lama (dataset Socha/enrollment beda formulasi); pembanding = antar-skenario internal + solusi terbaik ITC-2007

## 2. Rumusan Masalah & Tujuan
- RM: (1) pemodelan CB-CTT, (2) rancangan hibrida eksternal, (3) besar kontribusi SA vs GA vs SA saja pada anggaran sama, (4) kondisi kapan hibrida unggul/tidak
- Tujuan: formulasi lengkap, implementasi GA→SA, evaluasi feasibility + penalti soft + waktu, ablation elite/keragaman/anggaran/perlakuan infeasible

## 3. Formulasi CB-CTT (ITC-2007, Bab 3.1)
- **Himpunan:** P periode (hari×slot), R ruang (berkapasitas), C course, Q kurikulum, L semua kuliah
- **Representasi solusi:** kromosom = daftar sepanjang |L|; gen ke-l = (periode p, ruang r) → "semua kuliah terjadwal" otomatis terpenuhi
- **Hard constraint (H):** H1 Lectures (kuliah satu course beda periode), H2 RoomOccupancy, H3 Conflicts (kurikulum ATAU dosen sama), H4 Availability
  - H3 menghitung konflik kurikulum + dosen sekaligus; pasangan dapat dihitung sekali
  - pasangan kuliah satu course hanya di H1, tidak diulang di H3
- **Soft constraint (S):** S1 RoomCapacity (1/mhs lebih), S2 MinimumWorkingDays (5/hari kurang), S3 CurriculumCompactness (2/kuliah terisolasi), S4 RoomStability (1/ruang tambahan)
- **Fitness (diminimalkan):** `F(x) = W·H(x) + S(x)`, dengan `W = S_max + 1`
  - S_max = jumlahan batas atas ketat S1+S2+S3+S4 → jaminan: 1 pelanggaran hard tak pernah lebih baik dari solusi feasible apa pun

## 4. Data (Bab 3.2)
- **Dummy buatan (utama):** 9 instance = 3 ukuran × 3 utilisasi U = |L|/(|P|·|R|) → longgar≈60%, sedang≈75%, ketat≈90%
  - Small 10 course / 20×3, Medium 20 course / 25×4, Large 30 course / 30×5
  - Dibuat dari **jadwal feasible tersembunyi** (dijamin ada solusi); unavailability hanya dari periode yang tak dipakai
  - Ada **9 instance uji + 9 instance tuning** (seed terpisah)
  - Ada parameter TIGHTNESS: longgar / sedang / rapat (default notebook = "rapat")
- **Benchmark publik (validasi akhir):** 2–3 instance ITC-2007 (comp01..comp21), diverifikasi validator resmi

## 5. GA — Algoritma Evolusi Utama (Bab 3.3)
- Inisialisasi: periode diizinkan + ruang acak (hindari H4, sebagian H2)
- Seleksi: **turnamen ukuran 3**; Elitisme: **2** individu
- Crossover **per course** (satu course utuh diwarisi satu orang tua) agar struktur course tidak rusak; p_c = 0,8
- Mutasi: ubah periode ATAU ruang satu kuliah; p_m ∈ {1/|L|, 0,05}
- Repair ringan: kuliah bentrok dipindah, maks **R_max = 10** percobaan/kuliah; tiap percobaan = 1 evaluasi
- Berhenti saat anggaran fase GA (B_GA) habis

## 6. SA — Metode Tambahan (Bab 3.4)
- Solusi awal = elite serahan GA
- **Neighbourhood:** N1 pindah 1 kuliah / N2 tukar 2 kuliah (p_n1 acak)
- **Penerimaan:** perbaikan selalu diterima; pemburukan Δ diterima dengan `e^(−Δ/T)`
- **Perlakuan infeasible:**
  - utama *feasible-only*: gerakan yang menaikkan H ditolak → SA tak keluar daerah feasible (keterbatasan diakui)
  - varian *SA-infeasible*: pakai `F'(x)=λ·H(x)+S(x)`, λ ∈ {2·T0, 5·T0, 10·T0}; simpan solusi feasible terbaik
- **Kalibrasi T0 dari solusi serahan:** 100 gerakan acak, ambil ΔS>0 (atau |ΔS| fallback, atau T_min); `T0 = max(T0, T_min)`, `T_min = 2·T_akhir`; biaya 100 eval/elite dibebankan ke anggaran SA
- **Pendinginan sadar anggaran:** L = |L| langkah/suhu, `K = ⌊E/L⌋`, `α = (T_akhir/T0)^(1/(K−1))` → suhu tepat sampai T_akhir saat anggaran habis

## 7. Hibrida & Mekanisme Integrasi (Bab 3.5)
- Alur: populasi awal → **fase GA (B_GA)** → cek feasibility GA → **serah-terima k elite beragam** → kalibrasi T0 → **fase SA (E per elite)** → ambil fitness terbaik
- **Serah-terima:** elite-1 = terbaik; elite berikut = terbaik berikut dengan jarak Hamming ≥ 10% |L| dari semua elite terpilih; k = 3; bila kurang diisi terbaik sisa
- **Pembagian anggaran utama = 40% GA / 60% SA** (skenario C); biaya kalibrasi dikurangi dulu: `E = (B_SA − 100k)/k`
- GA = penjelajah global (menyiapkan beberapa titik awal), SA = penyempurna lokal tiap titik

## 8. Skenario Pengujian (Bab 4.3) — semua anggaran sama
- **A** GA saja · **B1** SA dari acak · **B2** SA dari greedy konstruktif
- **C** Hibrida 40/60, k=3 beragam (usulan) · **C1** k=1 · **C2** k=3 terbaik biasa (tanpa jarak) · **C3** SA-infeasible
- **D1** 20/80 · **D2** 60/40 (sensitivitas pembagian anggaran)
- 1 evaluasi = 1 hitung F penuh (GA/init/repair) atau 1 delta gerakan SA

## 9. Parameter Awal (Bab 3.7)
- Populasi {50, 100} · p_c ∈ {0,7; 0,8; 0,9} · p_m ∈ {1/|L|, 0,05} · turnamen 3 · elitisme 2
- SA: T_akhir 0,2 · langkah/suhu |L| · p_n1 0,5 · λ = 5·T0
- Anggaran total `B = c·|L|`, c awal 4.000 · pembagian 40/60 · k=3, jarak 10% · R_max 10
- Tuning grid 12 konfigurasi **per metode** (GA / SA / Hibrida), seed tuning terpisah

## 10. Metrik, Analisis, Statistik (Bab 4.4–4.5)
- Tingkat feasibility · S best/mean/std · evaluasi & waktu feasible pertama · kurva konvergensi
- Perbaikan relatif `(S_GA − S_hibrida)/S_GA` · waktu CPU · % anggaran GA untuk repair & SA untuk kalibrasi · tingkat gagal feasibility GA
- ITC-2007: selisih ke solusi terbaik diketahui + skor validator
- Uji: Wilcoxon rank-sum (Mann-Whitney) per instance, koreksi **Holm**, ukuran efek **Vargha-Delaney A12**; lintas instance deskriptif saja
- 30 run/konfigurasi (dummy), ≥10 trial (ITC-2007)

## 11. Struktur Implementasi Notebook (67 sel)
- **Sel 1–2**: Konfigurasi — FULL_MODE, SIZES, N_RUNS, C_BUDGET, PARAMS, 9 definisi SCENARIOS
- **Sel 3**: `Instance` (+ `S_max`/`W` ketat), `generate_instance` v1, `to_ctt`/`parse_ctt`, uji `.ctt` (toy)
- **Sel 3 (eval)**: `State` (tabel hitung, `move()` delta H/S), `random_solution`, uji konsistensi delta vs penuh
- **Sel 3b**: pembangkit dummy v2 (`generate_instance_v2`, `build_instances_v2`, `verify_instance`, `export_csv`, `load_cbctt_from_csv`) + katalog nama MK/dosen/ruang
- **Sel 4**: `Tracker` + GA (`repair`, `run_ga`)
- **Sel 5**: SA (`try_move` N1/N2, `calibrate_T0`, `run_sa`, `greedy_construct`)
- **Sel 6**: Hibrida (`select_elites`, `run_hybrid`, `run_scenario`) + uji cepat
- **Sel 6b (opsional, OFF)**: versi "penguatan" (SA cepat, t0_factor, race, R_max=2)
- **Sel 6c**: pembungkus metrik 4.4 (cpu_time, repair_pct, calib_pct)
- **Sel 7**: `build_instances` v1, `run_experiments` (versi A)
- **Sel 7b (penyambung)**: RUN_MODE/TIGHTNESS_MODE, bangkitkan & pasang `INSTANCES`, tulis CSV+.ctt
- **Sel 7c**: `run_experiments` (versi B, dengan metrik) — **EKSEKUSI** di sel berikutnya
- **Sel 8 (opsional)**: tuning grid 12 konfigurasi
- **Sel 9**: statistik (Mann-Whitney, Holm, A12)
- **Sel 10**: visualisasi (konvergensi, boxplot, ablation, sensitivitas, pendinginan, heatmap, jadwal)
- **Sel 11–ekspor**: ITC-2007 (opsional) + simpan CSV hasil

## 12. Temuan yang Terasa "Janggal" (perlu ditinjau)
- **Gradien kesulitan data tidak monoton.** Di `ringkasan_instance.csv`, `konflik_per_course` justru **turun** saat utilisasi naik (Small 3,6 → 2,2 → 0,8). Penyebab: kurikulum hanya dibentuk dari course yang **periodenya saling lepas** pada jadwal tersembunyi; di utilisasi tinggi lebih sulit lepas → anggota kurikulum sedikit → konflik sedikit. Akibatnya instance "ketat" belum tentu lebih sulit secara konflik. `hidden_S` juga naik-turun (61→161→57).
- **Lapisan sel redundan / membingungkan.** `build_instances()` (v1) dihitung di sel 7 lalu **ditimpa** di sel 7b; ada **dua** `run_experiments`; `generate_instance` didefinisikan ulang di sel 7b; `Tracker` disubclass + di-monkeypatch. Berfungsi, tapi rapuh dan mudah salah baca.
- **Kalibrasi T0 tidak dicek terhadap anggaran total.** `calibrate_T0` selalu `tick()` `n_calib` kali tanpa cek `tr.budget`. Pada hibrida k=3 = 300 eval wajib; kalau `B_SA < 300` anggaran bisa terlampaui (aman di c=800/large, berisiko di anggaran sangat kecil).
- **N2 (tukar) bukan swap murni** bila dua kuliah berasal dari course sama / posisi tumpang tindih; perlu cek edge case.
- **`display()`** dipakai di sel 7b → hanya jalan di Colab/IPython, gagal di Python biasa.
- **Default `TIGHTNESS="rapat"`** + `reuse=True` yang menghasilkan efek paradoks di atas; nilai konflik Small-90 (0,8/course) sangat rendah sehingga instance justru ringan.

## 13. Visual (Mermaid)
```mermaid
mindmap
  root((Hibrida GA→SA<br/>CB-CTT))
    Masalah
      NP-hard penjadwalan
      ITC-2007 4 hard + 4 soft
      Kontribusi SA ke GA
    Formulasi
      P,R,C,Q,L
      Gen=(periode,ruang)
      H1..H4
      S1..S4
      F=W·H+S, W=S_max+1
    Data
      Dummy 3x3 util 60/75/90
      Jadwal tersembunyi feasible
      9 uji + 9 tuning
      ITC-2007 comp01..
    GA
      Turnamen 3, elit 2
      Crossover per-course
      Mutasi periode/ruang
      Repair R_max=10
      Budget B_GA
    SA
      N1 pindah / N2 tukar
      e^-Δ/T
      feasible-only / infeasible
      Kalibrasi T0
      Pendinginan sadar anggaran
    Hibrida
      Eksternal sekuensial
      k=3 elite beragam Hamming
      Kalibrasi dari serahan
      Split 40/60
    Skenario
      A B1 B2
      C C1 C2 C3
      D1 D2
    Analisis
      Wilcoxon/Mann-Whitney
      Holm
      A12
      Konvergensi+CPU
    Temuan janggal
      Gradien util tidak monoton
      Sel/lapisan redundan
      Kalibrasi lewat budget
```
