-- SCD2: setiap customer_unique_id punya tepat satu versi is_current = true.
select customer_unique_id,
       count(*) filter (where is_current) as current_versions,
       count(*)                           as versions
from {{ ref('dim_customer') }}
where customer_sk <> '-1'
group by customer_unique_id
having count(*) filter (where is_current) <> 1
