{{ config(indexes=[{'columns': ['seller_sk'], 'unique': True}]) }}

-- SCD Type 1
select md5(seller_id)          as seller_sk,
       seller_id,
       seller_city,
       seller_state,
       seller_zip_code_prefix,
       updated_at
from {{ ref('stg_sellers') }}
union all
select '-1', 'unknown', null, null, null, null
