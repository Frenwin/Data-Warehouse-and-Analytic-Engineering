# Panduan Menjelaskan Notebook & SQL — Modul 9

Panduan ini menjelaskan apa yang terjadi di setiap sel kode notebook 00–09, setiap file SQL di `sql/`, dan setiap model
dbt. Bahasanya sengaja dibuat seperti kalimat yang bisa langsung diucapkan di video.

**Cara membaca nomor sel:** "Sel 1, Sel 2, …" adalah urutan **sel kode** dari atas, tanpa menghitung sel markdown.
Angka `[n]` di kiri sel Jupyter bisa berbeda. Kolom **Kode** berisi potongan baris pertama supaya selnya mudah dikenali.

---

## Pola kode yang selalu muncul (jelaskan sekali saja di awal video)

| Pola | Artinya |
| --- | --- |
| Sel pertama: `import ...` + `sys.path.insert(0, ".../src")` | Menyiapkan library dan memberi tahu Python letak package project `src/olist_dwh`. Cukup bilang "sel persiapan". |
| `query("""select ...""")` | Menjalankan SQL ke PostgreSQL; hasilnya tampil sebagai tabel (pandas DataFrame). |
| `run_sql_file("xx.sql")` | Menjalankan satu file SQL dari folder `sql/`. |
| `dbt("run", ...)` / `dbt("test")` | Menjalankan perintah dbt seperti di terminal; log-nya tampil di output sel. |
| `run_results()` | Membaca ringkasan hasil perintah dbt terakhir: model/test apa, status, durasi, jumlah baris. |
| `fig, ax = plt.subplots(...)` | Membuat grafik. Jelaskan isi grafiknya saja, bukan kodenya. |

---

## Notebook 00 — Setup Environment

**Pembuka:** "Kita siapkan semua alat: Python, database, Grafana, lalu mengunduh data Olist langsung dari Kaggle."

| Sel | Kode | Apa yang dilakukan |
| --- | --- | --- |
| 1 | `%pip install -r requirements.txt` | Memasang dbt, psycopg (driver PostgreSQL), pandas, dan matplotlib ke venv. |
| 2 | `import sys, platform ...` | Mencetak versi Python dan library, sebagai bukti lingkungan sudah benar. |
| 3 | `infra.ensure_docker()` | Mengecek Docker sudah jalan; kalau belum, Docker Desktop dibuka otomatis. |
| 4 | `infra.compose("up", "-d")` | Menyalakan dua container dari `docker-compose.yml`: PostgreSQL dan Grafana. Lalu menunggu sampai database siap menerima koneksi. |
| 5 | `run_sql_file("00_init.sql")` | Membuat schema per layer dan user read-only. SQL di bawahnya membaca katalog `pg_namespace` untuk membuktikan ke-7 schema sudah ada. |
| 6 | `select rolname ... from pg_roles` | Menampilkan dua user: `dwh` (pemilik) dan `grafana_ro`. Kolom `rolconfig` membuktikan `grafana_ro` dikunci read-only dan hanya melihat schema `marts`. |
| 7 | `subprocess.run(["curl", ...])` | Mengunduh zip dataset (±45 MB) langsung dari Kaggle tanpa login. Perintahnya sama dengan tombol *Download → cURL* di halaman dataset. Kalau zip sudah ada, unduhan dilewati. |
| 8 | `zipfile.ZipFile(...).extractall(...)` | Mengekstrak zip ke `data/olist`, lalu menampilkan 9 CSV beserta ukurannya: satu file = satu tabel. |
| 9 | `pd.read_csv(... nrows=5)` | Mengintip 5 baris pertama `olist_orders_dataset.csv`: satu baris = satu order, dengan waktu setiap milestone. |
| 10 | `load_seed()` | Membuat tabel `olist_seed.*` (`sql/01_seed_schema.sql`) dan memuat 9 CSV dengan perintah `COPY`. Output: jumlah baris per tabel. |
| 11 | `select min(...), max(...) from olist_seed.orders` | Mengecek rentang data asli: order pertama (2016-09), order terakhir (2018-10), total order (99.441). |

**Penutup:** "Database dan data mentah siap. Sebelum menulis pipeline, kita desain dulu apa yang mau dijawab."

---

## Notebook 01 — Business Questions, KPI, Grain

**Pembuka:** "Warehouse dimulai dari pertanyaan bisnis, bukan dari tabel. Setiap keputusan desain kita buktikan dengan data."

