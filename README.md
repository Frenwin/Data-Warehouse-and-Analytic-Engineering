# Data Warehouse & Analytics Engineering — Olist

Project belajar end-to-end: dari **database transaksi (OLTP)** e-commerce Olist sampai **dashboard KPI**. Semua langkah
dijalankan di notebook berurutan (`00` → `09`), dan output setiap sel sudah tersimpan, jadi hasilnya bisa dibaca
langsung di GitHub tanpa menjalankan apa pun.

```
CSV Kaggle → olist_seed → oltp (aplikasi) → raw (EL incremental) → dbt: staging → intermediate → marts → Grafana
```

![Star schema](docs/star_schema.png)

---

## Apa yang dipelajari

1. **Desain dulu, baru kode:** business question → KPI → grain → star schema.
2. **Extract–Load incremental** dengan *watermark* `updated_at`: hanya baris yang berubah yang disalin.
3. **Transformasi dengan dbt:** layer staging → intermediate → marts, model incremental, dan test.
4. **Pemodelan dimensional:** fact transaction vs accumulating snapshot, SCD Type 1 vs Type 2, surrogate key, unknown
   member, dan drill-across.
5. **Data quality:** 83 test dbt, rekonsiliasi OLTP vs warehouse, dan *quality gate* sebelum dashboard diperbarui.
6. **Analitik & dashboard:** query SQL untuk 10 business question dan dashboard Grafana dengan user read-only.

---

## Mulai cepat

**Prasyarat:** Docker Desktop, Python 3.12, Git, dan ±10 GB ruang disk (untuk preset data `large`).

