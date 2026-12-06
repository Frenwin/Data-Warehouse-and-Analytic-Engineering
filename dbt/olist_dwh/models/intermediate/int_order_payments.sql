-- grain order: total pembayaran dan cicilan maksimum per order
select order_id,
       sum(payment_value)        as payment_total,
       max(payment_installments) as max_installments,
       count(*)                  as payment_count,
       max(updated_at)           as updated_at
from {{ ref('stg_order_payments') }}
group by order_id
