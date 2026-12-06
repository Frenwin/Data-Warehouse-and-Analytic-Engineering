-- 1 baris per order_id: versi terbaru dari raw (raw menyimpan semua versi)
with ranked as (
  select *,
         row_number() over (
           partition by order_id
           order by updated_at desc, _loaded_at desc
         ) as rn
  from {{ source('raw', 'orders') }}
)
select
  order_id,
  customer_id,
  lower(trim(order_status))            as order_status,
  order_purchase_timestamp             as purchase_ts,
  order_approved_at                    as approved_ts,
  order_delivered_carrier_date         as carrier_ts,
  order_delivered_customer_date        as delivered_ts,
  order_estimated_delivery_date        as estimated_ts,
  created_at,
  updated_at
from ranked
where rn = 1