| Sel | Kode | Apa yang dilakukan |
| --- | --- | --- |
| 1 | `import ...` | Persiapan. |
| 2 | `bq = pd.DataFrame([...])` | Menuliskan 10 business question beserta stakeholder-nya sebagai tabel. Belum ada SQL. |
| 3 | `bq_sources = ...` | Memetakan setiap BQ ke tabel OLTP yang dibutuhkan. Poin: BQ2 butuh 4 tabel sekaligus. |
| 4 | `kpi = pd.DataFrame([...])` | Mendefinisikan 13 KPI: nama, rumus, kolom sumber, BQ yang dijawab. |
| 5 | `coverage = ... assert` | Pengecekan otomatis: setiap BQ harus dijawab minimal satu KPI. Kalau ada yang kosong, sel ini error. |
| 6 | `sum(i.price) ... sum(i.freight_value)` | **SQL:** menjumlahkan harga barang dan ongkir untuk order yang tidak batal, lalu menghitung ongkir sebagai % dari GMV (±16–17%). Bukti bahwa definisi "GMV tanpa ongkir" harus disepakati. |
| 7 | `with by_customer_id as (...), by_unique_id as (...)` | **SQL:** menghitung repeat rate dua kali, sekali per `customer_id` dan sekali per `customer_unique_id`. `count(*) filter (where n_orders >= 2)` artinya "hitung yang ordernya ≥ 2". Hasil: `customer_id` selalu 0%, jadi harus memakai `customer_unique_id`. |
| 8 | `select o.order_status, count(*) ...` | **SQL:** distribusi 8 status order beserta nilainya. `sum(count(*)) over ()` adalah window function untuk total keseluruhan, dipakai menghitung persentase. Kolom terakhir menandai status mana yang masuk GMV. |
| 9 | `grain = pd.DataFrame([...])` | Menuliskan grain 3 fact table dalam satu kalimat masing-masing. |
| 10 | `with per_order as (... count(distinct ...))` | **SQL:** per order dihitung jumlah item, kategori, dan seller. Hasil: ada order berisi beberapa kategori/seller, jadi penjualan harus di grain item. |
| 11 | `distinct on (order_id) ... union all` | **SQL:** rata-rata review dihitung dua cara: benar (1 review per order) dan salah (review ditempel ke setiap item). `distinct on` mengambil satu review terbaru per order. Hasilnya berbeda, jadi review harus di grain order. |
| 12 | `count(order_approved_at) ...` | **SQL:** per status dihitung berapa kolom milestone yang sudah terisi. `count(kolom)` hanya menghitung yang tidak NULL. Bukti milestone terisi bertahap, jadi `fact_order` harus bisa di-update. |
| 13 | `with multi as (... having count(*) > 1)` | **SQL:** menghitung order dengan beberapa pembayaran, lalu membandingkan total bayar yang benar vs kalau payment di-join ke item. Hasil join lebih besar (terduplikasi), jadi payment punya fact sendiri. |
| 14 | `findings = {}` | **SQL:** 10 query kecil untuk mencari keanehan data: `review_id` ganda, produk tanpa kategori, customer pindah kota, order delivered tanpa tanggal, dan lain-lain. Setiap temuan menjadi aturan di staging, dimensi, atau test. |
| 15 | `from information_schema.columns where ... '%lenght%'` | **SQL:** membuktikan ada kolom salah eja (`product_name_lenght`) yang nanti diperbaiki di staging. |
| 16 | `trace = pd.DataFrame([...])` | Matriks keterlacakan: BQ → KPI → fact → kolom. Setiap kolom star schema punya alasan. |

**Penutup:** "Desainnya sudah jelas dan terbukti. Sekarang kita butuh sistem sumber yang hidup."

---

## Notebook 02 — OLTP Source (Inflated)

**Pembuka:** "Data asli berhenti di 2018. Kita bangun database aplikasi toko yang datanya sampai hari ini, ±1,5 juta order."

| Sel | Kode | Apa yang dilakukan |
| --- | --- | --- |
| 1 | `print("preset :", PRESETS)` | Persiapan, sekaligus mencetak pilihan ukuran (small/medium/large) dan parameter generator (pertumbuhan, repeat, pindah alamat, inflasi harga). |
| 2 | `build_oltp("large")` | Menjalankan `sql/02_oltp_schema.sql` (buat tabel) lalu `sql/03_inflate_oltp.sql` (isi data). Output: durasi setiap statement SQL. Lihat penjelasan kedua file di bagian **File SQL**. |
| 3 | `table_counts("oltp")` | Jumlah baris setiap tabel OLTP hasil build. |
| 4 | `select ... from sim.build_params` | Parameter build yang tersimpan, termasuk `as_of` (waktu build) yang nanti dipakai simulator. |
| 5 | `yearly = query("""with o as ..., gmv as ...""")` | **SQL:** per tahun dihitung jumlah order, GMV, AOV, dan % batal. Pandas lalu menambah pertumbuhan YoY. Poin: order tumbuh ±18%/tahun, AOV naik karena inflasi. |
| 6 | `daily = query(...)` + grafik | **SQL:** jumlah order per hari, lalu digambar dengan garis rata-rata 28 hari. Tunjukkan tren naik, pola mingguan, dan lonjakan Black Friday. |
| 7 | `count(*) filter (where ... - interval '30 days')` | **SQL:** distribusi status order dan berapa yang terjadi di 30 hari terakhir. Order baru yang belum `delivered` adalah order yang sedang berjalan. |
| 8 | `with per_person as (...)` | **SQL:** per orang (`customer_unique_id`) dihitung jumlah order dan jumlah alamat berbeda. Hasil: repeat rate dan jumlah customer pindah alamat (bahan SCD2). |
| 9 | `checks = query(...)` | **SQL:** 6 pengecekan integritas dalam satu query: order tanpa customer, harga ≤ 0, tanggal terima < tanggal beli, status asing, order di masa depan. Semuanya harus 0 (kecuali `review_id` ganda yang memang meniru data asli). |
| 10 | `with items as (...), pays as (...)` | **SQL:** membandingkan total item + ongkir dengan total pembayaran. Selisihnya kecil dan berasal dari data asli (voucher, pembulatan). |
| 11 | `sample_order = query(...)` | **SQL:** mengambil satu order delivered dengan 2 item dan 2 pembayaran, lalu menampilkan isinya di 4 tabel (order, item, payment, review). Bagus untuk menunjukkan bentuk data OLTP yang ternormalisasi. |

**Penutup:** "Sumber data siap. Berikutnya kita desain bentuk warehouse-nya."

---

## Notebook 03 — Star Schema

**Pembuka:** "Dari grain tadi kita tentukan dimensi dan fakta, lalu kita gambar star schema-nya."

| Sel | Kode | Apa yang dilakukan |
| --- | --- | --- |
| 1 | `import ...` | Persiapan. |
| 2 | `draw_star_schema(...)` | Menggambar diagram star schema dan menyimpannya ke `docs/star_schema.png`. Jelaskan dari tengah (fact) ke luar (dimensi). |
| 3 | `detail = pd.DataFrame([...])` | Tabel detail setiap tabel star schema: tipe, key, kolom, catatan. |
| 4 | `print(... dim_customer.sql)` | Menampilkan isi model SCD2. Lihat penjelasan `dim_customer.sql` di bagian **Model dbt**. |
| 5 | `print(... dim_date.sql)` | Menampilkan model `dim_date` yang dibuat dari `generate_series` (deret tanggal 2016–2030), bukan dari OLTP. |
| 6 | `models = sorted(...)` | Peta semua model dbt per layer dan materialisasinya (view, table, incremental). |

