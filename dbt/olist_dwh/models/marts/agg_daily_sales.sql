{{ config(indexes=[{'columns': ['sale_date']}, {'columns': ['customer_state']}]) }}

-- Agregat harian × state (sudah difilter status GMV) untuk panel time series Grafana.
-- Satu order hanya punya satu tanggal beli dan satu state, sehingga `orders` aman dijumlahkan.
select
  f.purchase_ts::date::timestamp            as sale_date,
  f.purchase_date_sk,
  coalesce(c.customer_state, 'unknown')     as customer_state,
  sum(f.price)                              as gmv,
  count(distinct f.order_id)                as orders,
  count(*)                                  as items,
  sum(f.freight_value)                      as freight
from {{ ref('fact_order_item') }} f
left join {{ ref('dim_customer') }} c using (customer_sk)
where f.order_status not in ('canceled', 'unavailable')
group by 1, 2, 3
