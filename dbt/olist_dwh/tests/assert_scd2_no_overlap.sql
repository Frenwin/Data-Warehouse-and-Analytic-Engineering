-- SCD2: rentang valid_from/valid_to per customer tidak boleh tumpang tindih atau berlubang.
-- valid_to versi ke-n harus sama persis dengan valid_from versi ke-(n+1).
with v as (
  select customer_unique_id, customer_sk, valid_from, valid_to,
         lead(valid_from) over (partition by customer_unique_id order by valid_from) as next_valid_from
  from {{ ref('dim_customer') }}
  where customer_sk <> '-1'
)
select *
from v
where valid_from >= valid_to
   or (next_valid_from is not null and next_valid_from <> valid_to)