```powershell
git clone https://github.com/Frenwin/Data-Warehouse-and-Analytic-Engineering.git
cd Data-Warehouse-and-Analytic-Engineering
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Di Linux/macOS: `python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt`.

Lalu buka folder ini di VS Code atau Jupyter, pilih kernel `.venv`, dan jalankan notebook **berurutan** mulai dari
`notebooks/00_setup_environment.ipynb`. Notebook `00` menyalakan PostgreSQL + Grafana lewat Docker dan mengunduh
dataset Olist langsung dari Kaggle (tanpa login).

> **Laptop dengan RAM kecil?** Di notebook `02`, ganti `build_oltp("large")` menjadi `build_oltp("small")`.
> Preset `small` = 100 ribu order (vs 1,5 juta), dan seluruh alur tetap sama.

| Layanan | Alamat | Login (lab) |
| --- | --- | --- |
| PostgreSQL | `localhost:5437`, database `olist` | `dwh` / `dwh`; read-only `grafana_ro` / `grafana_ro` |
| Grafana | http://localhost:3300 | `admin` / `admin` |

---

## Jalur belajar

Setiap notebook bisa dijalankan ulang dari awal. Kolom **Konsep kunci** adalah hal yang paling penting untuk dipahami
di notebook itu.

| # | Notebook | Konsep kunci | File yang dibahas | Durasi |
| --- | --- | --- | --- | --- |
| 00 | [Setup environment](notebooks/00_setup_environment.ipynb) | Docker, schema per layer, user read-only, unduh dataset | `docker-compose.yml`, `sql/00_init.sql` | ±3 mnt |
| 01 | [Business questions, KPI, grain](notebooks/01_business_questions_kpi_grain.ipynb) | Mulai dari pertanyaan bisnis; setiap keputusan desain dibuktikan dengan data | — | <1 mnt |
| 02 | [OLTP source](notebooks/02_oltp_source_inflated.ipynb) | Sistem sumber yang "hidup"; trigger `updated_at` | `sql/02_oltp_schema.sql`, `sql/03_inflate_oltp.sql` | ±5,5 mnt |
| 03 | [Star schema](notebooks/03_star_schema_design.ipynb) | Fact & dimensi, surrogate key, SCD1/SCD2, unknown member | `models/marts/dim_*.sql` | <1 mnt |
| 04 | [Extract–Load incremental](notebooks/04_extract_load_incremental.ipynb) | Watermark, idempotent, raw append-only | `src/olist_dwh/el.py`, `sql/04_raw_schema.sql` | ±1,5 mnt |
| 05 | [Transformasi dbt](notebooks/05_dbt_transform.ipynb) | Staging → intermediate → marts, model incremental | `dbt/olist_dwh/models/` | ±5 mnt |
| 06 | [Data quality](notebooks/06_data_quality_reconciliation.ipynb) | Generic & singular test, rekonsiliasi, quality gate | `models/*/schema.yml`, `tests/` | ±1 mnt |
| 07 | [Siklus harian](notebooks/07_daily_cycle_simulation.ipynb) | simulate → el → dbt run → dbt test; data buruk tertahan gate | `src/olist_dwh/simulate.py` | ±12 mnt |
| 08 | [Query analitik](notebooks/08_analytics_queries.ipynb) | Query star schema vs OLTP, jawaban BQ1–BQ10 | — | ±2 mnt |
| 09 | [Dashboard Grafana](notebooks/09_grafana_dashboard.ipynb) | Datasource read-only, dashboard-as-code | `grafana/` | <1 mnt |

Dokumen pendamping:

- [TUTORIAL.md](TUTORIAL.md): alur ringkas lewat terminal, satu perintah per langkah.
- [PANDUAN_PENJELASAN.md](PANDUAN_PENJELASAN.md): penjelasan **setiap sel** notebook, setiap file SQL, dan setiap model
  dbt dengan bahasa sederhana.

---

## Konsep inti dalam satu paragraf

**Watermark (EL incremental).** Setiap tabel menyimpan `updated_at` terakhir yang sudah disalin. Run berikutnya hanya
mengambil baris dengan `updated_at` lebih baru, sehingga run pertama = full load dan run tanpa perubahan = 0 baris.
→ [`el.py`](src/olist_dwh/el.py)

**Raw append-only.** Raw tidak pernah di-update; setiap perubahan disimpan sebagai versi baru. Staging mengambil versi
terbaru per key, sedangkan SCD2 memakai semua versi. → [`stg_orders.sql`](dbt/olist_dwh/models/staging/stg_orders.sql)

**SCD Type 2.** Saat customer pindah kota, versi lama ditutup (`valid_to`) dan versi baru dibuka. Order lama tetap
tercatat di kota lama. → [`dim_customer.sql`](dbt/olist_dwh/models/marts/dim_customer.sql)

**Accumulating snapshot.** `fact_order` punya satu baris per order yang **di-update** setiap kali order melewati
milestone (approved → dikirim → diterima). → [`fact_order.sql`](dbt/olist_dwh/models/marts/fact_order.sql)

**Model incremental.** Fact hanya memproses baris yang berubah sejak run terakhir lalu meng-upsert berdasarkan
`unique_key`. → [`fact_order_item.sql`](dbt/olist_dwh/models/marts/fact_order_item.sql)

**Quality gate.** Dashboard boleh diperbarui hanya kalau semua test lulus **dan** GMV di warehouse sama dengan GMV di
OLTP. → [`recon.py`](src/olist_dwh/recon.py)

---

## Siklus harian lewat command line

Setelah notebook `00`–`05` selesai, siklus harian bisa dijalankan dari terminal:

```powershell
$env:PYTHONPATH = "src"
.venv\Scripts\python -m olist_dwh simulate        # aktivitas aplikasi satu hari (--inject-dq untuk data buruk)
.venv\Scripts\python -m olist_dwh el              # extract-load incremental oltp → raw
.venv\Scripts\python -m olist_dwh dbt-run         # dbt run
.venv\Scripts\python -m olist_dwh dbt-test        # dbt test
.venv\Scripts\python -m olist_dwh recon           # rekonsiliasi + quality gate
.venv\Scripts\python -m olist_dwh cycle           # kelima langkah di atas sekaligus
```

---

## Hasil

| Komponen | Hasil (preset `large`) |
| --- | --- |
| OLTP | 1.499.334 order, 1,70 jt item, 1,57 jt payment, 1,48 jt review, 1,41 jt customer unik (2019 s.d. 2026) |
| Extract–Load | Full load 8,8 jt baris ±84 detik; run tanpa perubahan = 0 baris |
| dbt | 9 view staging, 2 intermediate, 4 dimensi (SCD2 `dim_customer`), 3 fact incremental, 1 agregat; full build ±5 menit, incremental harian ±85–95 detik |
| Data quality | 83 test lulus; GMV & jumlah order per bulan OLTP = marts |
| Data buruk (`--inject-dq`) | 4 test gagal → quality gate FAIL → diperbaiki di sumber → PASS |
| OLTP vs star schema | GMV per kategori per bulan ±6 detik vs ±1,5 detik; dari tabel agregat ±20 ms |
| Grafana | 9 panel, user read-only `grafana_ro`, filter `state` |

![Dashboard Grafana](docs/grafana_dashboard.png)

---

## Struktur project

```
├── notebooks/        00–09: seluruh alur, dengan output tersimpan
├── sql/              00_init (schema & role), 01_seed_schema, 02_oltp_schema, 03_inflate_oltp, 04_raw_schema
├── src/olist_dwh/    package Python yang dipanggil notebook: EL, simulator, dbt runner, rekonsiliasi, Grafana, CLI
├── dbt/olist_dwh/    dbt project: models/{staging,intermediate,marts}, tests/, macros/
├── grafana/          provisioning datasource + dashboard JSON
├── docs/             gambar star schema dan screenshot dashboard
├── docker-compose.yml  PostgreSQL 16 (port 5437) + Grafana 11 (port 3300)
└── requirements.txt
```

---

## Kalau ada masalah

| Masalah | Solusi |
| --- | --- |
| Docker belum jalan | Buka Docker Desktop secara manual, lalu jalankan ulang sel Docker di notebook `00`. |
| Port 5437 atau 3300 sudah dipakai | Ubah port di `docker-compose.yml`, lalu set env `DWH_PORT` ke port baru (dibaca oleh `config.py` dan `profiles.yml`). |
| Unduhan Kaggle gagal | Unduh zip dari [halaman dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), simpan sebagai `data/olist.zip`, lalu jalankan ulang sel ekstrak. |
| Ingin mengulang dari nol | `docker compose down -v` (menghapus database), lalu jalankan lagi dari notebook `00`. |
| Selesai belajar | `docker compose down` mematikan container; data tetap tersimpan di volume Docker. |

---

## Catatan desain

- **OLTP dibuat dengan generator SQL.** Data asli hanya 99 ribu order (2016–2018), jadi `sql/03_inflate_oltp.sql`
  menyalin order asli sebagai template ke tanggal 2019 sampai hari ini, lengkap dengan tren, musim, Black Friday,
  inflasi harga, repeat customer, dan customer pindah alamat.
- **Kategori tanpa terjemahan Inggris** memakai nama Portugis (`coalesce(english, portugis, 'unknown')`).
- **Panel GMV harian membaca tabel agregat** `agg_daily_sales` (±20 ms vs ±0,3–1 detik dari fact).
- **Baris yang gagal test disimpan** di schema `dq_audit` sehingga mudah ditelusuri.

---

## Data & lisensi

Dataset: [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
(Kaggle, lisensi CC BY-NC-SA 4.0). Dataset tidak disimpan di repo ini; notebook `00` mengunduhnya otomatis.

Angka analitik di notebook `08` berasal dari data hasil generator. Angka-angka itu membuktikan pipeline dan query
bekerja dengan benar, tetapi tidak menggambarkan kinerja bisnis Olist yang sebenarnya.
