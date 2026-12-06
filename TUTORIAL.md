# Tutorial Video: OLTP → Data Warehouse (Olist)

Panduan ini memakai project Modul 9 apa adanya, tanpa menulis kode baru. Setiap langkah berisi tiga bagian:

- **Jalankan**: perintah yang diketik di terminal.
- **Tunjukkan**: file yang dibuka di layar.
- **Jelaskan**: poin yang diucapkan di video.

```
CSV Kaggle → olist_seed → oltp (aplikasi) → raw (EL incremental) → dbt: staging → intermediate → marts → Grafana
```

---

## 0. Persiapan (sekali saja, boleh di luar rekaman)

Prasyarat: Docker Desktop dan Python 3.12.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Setiap kali membuka terminal baru di folder project, jalankan:

```powershell
.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "src"
```

Di cmd, padanannya `.venv\Scripts\activate.bat` dan `set PYTHONPATH=src`.

Tidak perlu password atau setting koneksi. Kredensial lab (user `dwh`/`dwh`, port 5437) sudah tertulis di
`src/olist_dwh/config.py` dan `dbt/olist_dwh/profiles.yml`.

Untuk mulai benar-benar dari nol, hapus dulu database lama project ini:

```powershell
docker compose down -v      # menghapus volume Postgres & Grafana milik project ini
```

---

## 1. Desain dulu, baru kode

**Tunjukkan:** file PRD dan `docs/star_schema.png`.

**Jelaskan:**

1. **Business question.** Kita mulai dari pertanyaan bisnis, bukan dari tabel. Contoh BQ1: "Berapa GMV per bulan?" BQ6:
   "Berapa persen order terlambat per state?"
2. **KPI didefinisikan sekali di awal:**
   - GMV = `sum(price)` tanpa ongkir. Order `canceled`/`unavailable` tidak dihitung.
   - Customer dihitung dengan `customer_unique_id`. Olist membuat `customer_id` baru di setiap order, jadi `customer_id`
     tidak bisa dipakai untuk menghitung orang.
3. **Grain** = satu baris fact mewakili apa:

   | Fact | 1 baris = | Untuk |
   | --- | --- | --- |
   | `fact_order_item` | 1 produk dalam 1 order | penjualan, kategori, seller |
   | `fact_order` | 1 order (diperbarui sampai selesai) | pengiriman, review, pembatalan |
   | `fact_order_payment` | 1 metode bayar | payment mix |

   Pilih grain paling detail, karena data bisa dijumlahkan ke atas tetapi tidak bisa dipecah ke bawah.
4. **Star schema:** 3 fact di tengah, 4 dimensi di sekelilingnya (date, customer, product, seller).

---

## 2. Nyalakan database dan Grafana

**Jalankan:**

```powershell
python -m olist_dwh up
```

**Tunjukkan:** `docker-compose.yml`, lalu `sql/00_init.sql`.

**Jelaskan:** Satu PostgreSQL (port 5437) dan satu Grafana (port 3300). Setiap layer punya schema sendiri:

| Schema | Isi |
| --- | --- |
| `olist_seed` | CSV Kaggle apa adanya |
| `oltp` | database aplikasi toko (sumber data) |
| `raw` | salinan dari OLTP, hanya ditambah (append-only) |
| `staging`, `intermediate` | view dbt: pembersihan dan persiapan |
| `marts` | star schema, satu-satunya yang dibaca dashboard |
| `sim`, `dq_audit` | log simulator, baris yang gagal test |

User `grafana_ro` dibuat read-only sejak awal: hanya bisa `select` dari `marts`.

---

## 3. Ambil dataset Olist

**Jalankan:**

```powershell
python -m olist_dwh seed
```

**Jelaskan:** Zip dataset (±45 MB) diunduh langsung dari Kaggle tanpa login, lalu diekstrak ke `data/olist`. Seluruh
dataset dipakai (9 CSV, 99.441 order, 2016–2018) dan dimuat apa adanya ke `olist_seed`. Kalau ingin melihat langkah
unduhnya satu per satu, buka bagian 4 notebook `00`.

---

## 4. Bangun sistem OLTP (sumber data)

**Jalankan:**

```powershell
python -m olist_dwh build-oltp --preset small
```

**Tunjukkan:** komentar di bagian atas `sql/03_inflate_oltp.sql`, lalu trigger di akhir `sql/02_oltp_schema.sql`.

**Jelaskan:**

- Data asli hanya 99 ribu order dan berhenti di 2018. Supaya terasa seperti aplikasi yang masih berjalan, generator
  menyalin order asli sebagai *template* ke tanggal 2019 sampai hari ini, lengkap dengan tren, musim, dan Black Friday.
