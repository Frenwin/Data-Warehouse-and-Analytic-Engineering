-- 1 baris per (order_id, order_item_id)
with ranked as (
  select *,
         row_number() over (
           partition by order_id, order_item_id
           order by updated_at desc, _loaded_at desc
         ) as rn
  from {{ source('raw', 'order_items') }}
)
select
  order_id,
  order_item_id,
  product_id,
  seller_id,
  shipping_limit_date           as shipping_limit_ts,
  price::numeric(12,2)          as price,
  freight_value::numeric(12,2)  as freight_value,
  updated_at
from ranked
where rn = 1
