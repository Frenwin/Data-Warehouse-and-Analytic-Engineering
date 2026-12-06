-- Rekonsiliasi: GMV per bulan di OLTP harus sama dengan GMV di marts.
-- Gagal jika ada baris yang dikembalikan (selisih > 0.01 BRL).
with oltp as (
  select date_trunc('month', o.order_purchase_timestamp) as month,
         sum(i.price) as gmv
  from {{ source('oltp', 'orders') }} o
  join {{ source('oltp', 'order_items') }} i using (order_id)
  where o.order_status not in ('canceled', 'unavailable')
  group by 1
),
mart as (
  select date_trunc('month', purchase_ts) as month,
         sum(price) as gmv
  from {{ ref('fact_order_item') }}
  where order_status not in ('canceled', 'unavailable')
  group by 1
)
select coalesce(oltp.month, mart.month) as month,
       oltp.gmv as oltp_gmv,
       mart.gmv as mart_gmv
from oltp
full join mart using (month)
where abs(coalesce(oltp.gmv, 0) - coalesce(mart.gmv, 0)) > 0.01