**Penutup:** "Desain target sudah ada. Sekarang kita pindahkan datanya, mulai dari extract–load."

---

## Notebook 04 — Extract–Load Incremental

**Pembuka:** "Kita salin data dari OLTP ke `raw`, tetapi hanya baris yang berubah sejak terakhir diambil."

| Sel | Kode | Apa yang dilakukan |
| --- | --- | --- |
| 1 | `import ...` | Persiapan. |
| 2 | `print(... 04_raw_schema.sql)` | Menampilkan file pembuat schema raw. Lihat penjelasan `04_raw_schema.sql` di bagian **File SQL**. |
| 3 | `el.reset_raw()` | Mengosongkan raw dan mengembalikan semua watermark ke 1900-01-01, supaya demo bisa diulang dari nol. |
| 4 | `run1 = el.run_el()` | **Run pertama.** Karena watermark 1900, semua baris OLTP tersalin (full load). Output: jumlah baris per tabel. |
| 5 | `compare = query(... query_to_xml ...)` | **SQL:** menghitung jumlah baris tiap tabel di `oltp` dan `raw` lalu membandingkannya. `query_to_xml` hanya trik agar satu query bisa menghitung 9 tabel berbeda. Kolom `sama` harus True semua. |
| 6 | `el.watermarks()` | Watermark kini bergeser ke waktu run tadi. |
| 7 | `run2 = el.run_el()` | **Run kedua tanpa perubahan:** 0 baris. Inilah idempotent. |
| 8 | `update oltp.orders set order_status = 'delivered' ...` | Meniru aplikasi: satu order diubah menjadi delivered. Trigger otomatis mengisi `updated_at = now()`. Run EL berikutnya hanya mengambil 1 baris itu. |
| 9 | `select ... from raw.orders where order_id = ...` | **SQL:** order tadi kini punya **dua versi** di raw (shipped dan delivered). Versi lama tidak dihapus. |
| 10 | `el.run_log(last_n_runs=3)` | Log setiap run: tabel, watermark dari–ke, jumlah baris, durasi. |
| 11 | `table_counts("raw")` | Ukuran raw setelah semua run. |

**Penutup:** "Raw menyimpan semua versi. Sekarang dbt mengubahnya menjadi star schema."

---

## Notebook 05 — Transformasi dengan dbt

**Pembuka:** "dbt menjalankan file SQL secara berurutan: staging, intermediate, lalu marts."

| Sel | Kode | Apa yang dilakukan |
| --- | --- | --- |
| 1 | `import ...` | Persiapan. |
| 2 | `dbt("--version")` | Versi dbt-core dan adapter dbt-postgres. |
| 3 | `dbt("deps")` | Mengunduh package `dbt_utils` (dipakai untuk beberapa test). |
| 4 | `dbt("debug")` | Mengecek `profiles.yml` dan koneksi ke database: semua harus "OK". |
| 5 | `dbt("parse")` + manifest | dbt membaca semua model dan menyusun urutan (DAG) dari `ref()` dan `source()`. Tabel output: setiap model dan parent-nya. |
| 6 | `print(... stg_orders.sql)` | Menampilkan contoh model staging. Lihat penjelasan `stg_orders.sql` di bagian **Model dbt**. |
| 7 | `dbt("run", "--select", "staging")` | Membangun 9 view staging. |
| 8 | `select ... from raw.orders union all ... stg_orders` | **SQL:** di raw jumlah baris > jumlah order unik (ada versi ganda), di staging keduanya sama. Bukti dedup bekerja. |
| 9 | `select category_name_pt, category_name_en ...` | **SQL:** contoh hasil terjemahan kategori, termasuk kategori tanpa terjemahan yang memakai nama Portugis dan produk tanpa kategori (`unknown`). |
| 10 | `from information_schema.columns ... stg_products` | **SQL:** daftar kolom `stg_products`: kolom salah eja sudah diperbaiki menjadi `product_name_length`. |
| 11 | `dbt("run", "--select", "intermediate")` | Membangun 2 view intermediate. **SQL** di bawahnya menghitung jumlah order dengan payment, order dengan >1 payment, dan order dengan review. |
| 12 | `dbt("run", "--select", "dim_date", ...)` | Membangun 4 dimensi. `--full-refresh` artinya dibangun ulang dari nol. |
| 13 | `count(*) - count(distinct customer_unique_id)` | **SQL:** jumlah baris `dim_customer` vs customer unik. Selisihnya adalah versi tambahan dari SCD2. |
| 14 | `having count(*) >= 3` | **SQL:** mencari satu customer dengan ≥ 3 versi lalu menampilkan riwayatnya: kota, `valid_from`, `valid_to`, `is_current`. Ceritakan sebagai "riwayat pindah alamat". |
| 15 | `dbt("run", "--select", "fact_order_item", ...)` | Membangun fact penjualan. |
| 16 | `dbt("run", "--select", "fact_order", "fact_order_payment", ...)` | Membangun fact order dan fact payment. |
| 17 | `dbt("run", "--select", "agg_daily_sales")` | Membangun tabel agregat harian untuk dashboard. |
| 18 | `table_counts("marts")` | Ukuran setiap tabel star schema. |
| 19 | `from pg_indexes where schemaname = 'marts'` | **SQL:** daftar index yang dibuat dbt (dari `config(indexes=...)` di setiap model). |
| 20 | `from information_schema.role_table_grants` | **SQL:** bukti `grafana_ro` hanya punya hak `SELECT` di setiap tabel marts. |
| 21 | `count(*) filter (where delivered_date_sk = -1)` | **SQL:** per status dihitung order yang tanggal terimanya masih unknown (`-1`). Order yang belum sampai memakai `-1`, bukan NULL. |
| 22 | `join marts.dim_customer c using (customer_sk) where ...` | **SQL:** order-order dari customer yang pindah tadi. Setiap order menunjuk ke kota yang berlaku saat order dibuat. |
| 23 | `... where product_sk = '-1' union all ...` | **SQL:** berapa baris fact yang jatuh ke unknown member. Angkanya harus 0 atau sangat kecil. |

