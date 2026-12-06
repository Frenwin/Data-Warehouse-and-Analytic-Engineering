{{ config(
    materialized='incremental',
    unique_key=['order_id', 'payment_sequential'],
    indexes=[
      {'columns': ['order_id', 'payment_sequential'], 'unique': True},
      {'columns': ['purchase_ts']}
    ]
) }}

-- Grain: 1 baris = 1 metode pembayaran dalam 1 order (order_id + payment_sequential).
-- payment_type disimpan sebagai degenerate attribute (tanpa dimensi sendiri).
select
  p.order_id,
  p.payment_sequential,
  coalesce(c.customer_sk, '-1')               as customer_sk,
  to_char(o.purchase_ts, 'YYYYMMDD')::int     as purchase_date_sk,
  o.purchase_ts,
  o.order_status,
  p.payment_type,
  p.payment_installments,
  p.payment_value,
  greatest(p.updated_at, o.updated_at)        as updated_at
from {{ ref('stg_order_payments') }} p
join {{ ref('stg_orders') }}    o  using (order_id)
join {{ ref('stg_customers') }} sc on sc.customer_id = o.customer_id
left join {{ ref('dim_customer') }} c
       on c.customer_unique_id = sc.customer_unique_id
      and o.purchase_ts >= c.valid_from and o.purchase_ts < c.valid_to
{% if is_incremental() %}
where greatest(p.updated_at, o.updated_at) > (select max(updated_at) from {{ this }})
{% endif %}
