-- =====================================================================
-- 04_raw_schema.sql — landing zone append-only (schema raw)
-- Struktur = oltp + _loaded_at. Tanpa primary key: satu key OLTP bisa
-- muncul berkali-kali (satu baris per versi yang di-extract). Histori
-- versi inilah yang dipakai dim_customer (SCD2).
-- =====================================================================
do $$
declare t text;
begin
  foreach t in array array['customers','geolocation','orders','order_items','order_payments',
                           'order_reviews','products','sellers','product_category_name_translation']
  loop
    execute format('create table if not exists raw.%1$I (like oltp.%1$I)', t);
    execute format('alter table raw.%1$I add column if not exists _loaded_at timestamptz not null default now()', t);
  end loop;
end
$$;

-- watermark: nilai updated_at terakhir yang sudah diambil per tabel
create table if not exists raw.etl_watermark (
  table_name      text primary key,
  last_updated_at timestamptz not null default '1900-01-01'
);

insert into raw.etl_watermark (table_name)
select unnest(array['customers','geolocation','orders','order_items','order_payments',
                    'order_reviews','products','sellers','product_category_name_translation'])
on conflict (table_name) do nothing;

-- log setiap run EL (observability)
create sequence if not exists raw.etl_run_seq;

create table if not exists raw.etl_run_log (
  run_id          bigint      not null,
  table_name      text        not null,
  run_started_at  timestamptz not null,
  watermark_from  timestamptz not null,
  watermark_to    timestamptz not null,
  rows_loaded     bigint      not null,
  duration_s      numeric(10,2),
  logged_at       timestamptz not null default now(),
  primary key (run_id, table_name)
);