**Penutup:** "Star schema sudah terbentuk. Pertanyaannya: apakah angkanya benar? Itu tugas data quality."

---

## Notebook 06 — Data Quality & Rekonsiliasi

**Pembuka:** "Setiap `dbt run` harus diikuti `dbt test`. Dashboard hanya boleh diperbarui kalau semuanya lulus."

| Sel | Kode | Apa yang dilakukan |
| --- | --- | --- |
| 1 | `import ...` | Persiapan. |
| 2 | `schema_yml = ...` | Menampilkan contoh definisi test di `schema.yml` untuk `fact_order_item`: `unique`, `not_null`, `relationships`, `accepted_values`, `expression_is_true`. |
| 3 | `for f in (DBT_DIR / "tests").glob("*.sql")` | Menampilkan 5 singular test. Lihat penjelasan folder `tests/` di bagian **Model dbt**. |
| 4 | `rc = dbt("test", check=False)` | Menjalankan semua test (83). `check=False` agar notebook tidak berhenti kalau ada yang gagal. |
| 5 | `def classify(...)` | Mengelompokkan 83 test per jenis lalu menghitung jumlah lulus/gagal per jenis. |
| 6 | `tests.sort_values("seconds")` | 15 test paling lama. Poin: test rekonsiliasi paling berat karena membaca OLTP dan marts sekaligus. |
| 7 | `monthly_reconciliation()` | Menghitung GMV dan jumlah order **per bulan** langsung dari OLTP dan dari marts, lalu selisihnya. Semua selisih harus 0. |
| 8 | `totals_reconciliation()` | Perbandingan total beberapa metrik kunci OLTP vs marts. |
| 9 | `quality_gate(...)` | Gate: PASS hanya kalau semua test lulus **dan** rekonsiliasi cocok. |
| 10 | `from information_schema.tables where table_schema = 'dq_audit'` | **SQL:** setiap test punya tabel di `dq_audit` untuk menyimpan baris yang gagal. Saat semua lulus, tabelnya kosong. |

**Penutup:** "Pipeline lolos pada kondisi awal. Tapi data terus berubah setiap hari; mari kita uji."

---

## Notebook 07 — Siklus Harian

**Pembuka:** "Satu hari kerja pipeline: simulate → el → dbt run → dbt test. Kita jalankan tiga hari: normal, data buruk, perbaikan."

| Sel | Kode | Apa yang dilakukan |
| --- | --- | --- |
| 1 | `def snapshot_open_orders()`, `def facts_for(...)` | Persiapan plus dua fungsi bantu: menghitung order yang masih berjalan, dan melihat baris `fact_order` untuk order tertentu. |
| 2 | `before_open = snapshot_open_orders()` | Kondisi awal: berapa order per status yang masih berjalan dalam 60 hari terakhir. |
| 3 | `simulate.simulate(n_orders=1200, ...)` | **Hari 1.** Aplikasi berjalan satu hari: order baru, status bergerak, review masuk, customer pindah, kategori dikoreksi. Output: ringkasan jumlah per aktivitas. |
| 4 | `el1 = el.run_el()` | EL hanya mengambil baris yang berubah hari itu, bukan jutaan baris. |
| 5 | `delivered_ids = ...; facts_for(...)` | Ambil 3 order yang baru diterima. Di `fact_order` statusnya **masih `shipped`** karena dbt belum dijalankan. |
| 6 | `dbt("run")` | dbt incremental: fakta hanya memproses baris dengan `updated_at` baru. Catat durasinya. |
| 7 | `fact_after = facts_for(delivered_ids)` | Order yang sama kini `delivered`, lengkap dengan lama kirim dan flag terlambat. |
| 8 | `count(*), count(distinct order_id) from marts.fact_order` | **SQL:** jumlah baris = jumlah order unik. Baris di-update, bukan ditambah (accumulating snapshot). |
| 9 | `mover = simulate.last_events("address_change", 1)` | Ambil satu customer yang baru pindah, lalu **SQL** menampilkan versinya di `dim_customer`: versi baru muncul. |
| 10 | `select f.order_id, ... kota_saat_order` | **SQL:** order lama customer itu tetap di kota lama, order baru di kota baru. Inilah SCD2. |
| 11 | `fix = simulate.last_events("category_fix", 1)` | **SQL:** produk yang kategorinya dikoreksi. Seluruh penjualan historisnya ikut pindah ke kategori baru. Inilah SCD1. |
| 12 | `dbt("test") ... quality_gate(...)` | Test + rekonsiliasi + gate untuk hari 1 → **PASS**. |
| 13 | `before_open.merge(after_open, ...)` | Perbandingan order berjalan sebelum vs sesudah: order bergerak ke status berikutnya. |
| 14 | `simulate.simulate(..., inject_dq=True)` | **Hari 2.** Simulator menyuntik data buruk. **SQL** menampilkan baris yang disuntik: tabel, key, nilai asli, nilai buruk. |
| 15 | `el.run_el(...)` + `dbt("run")` | EL dan dbt tetap jalan; data buruk ikut masuk warehouse. |
| 16 | `rc = dbt("test", ...)` | Test yang gagal ditampilkan: harga ≤ 0, lama kirim negatif, status tidak dikenal. |
| 17 | `failed_tables = ...` | **SQL:** membuka tabel `dq_audit` untuk melihat baris mana persisnya yang melanggar. |
| 18 | `quality_gate(tests2, monthly2)` | Rekonsiliasi GMV **tetap cocok** (data buruk ikut tersalin), tetapi test gagal → **FAIL**. Poin: angka cocok belum tentu masuk akal. |
| 19 | `simulate.fix_dq()` | **Hari 3.** Perbaikan di sumber (OLTP): nilai dikembalikan, dan trigger mengubah `updated_at`. |
| 20 | `el.run_el(...)` + `dbt("run")` | EL mengambil versi yang sudah benar; dbt incremental mengganti baris yang salah. |
| 21 | `dbt("test") ... quality_gate(...)` | Semua test lulus lagi → **PASS**. |
| 22 | `runs = query(... sim.run_log ...)` | **SQL:** ringkasan aktivitas tiga hari simulasi dalam satu tabel. |
| 23 | `pd.DataFrame({"siklus": ...})` | Tabel penutup: hari 1 PASS, hari 2 FAIL, hari 3 PASS, beserta jumlah baris baru di raw. |

