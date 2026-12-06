-- Konsistensi drill-across: total order_value di fact_order (grain order)
-- harus sama dengan total price di fact_order_item (grain item).
with a as (select coalesce(sum(order_value), 0) as v from {{ ref('fact_order') }}),
     b as (select coalesce(sum(price), 0)       as v from {{ ref('fact_order_item') }})
select a.v as fact_order_value, b.v as fact_order_item_price
from a cross join b
where abs(a.v - b.v) > 0.01
