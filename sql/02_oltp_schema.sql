-- =====================================================================
-- 02_oltp_schema.sql — sistem transaksi (sumber) schema oltp
-- 9 tabel Olist dengan nama kolom asli (termasuk salah eja *_lenght)
-- + created_at / updated_at. Constraint & index dibuat SETELAH bulk load
-- (lihat 03_inflate_oltp.sql) agar insert jutaan baris lebih cepat.
-- =====================================================================
drop table if exists oltp.order_reviews, oltp.order_payments, oltp.order_items, oltp.orders,
  oltp.customers, oltp.products, oltp.sellers, oltp.product_category_name_translation,
  oltp.geolocation cascade;

create table oltp.customers (
  customer_id              text not null,
  customer_unique_id       text not null,
  customer_zip_code_prefix text,
  customer_city            text,
  customer_state           text,
  created_at               timestamptz not null default now(),
  updated_at               timestamptz not null default now()
);

create table oltp.geolocation (
  geolocation_id              bigint generated always as identity,
  geolocation_zip_code_prefix text,
  geolocation_lat             double precision,
  geolocation_lng             double precision,
  geolocation_city            text,
  geolocation_state           text,
  created_at                  timestamptz not null default now(),
  updated_at                  timestamptz not null default now()
);

create table oltp.orders (
  order_id                      text not null,
  customer_id                   text not null,
  order_status                  text not null,
  order_purchase_timestamp      timestamp not null,
  order_approved_at             timestamp,
  order_delivered_carrier_date  timestamp,
  order_delivered_customer_date timestamp,
  order_estimated_delivery_date timestamp,
  created_at                    timestamptz not null default now(),
  updated_at                    timestamptz not null default now()
);

create table oltp.order_items (
  order_id            text not null,
  order_item_id       int  not null,
  product_id          text not null,
  seller_id           text not null,
  shipping_limit_date timestamp,
  price               numeric(10,2) not null,
  freight_value       numeric(10,2) not null,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);

create table oltp.order_payments (
  order_id             text not null,
  payment_sequential   int  not null,
  payment_type         text not null,
  payment_installments int,
  payment_value        numeric(10,2) not null,
  created_at           timestamptz not null default now(),
  updated_at           timestamptz not null default now()
);

create table oltp.order_reviews (
  review_id               text not null,
  order_id                text not null,
  review_score            smallint not null,
  review_comment_title    text,
  review_comment_message  text,
  review_creation_date    timestamp,
  review_answer_timestamp timestamp,
  created_at              timestamptz not null default now(),
  updated_at              timestamptz not null default now()
);

create table oltp.products (
  product_id                 text not null,
  product_category_name      text,
  product_name_lenght        int,
  product_description_lenght int,
  product_photos_qty         int,
  product_weight_g           int,
  product_length_cm          int,
  product_height_cm          int,
  product_width_cm           int,
  created_at                 timestamptz not null default now(),
  updated_at                 timestamptz not null default now()
);

create table oltp.sellers (
  seller_id              text not null,
  seller_zip_code_prefix text,
  seller_city            text,
  seller_state           text,
  created_at             timestamptz not null default now(),
  updated_at             timestamptz not null default now()
);

create table oltp.product_category_name_translation (
  product_category_name         text not null,
  product_category_name_english text,
  created_at                    timestamptz not null default now(),
  updated_at                    timestamptz not null default now()
);

-- Aplikasi OLTP selalu menyentuh updated_at saat UPDATE → trigger.
-- (INSERT historis boleh mengisi created_at/updated_at secara eksplisit.)
create or replace function oltp.touch_updated_at() returns trigger
language plpgsql as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

do $$
declare t text;
begin
  foreach t in array array['customers','geolocation','orders','order_items','order_payments',
                           'order_reviews','products','sellers','product_category_name_translation']
  loop
    execute format('create trigger trg_touch_%1$s before update on oltp.%1$I
                    for each row execute function oltp.touch_updated_at()', t);
  end loop;
end
$$;
