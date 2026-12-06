{{ config(indexes=[
    {'columns': ['customer_sk'], 'unique': True},
    {'columns': ['customer_unique_id', 'valid_from']}
]) }}

-- SCD Type 2, dibangun dari RAW (bukan staging) karena staging hanya menyimpan versi terbaru.
-- Versi baru dibuat setiap kota/state berbeda dari versi sebelumnya.
-- Surrogate key = md5(natural key + valid_from), sama seperti dbt_utils.generate_surrogate_key.
with src as (
  select customer_id,
         customer_unique_id,
         lower(trim(customer_city))                   as customer_city,
         upper(trim(customer_state))                  as customer_state,
         lpad(trim(customer_zip_code_prefix), 5, '0') as customer_zip_code_prefix,
         updated_at,
         _loaded_at
  from {{ source('raw', 'customers') }}
),
dedup as (
  -- tie-breaker deterministik: satu baris per (customer_unique_id, updated_at)
  select distinct on (customer_unique_id, updated_at) *
  from src
  order by customer_unique_id, updated_at, _loaded_at desc, customer_id desc
),
history as (
  select customer_unique_id, customer_city, customer_state, customer_zip_code_prefix, updated_at,
         lag(concat_ws('|', customer_city, customer_state)) over (
           partition by customer_unique_id order by updated_at
         ) as prev_addr
  from dedup
),
versions as (
  select * from history
  where prev_addr is null
     or prev_addr <> concat_ws('|', customer_city, customer_state)
)
select
  md5(customer_unique_id || '|' || to_char(updated_at at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US')) as customer_sk,
  customer_unique_id,
  customer_city,
  customer_state,
  customer_zip_code_prefix,
  case when lag(updated_at) over w is null
       then timestamptz '1900-01-01' else updated_at end            as valid_from,
  coalesce(lead(updated_at) over w, timestamptz '9999-12-31')      as valid_to,
  lead(updated_at) over w is null                                  as is_current
from versions
window w as (partition by customer_unique_id order by updated_at)
union all
select '-1', 'unknown', null, null, null,
       timestamptz '1900-01-01', timestamptz '9999-12-31', true
