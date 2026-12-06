-- grain order: 1 review terbaru per order
-- (updated_at sebagai tie-breaker: review yang diedit customer menggantikan versi lama)
select distinct on (order_id)
       order_id,
       review_id,
       review_score,
       review_answer_timestamp,
       updated_at
from {{ ref('stg_order_reviews') }}
order by order_id, review_answer_timestamp desc nulls last, updated_at desc
