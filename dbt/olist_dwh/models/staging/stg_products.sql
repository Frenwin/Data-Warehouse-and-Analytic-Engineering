-- 1 baris per product_id.
-- * perbaiki kolom Olist yang salah eja: product_name_lenght -> product_name_length
-- * gabungkan terjemahan kategori; kategori null -> 'unknown',
--   kategori tanpa terjemahan Inggris memakai nama Portugis-nya
with ranked as (
  select *,
         row_number() over (
           partition by product_id
           order by updated_at desc, _loaded_at desc
         ) as rn
  from {{ source('raw', 'products') }}
),
translation as (
  select * from {{ ref('stg_product_category_translation') }}
)
select
  p.product_id,
  coalesce(nullif(trim(p.product_category_name), ''), 'unknown')                   as category_name_pt,
  coalesce(t.category_name_en, nullif(trim(p.product_category_name), ''), 'unknown') as category_name_en,
  p.product_name_lenght         as product_name_length,
  p.product_description_lenght  as product_description_length,
  p.product_photos_qty          as photos_qty,
  p.product_weight_g            as weight_g,
  p.product_length_cm           as length_cm,
  p.product_height_cm           as height_cm,
  p.product_width_cm            as width_cm,
  greatest(p.updated_at, t.updated_at) as updated_at
from ranked p
left join translation t on t.category_name_pt = trim(p.product_category_name)
where p.rn = 1
