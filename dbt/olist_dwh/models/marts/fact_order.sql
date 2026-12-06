{{ config(
    materialized='incremental',
    unique_key='order_id',
    indexes=[
      {'columns': ['order_id'], 'unique': True},
      {'columns': ['purchase_ts']},
      {'columns': ['customer_sk']}
    ]
) }}

-- Grain: 1 baris = 1 order. Accumulating snapshot: di-upsert setiap kali order
-- melewati milestone (approved → dikirim kurir → diterima) atau mendapat payment/review baru.
with items as (
  select order_id,
         count(*)           as item_count,
         sum(price)         as order_value,
         sum(freight_value) as freight_total,
         max(updated_at)    as updated_at
  from {{ ref('stg_order_items') }}
  group by order_id
)
select
  o.order_id,
  coalesce(c.customer_sk, '-1')                                   as customer_sk,
  to_char(o.purchase_ts, 'YYYYMMDD')::int                         as purchase_date_sk,
  coalesce(to_char(o.approved_ts,  'YYYYMMDD')::int, -1)          as approved_date_sk,
  coalesce(to_char(o.carrier_ts,   'YYYYMMDD')::int, -1)          as carrier_date_sk,
  coalesce(to_char(o.delivered_ts, 'YYYYMMDD')::int, -1)          as delivered_date_sk,
  coalesce(to_char(o.estimated_ts, 'YYYYMMDD')::int, -1)          as estimated_date_sk,
  o.order_status,
  o.purchase_ts,
  coalesce(i.item_count, 0)                                       as item_count,
  coalesce(i.order_value, 0)                                      as order_value,
  coalesce(i.freight_total, 0)                                    as freight_total,
  pay.payment_total,
  pay.max_installments,
  extract(epoch from o.delivered_ts - o.purchase_ts) / 86400.0    as delivery_days,
  o.order_status = 'delivered'                                    as is_delivered,
  o.delivered_ts::date > o.estimated_ts::date                     as is_late,
  o.order_status = 'canceled'                                     as is_canceled,
  r.review_score,
  greatest(o.updated_at, i.updated_at, pay.updated_at, r.updated_at) as updated_at
from {{ ref('stg_orders') }} o
join {{ ref('stg_customers') }} sc on sc.customer_id = o.customer_id
left join {{ ref('dim_customer') }} c
       on c.customer_unique_id = sc.customer_unique_id
      and o.purchase_ts >= c.valid_from and o.purchase_ts < c.valid_to
left join items i                             on i.order_id   = o.order_id
left join {{ ref('int_order_payments') }} pay on pay.order_id = o.order_id
left join {{ ref('int_order_reviews') }}  r   on r.order_id   = o.order_id
{% if is_incremental() %}
where greatest(o.updated_at, i.updated_at, pay.updated_at, r.updated_at)
      > (select max(updated_at) from {{ this }})
{% endif %}