**Penutup:** "Pipeline incremental bekerja, dan data buruk tertahan sebelum sampai dashboard. Sekarang kita pakai warehouse-nya untuk menjawab pertanyaan bisnis."

---

## Notebook 08 — Query Analitik

**Pembuka:** "Semua pertanyaan bisnis kita jawab dari star schema. Perhatikan betapa sederhana query-nya."

| Sel | Kode | Apa yang dilakukan |
| --- | --- | --- |
| 1 | `def explain_ms(...)`, `def count_joins(...)` | Persiapan plus dua fungsi: mengukur waktu query dengan `EXPLAIN ANALYZE` (median 3 run), dan menghitung jumlah join. |
| 2 | `q_oltp = ...; q_star = ...; bench` | **SQL:** pertanyaan yang sama (GMV per kategori per bulan) ditulis dua kali. Versi OLTP butuh 4 tabel; versi star schema cukup fact + 1 dimensi. Tabel output: jumlah join dan waktu eksekusi. |
| 3 | `diff = query(... full join ...)` | **SQL:** membandingkan hasil kedua query baris per baris. `full join` menampilkan baris yang hanya ada di salah satu sisi. Ada perbedaan di dua kategori. |
| 4 | `q_oltp_same_rule = ...` | Query OLTP diperbaiki memakai aturan kategori yang sama dengan warehouse; hasilnya identik. Poin: logika bisnis harus ditulis sekali, di warehouse. |
| 5 | `bq1 = query("""with monthly as ...""")` | **SQL BQ1:** GMV, order, AOV, dan item per order per bulan. `lag(gmv, 12) over w` mengambil GMV 12 bulan sebelumnya untuk menghitung YoY. |
| 6 | `expected = pd.period_range(...)` | Mengecek tidak ada bulan yang bolong, karena `lag(12)` hanya benar kalau deret bulan lengkap. |
| 7 | grafik GMV per bulan | Tunjukkan tren naik dan puncak setiap November. |
| 8 | `yearly = ...` | Rekap tahunan: GMV, order, pertumbuhan, AOV. |
| 9 | grafik AOV per bulan | AOV naik perlahan (BQ5). |
| 10 | `bq2 = query("""with cat as ...""")` | **SQL BQ2:** GMV per kategori untuk 12 bulan terakhir vs 12 bulan sebelumnya, memakai `sum(...) filter (where ...)`. 10 kategori teratas. |
| 11 | `fastest = ...` | **SQL:** kategori yang tumbuh paling cepat, hanya yang GMV-nya ≥ BRL 100 ribu agar persentase tidak menyesatkan. |
| 12 | grafik bar kategori | 10 kategori terbesar beserta pertumbuhannya. |
| 13 | `bq3 = query(...)` | **SQL BQ3:** GMV, order, AOV, dan pangsa pasar per state. State berasal dari `dim_customer` versi saat order dibuat. |
| 14 | `bq3.sort_values("aov")` | State dengan AOV tertinggi; ternyata state kecil. |
| 15 | `bq4_repeat = query(...)` | **SQL BQ4:** repeat rate = orang dengan ≥ 2 order ÷ semua orang. Dihitung per `customer_unique_id`. |
| 16 | `cohort = query("""with orders ..., cohort ..., activity ...""")` | **SQL:** cohort retention. Setiap orang dikelompokkan berdasarkan bulan pembelian pertamanya; lalu dihitung berapa yang kembali di bulan ke-1, 2, …, 12. `first_value(...)` mengambil ukuran cohort di bulan ke-0 sebagai pembagi. |
| 17 | `avg_curve = ...` | Rata-rata kurva retensi semua cohort. |
| 18 | heatmap cohort | Gambar cohort 2025: makin gelap makin banyak yang kembali. |
| 19 | `bq5 = query(...)` | **SQL BQ5:** AOV, item per order, dan harga rata-rata per item per tahun. Poin: AOV naik karena harga, bukan keranjang yang lebih besar. |
| 20 | `bq6 = query(...)` | **SQL BQ6:** rata-rata lama kirim dan % terlambat per state. Hanya order yang sudah diterima (`where f.is_delivered`). |
| 21 | grafik late rate per state | Garis vertikal = rata-rata nasional. |
| 22 | `bq7 = query(...)` | **SQL BQ7:** rata-rata review dan % bintang 1–2, dibandingkan antara order terlambat vs tepat waktu. |
| 23 | `bq7_detail = ...` + grafik | Distribusi bintang 1–5 untuk kedua kelompok. |
| 24 | `bq8 = query("""with gmv as ..., late as ...""")` | **SQL BQ8 (drill-across):** GMV per seller dari `fact_order_item`, late rate per seller dari `fact_order`, lalu digabung per seller. Masing-masing dihitung di fact-nya sendiri dulu agar angka tidak terduplikasi. |
| 25 | `bq8_late = ...` | **SQL:** seller dengan ≥ 1.000 order dan late rate tertinggi. |
| 26 | `bq9 = query(...)` | **SQL BQ9:** total nilai dan % per metode pembayaran, plus rata-rata cicilan. |
| 27 | `percentile_cont(0.5) ...` | **SQL:** rata-rata, median, dan % transaksi kartu kredit dengan ≥ 6 cicilan. |
| 28 | `bq10 = query(...)` | **SQL BQ10:** jumlah order, order batal, dan cancellation rate per bulan. |
| 29 | `last6`, `prev6`, `slope` | Uji "apakah sedang naik": rata-rata 6 bulan terakhir vs 6 bulan sebelumnya, dan kemiringan tren 24 bulan. |
| 30 | grafik cancellation rate | Garis datar: tidak naik. |

