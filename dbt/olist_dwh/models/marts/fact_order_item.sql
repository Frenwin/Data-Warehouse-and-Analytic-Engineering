{{ config(
    materialized='incremental',
    unique_key=['order_id', 'order_item_id'],
    indexes=[
      {'columns': ['order_id', 'order_item_id'], 'unique': True},
      {'columns': ['purchase_ts']},
      {'columns': ['product_sk']},
      {'columns': ['seller_sk']},
      {'columns': ['customer_sk']}
    ]
) }}

-- Grain: 1 baris = 1 produk yang dibeli dalam 1 order (order_id + order_item_id). Transaction fact.
select
  i.order_id,
  i.order_item_id,
  coalesce(p.product_sk,  '-1')              as product_sk,
  coalesce(s.seller_sk,   '-1')              as seller_sk,
  coalesce(c.customer_sk, '-1')              as customer_sk,
  to_char(o.purchase_ts, 'YYYYMMDD')::int    as purchase_date_sk,
  o.purchase_ts,
  o.order_status,
  i.price,
  i.freight_value,
  greatest(i.updated_at, o.updated_at)       as updated_at
from {{ ref('stg_order_items') }} i
join {{ ref('stg_orders') }}      o  using (order_id)
join {{ ref('stg_customers') }}   sc on sc.customer_id = o.customer_id
left join {{ ref('dim_customer') }} c
       on c.customer_unique_id = sc.customer_unique_id
      and o.purchase_ts >= c.valid_from
      and o.purchase_ts <  c.valid_to          -- SCD2: versi yang berlaku saat order dibuat
left join {{ ref('dim_product') }} p on p.product_id = i.product_id
left join {{ ref('dim_seller') }}  s on s.seller_id  = i.seller_id
{% if is_incremental() %}
where greatest(i.updated_at, o.updated_at) > (select max(updated_at) from {{ this }})
{% endif %}
