-- 1 baris per seller_id
with ranked as (
  select *,
         row_number() over (
           partition by seller_id
           order by updated_at desc, _loaded_at desc
         ) as rn
  from {{ source('raw', 'sellers') }}
)
select
  seller_id,
  lpad(trim(seller_zip_code_prefix), 5, '0') as seller_zip_code_prefix,
  lower(trim(seller_city))                   as seller_city,
  upper(trim(seller_state))                  as seller_state,
  updated_at
from ranked
where rn = 1