- Ukuran: `small` = 100 ribu order (cepat, cocok untuk video), `medium` = 500 ribu, `large` = 1,5 juta (sesuai PRD).
- Setiap tabel punya `created_at` dan `updated_at`. Trigger mengisi `updated_at = now()` setiap kali baris diubah.
  Kolom inilah kunci extract incremental di langkah berikutnya.

---

## 5. Extract–Load incremental (OLTP → raw)

**Jalankan** dua kali:

```powershell
python -m olist_dwh el      # run pertama: semua baris
python -m olist_dwh el      # run kedua: 0 baris
```

**Tunjukkan:** `src/olist_dwh/el.py`. Intinya per tabel:

```sql
insert into raw.orders
select *, now() from oltp.orders
where updated_at > :watermark            -- sudah diambil sebelumnya? lewati
  and updated_at <= :run_started_at;     -- batas atas: perubahan selama proses diambil run berikutnya

update raw.etl_watermark set last_updated_at = :run_started_at;
```

**Jelaskan:**

- **Watermark** = "sampai kapan data sudah diambil". Watermark awal 1900, jadi run pertama otomatis menjadi full load.
- Run kedua 0 baris karena tidak ada perubahan. Proses aman diulang (*idempotent*).
- `raw` hanya ditambah, tidak pernah di-update. Akibatnya semua versi baris tersimpan, dan histori ini nanti dipakai
  SCD2.

---

## 6. Transformasi dengan dbt (raw → star schema)

**Jalankan:**

```powershell
cd dbt\olist_dwh
dbt deps
dbt run
cd ..\..
```

**Tunjukkan dan jelaskan per layer:**

| File | Poin |
| --- | --- |
| `dbt_project.yml` | staging & intermediate = view, marts = table, `grant select` ke `grafana_ro` |
| `models/staging/stg_orders.sql` | ambil **versi terbaru per key** dari raw (`row_number() ... where rn = 1`), rapikan nama & tipe |
| `models/intermediate/int_order_payments.sql` | ringkas payment jadi 1 baris per order, siap di-join ke `fact_order` |
| `models/marts/dim_customer.sql` | **SCD2**: versi baru setiap alamat berubah, dengan `valid_from`, `valid_to`, `is_current` |
| `models/marts/fact_order_item.sql` | **incremental** + join SCD2 berdasarkan tanggal order (lihat di bawah) |

Bagian penting `fact_order_item.sql`:

```sql
{{ config(materialized='incremental', unique_key=['order_id', 'order_item_id']) }}
...
left join {{ ref('dim_customer') }} c
       on c.customer_unique_id = sc.customer_unique_id
      and o.purchase_ts >= c.valid_from
      and o.purchase_ts <  c.valid_to          -- alamat yang berlaku SAAT order dibuat
...
{% if is_incremental() %}
where greatest(i.updated_at, o.updated_at) > (select max(updated_at) from {{ this }})
{% endif %}
```

- **Incremental:** run berikutnya hanya memproses baris yang berubah, lalu meng-upsert berdasarkan `unique_key`.
- **SCD2:** customer yang pindah dari SP ke RJ tetap tercatat di SP untuk order lamanya.
- **Unknown member:** kalau dimensi tidak ketemu, fact diisi key `'-1'` (baris "unknown"), sehingga baris fact tidak
  hilang.

---

## 7. Data quality: test dan rekonsiliasi

**Jalankan:**

```powershell
cd dbt\olist_dwh
dbt test
cd ..\..
python -m olist_dwh recon
```

**Tunjukkan:** `models/marts/schema.yml` dan `tests/assert_gmv_reconciles.sql`.

**Jelaskan:**

- **83 test** dalam tiga jenis:
  - Generic: `unique`, `not_null`, `relationships`, `accepted_values`.
  - Aturan bisnis: `price > 0`, lama kirim ≥ 0.
  - Singular (query SQL sendiri): GMV per bulan di OLTP = di marts, satu versi aktif per customer di SCD2.
- Baris yang gagal disimpan ke schema `dq_audit`, jadi bisa langsung diperiksa.
- `recon` membandingkan GMV dan jumlah order per bulan antara OLTP dan marts.
- **Quality gate:** dashboard boleh diperbarui hanya kalau semua test lulus **dan** angkanya cocok.

---

## 8. Siklus harian (simulasi aplikasi berjalan)

Satu hari kerja = `simulate → el → dbt run → dbt test → recon`. Simulator membuat order baru, menggerakkan status
order, menambah review, memindahkan alamat customer (SCD2), dan mengoreksi kategori produk (SCD1).

**Hari normal:**

```powershell
python -m olist_dwh cycle                  # → QUALITY GATE: PASS
```

**Hari dengan data buruk:**

```powershell
python -m olist_dwh cycle --inject-dq      # harga 0, tanggal kirim < tanggal beli, status asing → FAIL
```

