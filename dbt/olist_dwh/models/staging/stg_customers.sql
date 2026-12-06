-- 1 baris per customer_id (customer_id dibuat baru untuk setiap order di Olist)
with ranked as (
  select *,
         row_number() over (
           partition by customer_id
           order by updated_at desc, _loaded_at desc
         ) as rn
  from {{ source('raw', 'customers') }}
)
select
  customer_id,
  customer_unique_id,
  lpad(trim(customer_zip_code_prefix), 5, '0') as customer_zip_code_prefix,
  lower(trim(customer_city))                   as customer_city,
  upper(trim(customer_state))                  as customer_state,
  created_at,
  updated_at
from ranked
where rn = 1
