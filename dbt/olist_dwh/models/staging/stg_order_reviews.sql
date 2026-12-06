-- Key = (review_id, order_id), BUKAN review_id saja:
-- di Olist review_id bisa muncul di lebih dari satu order.
with ranked as (
  select *,
         row_number() over (
           partition by review_id, order_id
           order by updated_at desc, _loaded_at desc
         ) as rn
  from {{ source('raw', 'order_reviews') }}
)
select
  review_id,
  order_id,
  review_score::smallint                  as review_score,
  nullif(trim(review_comment_title), '')   as review_comment_title,
  nullif(trim(review_comment_message), '') as review_comment_message,
  review_creation_date,
  review_answer_timestamp,
  updated_at
from ranked
where rn = 1