**Perbaiki di sumber, lalu proses ulang:**

```powershell
python -m olist_dwh fix-dq
python -m olist_dwh el
python -m olist_dwh dbt-run
python -m olist_dwh dbt-test
python -m olist_dwh recon                  # → PASS
```

**Jelaskan:**

- EL dan dbt hanya memproses baris yang berubah hari itu, bukan seluruh data.
- Data buruk **tertahan oleh quality gate** sehingga dashboard tidak ikut salah.
- Perbaikan dilakukan di **sumber** (OLTP), bukan dengan menambal warehouse. Perbaikan itu mengubah `updated_at`,
  jadi otomatis ikut terbawa di run berikutnya.

---

## 9. Query analitik di star schema

**Jalankan:**

```powershell
docker exec -it olist-dwh-db psql -U dwh -d olist
```

Lalu tempel query berikut satu per satu (keluar dengan `\q`).

**SCD2: satu customer yang baru pindah alamat**

```sql
select customer_unique_id, customer_city, customer_state, valid_from, valid_to, is_current
from marts.dim_customer
where customer_unique_id = (select key from sim.events
                            where event = 'address_change' order by sim_run_id desc limit 1)
order by valid_from;
```

**BQ1: GMV, order, dan AOV per bulan**

```sql
select d.year, d.month,
       sum(f.price)                                    as gmv,
       count(distinct f.order_id)                      as orders,
       round(sum(f.price) / count(distinct f.order_id), 2) as aov
from marts.fact_order_item f
join marts.dim_date d on d.date_sk = f.purchase_date_sk
where f.order_status not in ('canceled', 'unavailable')
group by 1, 2
order by 1, 2;
```

**BQ6: late delivery rate per state tujuan**

```sql
select c.customer_state,
       count(*)                                as delivered_orders,
       round(avg(f.delivery_days)::numeric, 1) as avg_delivery_days,
       round(100.0 * avg(f.is_late::int), 1)   as late_rate_pct
from marts.fact_order f
join marts.dim_customer c using (customer_sk)
where f.is_delivered
group by 1
order by late_rate_pct desc;
```

**Jelaskan:** Di star schema, query cukup berupa "fact + join ke dimensi + filter". Definisi seperti GMV dan
`is_late` sudah dihitung sekali di model dbt, jadi setiap analis mendapat angka yang sama.

---

## 10. Dashboard Grafana

**Buka:** http://localhost:3300 (login `admin` / `admin`).

**Tunjukkan:** dashboard *Olist DWH — KPI (marts)* dengan 9 panel. Ganti variable `state` di bagian atas, lalu
tunjukkan file `grafana/provisioning/datasources/postgres.yml` dan `grafana/dashboards/olist_kpi.json`.

**Jelaskan:**

- Dashboard ditulis sebagai kode (JSON) dan otomatis dimuat saat Grafana menyala.
- Grafana terhubung sebagai `grafana_ro`, jadi hanya bisa membaca `marts`. Buktinya:

```powershell
docker exec -it olist-dwh-db psql -U grafana_ro -d olist -c "delete from fact_order"
# ERROR:  cannot execute DELETE in a read-only transaction
```

---

## 11. Selesai

```powershell
docker compose down         # matikan, data tetap tersimpan
docker compose down -v      # matikan dan hapus semua data
```

---

## Contekan: konsep → file

| Konsep | File |
| --- | --- |
| Business question, KPI, grain | PRD, notebook `01` |
| Star schema | `docs/star_schema.png`, notebook `03` |
| Schema per layer & user read-only | `sql/00_init.sql` |
| OLTP + trigger `updated_at` | `sql/02_oltp_schema.sql` |
| Generator OLTP | `sql/03_inflate_oltp.sql` |
| Watermark EL | `src/olist_dwh/el.py`, `sql/04_raw_schema.sql` |
| Simulator harian & data buruk | `src/olist_dwh/simulate.py` |
| Staging (versi terbaru per key) | `dbt/olist_dwh/models/staging/` |
| SCD2 | `dbt/olist_dwh/models/marts/dim_customer.sql` |
| Fact incremental | `dbt/olist_dwh/models/marts/fact_*.sql` |
| Test | `dbt/olist_dwh/models/*/schema.yml`, `dbt/olist_dwh/tests/` |
| Quality gate | `src/olist_dwh/recon.py` |
| Dashboard | `grafana/` |

Ingin versi lengkap dengan grafik, profil data, dan perbandingan kecepatan OLTP vs star schema? Buka notebook `00`
sampai `09` secara berurutan. Notebook memakai preset `large` (±1,5 juta order). Durasi terukurnya: build OLTP ±5,5
menit, EL ±1,5 menit, `dbt run` penuh ±5 menit.
