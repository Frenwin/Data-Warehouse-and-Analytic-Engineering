-- Rekonsiliasi: jumlah order per bulan per status di OLTP = fact_order.
-- Menangkap baris hilang di EL, join inner yang membuang order, atau upsert yang gagal.
with oltp as (
  select date_trunc('month', order_purchase_timestamp) as month,
         order_status,
         count(*) as orders
  from {{ source('oltp', 'orders') }}
  group by 1, 2
),
mart as (
  select date_trunc('month', purchase_ts) as month,
         order_status,
         count(*) as orders
  from {{ ref('fact_order') }}
  group by 1, 2
)
select coalesce(oltp.month, mart.month)               as month,
       coalesce(oltp.order_status, mart.order_status) as order_status,
       oltp.orders as oltp_orders,
       mart.orders as mart_orders
from oltp
full join mart on mart.month = oltp.month and mart.order_status = oltp.order_status
where coalesce(oltp.orders, 0) <> coalesce(mart.orders, 0)
