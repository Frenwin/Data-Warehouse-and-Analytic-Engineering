-- =====================================================================
-- 00_init.sql — schema per layer + role read-only untuk Grafana
-- Dijalankan dari notebooks/00_setup_environment.ipynb (idempotent).
-- =====================================================================

-- olist_seed : 9 CSV Kaggle apa adanya (template untuk inflasi & simulator)
-- oltp       : sistem transaksi (sumber), 9 tabel + created_at/updated_at
-- raw        : landing zone append-only + _loaded_at
-- staging    : view stg_* (dbt)
-- intermediate: view int_* (dbt)
-- marts      : dim_* dan fact_* (dbt) — satu-satunya schema yang dibaca Grafana
-- sim        : catatan simulator (log run, baris DQ yang diinjeksi)
create schema if not exists olist_seed;
create schema if not exists oltp;
create schema if not exists raw;
create schema if not exists staging;
create schema if not exists intermediate;
create schema if not exists marts;
create schema if not exists sim;

do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'grafana_ro') then
    create role grafana_ro login password 'grafana_ro';
  end if;
end
$$;

grant connect on database olist to grafana_ro;
grant usage on schema marts to grafana_ro;
grant select on all tables in schema marts to grafana_ro;
alter default privileges for role dwh in schema marts grant select on tables to grafana_ro;

-- read-only di level sesi + batas waktu query untuk panel dashboard
alter role grafana_ro set search_path = marts;
alter role grafana_ro set default_transaction_read_only = on;
alter role grafana_ro set statement_timeout = '30s';