**Penutup:** "Semua pertanyaan terjawab dari satu sumber yang sama. Langkah terakhir: menampilkannya di dashboard."

---

## Notebook 09 — Grafana

**Pembuka:** "Dashboard membaca star schema yang sama, lewat user yang hanya boleh membaca."

| Sel | Kode | Apa yang dilakukan |
| --- | --- | --- |
| 1 | `import ...` | Persiapan. |
| 2 | `def try_sql(...)` + `checks` | Login sebagai `grafana_ro` lalu mencoba 6 aksi. SELECT ke marts **OK**; SELECT ke oltp/raw, INSERT, dan CREATE **ditolak**. Bukti user dashboard aman. |
| 3 | `from pg_indexes where ... purchase_ts` | **SQL:** bukti ada index di kolom tanggal `purchase_ts` untuk kedua fact (saran PRD agar panel cepat). |
| 4 | `prd_gmv_sql = ...; bench` | Membandingkan dua sumber panel GMV harian (fact vs tabel agregat) di beberapa rentang waktu. `$__timeFilter` dan `$__timeGroupAlias` adalah macro Grafana yang diganti dengan filter dan pengelompokan waktu. Hasil: agregat jauh lebih cepat, dan totalnya identik kalau rentang dibulatkan ke batas hari. |
| 5 | `grafana.write_dashboard()` | Menulis dashboard sebagai file JSON (`grafana/dashboards/olist_kpi.json`). Tabel output: 9 panel beserta posisinya. |
| 6 | `print(... postgres.yml)` | Menampilkan konfigurasi datasource: database `olist`, user `grafana_ro`. |
| 7 | `infra.compose("restart", "grafana")` | Restart Grafana agar memuat dashboard terbaru. |
| 8 | `grafana.api("GET", ...)` | Mengecek lewat API: datasource sehat, dashboard termuat, 9 panel. |
| 9 | `run_panel_query(...)` untuk semua panel | Menjalankan SQL setiap panel lewat Grafana, jalur yang sama dengan browser. Semua harus OK dan tidak kosong. |
| 10 | `print(... executed_sql)` | Contoh SQL setelah macro diganti Grafana menjadi SQL biasa. |
| 11 | `for key in ["aov", ...]` | Isi beberapa panel sebagai tabel. |
| 12 | `late_sql = ...` | Filter state berjalan: late rate berubah untuk semua state, SP, RJ, dan AL. |
| 13 | `grafana.screenshot(...)` | Screenshot dashboard (semua state). |
| 14 | `screenshot(..., "&var-state=RJ")` | Screenshot dashboard dengan filter RJ. |

**Penutup:** "Dari CSV mentah sampai dashboard: desain, OLTP, EL incremental, dbt, data quality, query, dan Grafana."

---

# File SQL (`sql/`)

## `00_init.sql` — schema dan user read-only

1. `create schema if not exists ...` membuat 7 schema, satu per layer. `if not exists` membuat file aman dijalankan ulang.
2. Blok `do $$ ... $$` membuat role `grafana_ro` hanya kalau belum ada.
3. `grant connect / usage / select` memberi hak minimum: boleh terhubung, boleh melihat schema `marts`, boleh `SELECT`.
   `alter default privileges` membuat tabel baru di marts otomatis ikut bisa dibaca.
4. `alter role grafana_ro set ...` mengunci sesi user ini: `search_path = marts` (cukup menulis `fact_order` tanpa
   prefix), `default_transaction_read_only = on` (semua perintah tulis ditolak), dan `statement_timeout = 30s` (query
   panel tidak boleh lebih dari 30 detik).

**Ucapkan:** "File ini menyiapkan lantai-lantai gudang dan satu tamu yang hanya boleh melihat etalase."

## `01_seed_schema.sql` — tabel data mentah

`drop table if exists ...` lalu 9 `create table olist_seed.*` dengan kolom yang sama persis seperti CSV Kaggle,
termasuk kolom yang salah eja. Datanya diisi oleh Python dengan `COPY`.

**Ucapkan:** "Tempat menaruh CSV apa adanya, belum diubah sedikit pun."

## `02_oltp_schema.sql` — tabel aplikasi toko

1. Menghapus lalu membuat 9 tabel `oltp.*`: kolom Olist + `created_at` dan `updated_at` (default `now()`).
2. PK, FK, dan index **sengaja belum dibuat**. Semua dibuat setelah data dimuat (di file 03) agar insert jutaan baris
   lebih cepat.
3. Fungsi `oltp.touch_updated_at()`: setiap kali sebuah baris di-`UPDATE`, kolom `updated_at` diisi `now()`.
4. Blok `do $$ foreach t in array ... $$`: memasang trigger fungsi tersebut di ke-9 tabel. `format('... %1$I', t)`
   menyusun perintah SQL dengan nama tabel yang aman.

**Ucapkan:** "Setiap perubahan di aplikasi otomatis meninggalkan cap waktu. Cap waktu inilah yang nanti dipakai untuk
menyalin hanya data yang berubah."

## `03_inflate_oltp.sql` — generator OLTP

Placeholder `${...}` diisi Python (`build_oltp`) sebelum file dijalankan. `setseed()` membuat hasil acak bisa diulang.

