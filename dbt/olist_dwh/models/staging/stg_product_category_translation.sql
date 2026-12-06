-- 1 baris per kategori Portugis
with ranked as (
  select *,
         row_number() over (
           partition by product_category_name
           order by updated_at desc, _loaded_at desc
         ) as rn
  from {{ source('raw', 'product_category_name_translation') }}
)
select
  trim(product_category_name)          as category_name_pt,
  trim(product_category_name_english)  as category_name_en,
  updated_at
from ranked
where rn = 1
