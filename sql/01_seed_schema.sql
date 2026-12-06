-- =====================================================================
-- 01_seed_schema.sql — 9 CSV Olist (Kaggle) di schema olist_seed
-- Data asli ±99 ribu order (2016-09 s.d. 2018-10). Dipakai sebagai
-- template untuk membangun OLTP inflated dan oleh simulator.
-- =====================================================================
drop table if exists olist_seed.customers, olist_seed.geolocation, olist_seed.order_items,
  olist_seed.order_payments, olist_seed.order_reviews, olist_seed.orders, olist_seed.products,
  olist_seed.sellers, olist_seed.product_category_name_translation cascade;

create table olist_seed.customers (
  customer_id              text primary key,
  customer_unique_id       text not null,
  customer_zip_code_prefix text,
  customer_city            text,
  customer_state           text
);

create table olist_seed.geolocation (
  geolocation_zip_code_prefix text,
  geolocation_lat             double precision,
  geolocation_lng             double precision,
  geolocation_city            text,
  geolocation_state           text
);

create table olist_seed.orders (
  order_id                      text primary key,
  customer_id                   text not null,
  order_status                  text not null,
  order_purchase_timestamp      timestamp not null,
  order_approved_at             timestamp,
  order_delivered_carrier_date  timestamp,
  order_delivered_customer_date timestamp,
  order_estimated_delivery_date timestamp
);

create table olist_seed.order_items (
  order_id            text not null,
  order_item_id       int  not null,
  product_id          text not null,
  seller_id           text not null,
  shipping_limit_date timestamp,
  price               numeric(10,2),
  freight_value       numeric(10,2),
  primary key (order_id, order_item_id)
);

create table olist_seed.order_payments (
  order_id             text not null,
  payment_sequential   int  not null,
  payment_type         text,
  payment_installments int,
  payment_value        numeric(10,2),
  primary key (order_id, payment_sequential)
);

create table olist_seed.order_reviews (
  review_id               text not null,
  order_id                text not null,
  review_score            smallint,
  review_comment_title    text,
  review_comment_message  text,
  review_creation_date    timestamp,
  review_answer_timestamp timestamp
);

create table olist_seed.products (
  product_id                 text primary key,
  product_category_name      text,
  product_name_lenght        numeric,
  product_description_lenght numeric,
  product_photos_qty         numeric,
  product_weight_g           numeric,
  product_length_cm          numeric,
  product_height_cm          numeric,
  product_width_cm           numeric
);

create table olist_seed.sellers (
  seller_id              text primary key,
  seller_zip_code_prefix text,
  seller_city            text,
  seller_state           text
);

create table olist_seed.product_category_name_translation (
  product_category_name         text primary key,
  product_category_name_english text
);