| Bagian | Yang dilakukan |
| --- | --- |
| 1. Parameter | Menyimpan parameter build dan `as_of` (waktu build) ke `sim.build_params`. |
| 2. Template | Mengambil order asli Jan-2017 s.d. Aug-2018 dan menyimpan **durasi** antar-milestone (berapa lama sampai approved, dikirim, diterima). |
| 3. Volume harian | Untuk setiap hari dari 2019 sampai hari ini dihitung bobot = tren pertumbuhan × musim × hari kerja/akhir pekan × Black Friday × noise. Jumlah order per hari = target × bobot ÷ total bobot. |
| 4. Slot order | Setiap slot order memilih satu template acak. Waktu beli = tanggal baru + jam dari template; harga dikali faktor inflasi. |
| 5. Customer | Sebagian kecil order (6%) berasal dari orang lama, cenderung yang baru belanja. Sebagian orang lama memakai alamat baru (pindah), dan inilah bahan SCD2. |
| 6. Isi OLTP | `insert into oltp.*` untuk 9 tabel. Milestone yang jatuh setelah `as_of` belum terjadi: dibuat NULL dan statusnya diturunkan, sehingga ada order yang sedang berjalan. |
| 7. Constraint & index | Baru sekarang dibuat PK, FK, index `updated_at` (untuk EL), index aplikasi, lalu `analyze` (statistik untuk planner). |

**Ucapkan:** "Setiap order baru adalah fotokopi order asli yang dipindah ke tanggal baru. Isinya realistis, tetapi
volumenya mengikuti tren, musim, dan Black Friday."

## `04_raw_schema.sql` — landing zone

1. Blok `do $$`: `create table raw.x (like oltp.x)` menyalin struktur setiap tabel OLTP, lalu menambah kolom
   `_loaded_at` (kapan baris disalin). **Tanpa primary key**, karena satu order bisa muncul berkali-kali (satu baris
   per versi).
2. `raw.etl_watermark`: satu baris per tabel berisi `last_updated_at`, awalnya 1900-01-01.
   `insert ... on conflict do nothing` mengisi 9 baris tanpa error kalau sudah ada.
3. `raw.etl_run_log`: catatan setiap run EL (run_id, tabel, watermark dari–ke, jumlah baris, durasi).

Logika EL-nya sendiri ada di `src/olist_dwh/el.py`, dan intinya satu query per tabel:

```sql
insert into raw.orders select *, now() from oltp.orders
where updated_at > :watermark and updated_at <= :run_started_at;
update raw.etl_watermark set last_updated_at = :run_started_at;
```

**Ucapkan:** "Raw adalah buku catatan yang hanya boleh ditambah. Watermark adalah pembatas halaman terakhir yang sudah
kita baca."

---

# Model dbt (`dbt/olist_dwh/`)

## File konfigurasi

| File | Isi |
| --- | --- |
| `dbt_project.yml` | Aturan per folder: staging & intermediate = **view**, marts = **table**, plus `grant select` ke `grafana_ro`. Test menyimpan baris gagal ke schema `dq_audit`. |
| `profiles.yml` | Koneksi database (host, port 5437, user `dwh`). |
| `packages.yml` | Package `dbt_utils`. |
| `models/sources.yml` | Mendaftarkan tabel `raw.*` (dan beberapa `oltp.*` untuk rekonsiliasi) agar bisa dipanggil dengan `source('raw', 'orders')`. |
| `macros/generate_schema_name.sql` | Membuat model masuk ke schema bernama persis `staging` / `intermediate` / `marts`. Default dbt akan menggabungkannya menjadi `marts_staging`, `marts_intermediate`, dan seterusnya. |

## Staging — "rapikan, ambil versi terbaru"

Semua model staging memakai pola yang sama:

```sql
with ranked as (
  select *, row_number() over (partition by order_id order by updated_at desc, _loaded_at desc) as rn
  from {{ source('raw', 'orders') }}
)
select ... from ranked where rn = 1
```

**Ucapkan:** "Untuk setiap order, urutkan versinya dari yang terbaru, lalu ambil nomor 1." Selain itu staging
mengganti nama kolom, mengubah tipe, dan merapikan teks (`lower`, `trim`).

| Model | Catatan khusus |
| --- | --- |
| `stg_orders` | Key `order_id`; kolom tanggal diberi nama pendek (`purchase_ts`, `delivered_ts`, …). |
| `stg_customers` | Key `customer_id` (dibuat baru setiap order). |
| `stg_order_items` | Key `order_id + order_item_id`. |
| `stg_order_payments` | Key `order_id + payment_sequential`. |
| `stg_order_reviews` | Key `review_id + order_id`, karena `review_id` saja tidak unik di Olist. |
| `stg_products` | Memperbaiki salah eja `lenght` → `length`; menggabungkan terjemahan kategori: Inggris → Portugis → `unknown`. |
| `stg_sellers`, `stg_product_category_translation`, `stg_geolocation` | Pola standar. `stg_geolocation` belum dipakai star schema. |

## Intermediate — "siapkan grain order"

| Model | Isi |
| --- | --- |
| `int_order_payments` | Payment diringkas menjadi 1 baris per order: total bayar, jumlah metode, cicilan maksimum. |
| `int_order_reviews` | 1 review terbaru per order, karena satu order bisa punya lebih dari satu review. |

**Ucapkan:** "Sebelum masuk `fact_order` yang satu baris per order, data anak yang lebih dari satu baris kita ringkas
dulu, supaya join tidak menggandakan baris."

## Marts — dimensi

| Model | Isi & cara menjelaskan |
| --- | --- |
| `dim_date` | Deret tanggal 2016–2030 dari `generate_series`, plus atribut tahun, bulan, minggu, akhir pekan. Key `20250115` (YYYYMMDD) dan baris `-1` untuk "belum ada tanggal". |
| `dim_product` | **SCD1:** satu baris per produk, selalu nilai terbaru. Koreksi kategori menimpa nilai lama. |
| `dim_seller` | **SCD1:** satu baris per seller. |
| `dim_customer` | **SCD2**, lihat di bawah. |

`dim_customer.sql`, langkah demi langkah:

