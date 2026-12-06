-- 1 baris per (order_id, payment_sequential); satu order bisa dibayar dengan beberapa metode
with ranked as (
  select *,
         row_number() over (
           partition by order_id, payment_sequential
           order by updated_at desc, _loaded_at desc
         ) as rn
  from {{ source('raw', 'order_payments') }}
)
select
  order_id,
  payment_sequential,
  lower(trim(payment_type))     as payment_type,
  payment_installments,
  payment_value::numeric(12,2)  as payment_value,
  updated_at
from ranked
where rn = 1
