-- 1 baris per geolocation_id (Olist asli tidak punya key; OLTP lab menambah identity id).
-- Tidak dipakai star schema saat ini, tetapi tetap distandardisasi agar siap dipakai (mis. peta).
with ranked as (
  select *,
         row_number() over (
           partition by geolocation_id
           order by updated_at desc, _loaded_at desc
         ) as rn
  from {{ source('raw', 'geolocation') }}
)
select
  geolocation_id,
  lpad(trim(geolocation_zip_code_prefix), 5, '0') as zip_code_prefix,
  geolocation_lat                                 as lat,
  geolocation_lng                                 as lng,
  lower(trim(geolocation_city))                   as city,
  upper(trim(geolocation_state))                  as state,
  updated_at
from ranked
where rn = 1
