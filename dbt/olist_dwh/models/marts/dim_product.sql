{{ config(indexes=[{'columns': ['product_sk'], 'unique': True}]) }}

-- SCD Type 1: koreksi kategori menimpa nilai lama (laporan historis ikut berubah — memang diinginkan)
select md5(product_id)            as product_sk,
       product_id,
       category_name_pt,
       category_name_en,
       weight_g,
       length_cm,
       height_cm,
       width_cm,
       photos_qty,
       product_name_length,
       product_description_length,
       updated_at
from {{ ref('stg_products') }}
union all
select '-1', 'unknown', 'unknown', 'unknown', null, null, null, null, null, null, null, null