1. `src`: baca **semua versi** customer dari raw (bukan staging, karena staging hanya menyimpan versi terbaru).
2. `dedup`: `distinct on (customer_unique_id, updated_at)`, satu baris per orang per waktu perubahan.
3. `history`: `lag(...)` mengambil alamat versi sebelumnya untuk setiap orang.
4. `versions`: simpan hanya baris yang alamatnya **berbeda** dari sebelumnya, karena di situlah versi baru lahir.
5. `select` akhir: `customer_sk = md5(orang + waktu)` sebagai surrogate key; `valid_from` = waktu versi mulai
   (versi pertama 1900); `valid_to` = waktu versi berikutnya (`lead`), atau 9999 untuk versi terakhir;
   `is_current` = true untuk versi terakhir.
6. `union all select '-1', 'unknown', ...`: baris unknown member.

**Ucapkan:** "Setiap kali customer pindah kota, kita tutup versi lama dan buka versi baru, seperti riwayat alamat
di KTP."

## Marts — fakta

`fact_order_item.sql` (1 baris = 1 produk dalam 1 order):

- `config(materialized='incremental', unique_key=[...])`: run berikutnya hanya memproses baris baru/berubah, lalu
  menimpa baris dengan key yang sama (delete + insert).
- Join ke `dim_customer` memakai rentang waktu: `purchase_ts >= valid_from and purchase_ts < valid_to`. Artinya,
  pilih alamat yang berlaku **saat order dibuat**.
- `coalesce(p.product_sk, '-1')`: kalau dimensi tidak ketemu, pakai unknown member supaya baris tidak hilang.
- `{% if is_incremental() %} where greatest(i.updated_at, o.updated_at) > (select max(updated_at) from {{ this }})`:
  ambil baris yang item **atau** order-nya berubah sejak run terakhir.

`fact_order.sql` (1 baris = 1 order, accumulating snapshot):

- CTE `items` meringkas item per order (jumlah item, nilai, ongkir); payment dan review diambil dari intermediate.
- Lima `*_date_sk` untuk setiap milestone; yang belum terjadi diisi `-1`.
- Measure dan flag dihitung sekali di sini: `delivery_days`, `is_delivered`, `is_late`
  (`delivered_ts::date > estimated_ts::date`), dan `is_canceled`.
- Incremental dengan `unique_key='order_id'`: saat order berubah status, barisnya **ditimpa**, bukan ditambah.

`fact_order_payment.sql`: 1 baris per metode bayar dalam order. `payment_type` disimpan langsung di fact (degenerate).

`agg_daily_sales.sql`: GMV, order, item, dan ongkir per hari × state, sudah difilter status GMV. Dipakai panel GMV
harian agar dashboard cepat.

## Test

| File | Yang dicek | Kapan gagal |
| --- | --- | --- |
| `models/*/schema.yml` | Generic test: `unique`, `not_null`, `relationships` (FK ada pasangannya di dimensi), `accepted_values` (status hanya 8 nilai), `expression_is_true` (`price > 0`, `delivery_days >= 0`) | Ada duplikat, NULL, orphan, nilai asing, atau angka tidak masuk akal |
| `tests/assert_gmv_reconciles.sql` | GMV per bulan OLTP vs marts | Selisih > 0,01 BRL di bulan mana pun |
| `tests/assert_order_count_reconciles.sql` | Jumlah order per bulan per status OLTP vs `fact_order` | Ada order hilang atau dobel |
| `tests/assert_scd2_single_current.sql` | Setiap customer punya tepat satu versi `is_current` | Ada orang dengan 0 atau 2 versi aktif |
| `tests/assert_scd2_no_overlap.sql` | `valid_to` versi ke-n = `valid_from` versi ke-(n+1) | Ada rentang tumpang tindih atau bolong |
| `tests/assert_drill_across_consistent.sql` | Total `order_value` di `fact_order` = total `price` di `fact_order_item` | Dua fact tidak konsisten |

**Ucapkan:** "Singular test adalah query yang mencari kesalahan. Kalau query-nya mengembalikan baris, berarti ada
kesalahan, dan test gagal."

---

# Contekan pola SQL

| Pola | Cara menjelaskan |
| --- | --- |
| `with a as (...), b as (...) select ...` | CTE: memecah query menjadi langkah-langkah bernama, dibaca dari atas ke bawah. |
| `count(*) filter (where kondisi)` | Hitung hanya baris yang memenuhi kondisi. |
| `sum(x) over ()` | Window function: total keseluruhan tanpa meringkas baris; biasa dipakai untuk persentase. |
| `row_number() over (partition by k order by t desc)` | Beri nomor urut per kelompok; `rn = 1` = baris terbaru. |
| `lag(x) over (...)` / `lead(x) over (...)` | Nilai baris sebelumnya / sesudahnya dalam urutan. |
| `distinct on (k) ... order by k, t desc` | Fitur PostgreSQL: ambil satu baris per `k` (yang pertama menurut urutan). |
| `coalesce(a, b, 'unknown')` | Ambil nilai pertama yang tidak NULL. |
| `greatest(a, b)` | Nilai terbesar; di PostgreSQL NULL diabaikan. |
| `generate_series(awal, akhir, interval)` | Membuat deret angka/tanggal tanpa tabel sumber. |
| `date_trunc('month', ts)` | Membulatkan waktu ke awal bulan, untuk agregasi per bulan. |
| `insert ... on conflict do nothing` | Insert, tapi lewati kalau key sudah ada (aman diulang). |
| `do $$ ... foreach ... execute format(...) $$` | Loop di dalam database: menjalankan perintah yang sama untuk banyak tabel. |
| `{{ ref('model') }}` / `{{ source('raw', 't') }}` | Cara dbt merujuk model lain / tabel sumber; dari sini dbt tahu urutan build. |
| `{% if is_incremental() %} ... {% endif %}` | Bagian SQL yang hanya dipakai saat run incremental (tabel sudah ada). |
