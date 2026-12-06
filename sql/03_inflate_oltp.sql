-- =====================================================================
-- 03_inflate_oltp.sql — membangun OLTP Olist "inflated" dari olist_seed
--
-- Ide: setiap order baru adalah salinan sebuah order asli (template) yang
-- dipindah ke tanggal baru. Durasi antar-milestone, isi keranjang,
-- pembayaran, dan review ikut template, sehingga distribusinya tetap
-- realistis. Volume harian mengikuti tren pertumbuhan, pola mingguan,
-- musim, dan lonjakan Black Friday.
--
-- Placeholder ${...} diisi oleh olist_dwh.inflate.build_oltp().
-- =====================================================================

select setseed(${seed});

-- ---------------------------------------------------------------------
-- 1. Parameter build (disimpan agar simulator tahu batas waktu as_of)
-- ---------------------------------------------------------------------
drop table if exists sim.build_params;

create table sim.build_params as
select ${target_orders}::int                                   as target_orders,
       date '${start_date}'                                    as start_date,
       date_trunc('second', now() at time zone 'UTC')::timestamp as as_of,
       ${growth}::float8                                       as growth,
       ${p_repeat}::float8                                     as p_repeat,
       ${p_move}::float8                                       as p_move,
       ${price_growth}::float8                                 as price_growth,
       ${seed}::float8                                         as seed,
       now()                                                   as built_at;

-- ---------------------------------------------------------------------
-- 2. Template: order asli Jan-2017 s.d. Aug-2018 (periode yang lengkap)
-- ---------------------------------------------------------------------
drop table if exists sim.tpl_orders;

create table sim.tpl_orders as
select row_number() over (order by o.order_id)::int                         as tpl_id,
       o.order_id                                                           as tpl_order_id,
       o.order_status,
       o.order_purchase_timestamp                                           as p_ts,
       o.order_purchase_timestamp::time                                     as p_time,
       o.order_approved_at - o.order_purchase_timestamp                     as d_approved,
       o.order_delivered_carrier_date - o.order_purchase_timestamp          as d_carrier,
       o.order_delivered_customer_date - o.order_purchase_timestamp         as d_delivered,
       o.order_estimated_delivery_date::date - o.order_purchase_timestamp::date as d_estimated_days,
       c.customer_zip_code_prefix                                           as zip,
       c.customer_city                                                      as city,
       c.customer_state                                                     as state
from olist_seed.orders o
join olist_seed.customers c using (customer_id)
where o.order_purchase_timestamp >= '2017-01-01'
  and o.order_purchase_timestamp <  '2018-09-01';

alter table sim.tpl_orders add primary key (tpl_id);

-- ---------------------------------------------------------------------
-- 3. Volume harian: tren × musim × hari dalam minggu × Black Friday × noise
-- ---------------------------------------------------------------------
drop table if exists sim.gen_days;

create table sim.gen_days as
with p as (select * from sim.build_params),
days as (
  select d::date                                      as day,
         (d::date - p.start_date) / 365.25            as t
  from p, generate_series(p.start_date::timestamp, p.as_of::date::timestamp, interval '1 day') d
),
black_friday as (
  select y, make_date(y, 11, 22) + ((4 - extract(dow from make_date(y, 11, 22))::int + 7) % 7) + 1 as bf_day
  from generate_series(2016, 2031) y
),
weighted as (
  select days.day, days.t,
         exp(p.growth * days.t)
         * (1 + 0.08 * sin(2 * pi() * (extract(doy from days.day) - 100) / 365.25))
         * case extract(isodow from days.day) when 6 then 0.82 when 7 then 0.78 else 1.08 end
         * case when days.day = bf.bf_day                                   then 4.5
                when days.day between bf.bf_day - 3 and bf.bf_day + 3       then 1.6
                when extract(month from days.day) = 12
                 and extract(day from days.day) <= 20                       then 1.15
                else 1 end
         * (0.92 + 0.16 * random())                                         as w
  from days
  cross join p
  left join black_friday bf on bf.y = extract(year from days.day)::int
)
select w.day, w.t, w.w,
       greatest(1, round(p.target_orders * w.w / sum(w.w) over ()))::int as n_orders
from weighted w cross join sim.build_params p;

-- ---------------------------------------------------------------------
-- 4. Slot order → pilih template acak → timestamp pembelian baru
-- ---------------------------------------------------------------------
drop table if exists sim.gen_orders;

create table sim.gen_orders as
with slots as (
  select g.day, g.t
  from sim.gen_days g
  cross join lateral generate_series(1, g.n_orders) s(slot)
),
picked as (
  select day, t,
         1 + floor(random() * (select count(*) from sim.tpl_orders))::int as tpl_id,
         random() as r_new, random() as r_pick, random() as r_move, random() as r_price
  from slots
)
select row_number() over (order by p.day + t.p_time, p.tpl_id, p.r_new)::bigint as gen_seq,
       p.day, p.t, p.tpl_id, p.r_new, p.r_pick, p.r_move,
       (p.day + t.p_time)::timestamp                                          as purchase_ts,
       (power(1 + bp.price_growth, p.t) * (0.97 + 0.06 * p.r_price))::numeric(12,6) as price_mult
from picked p
join sim.tpl_orders t using (tpl_id)
cross join sim.build_params bp
where p.day + t.p_time <= bp.as_of;

alter table sim.gen_orders add primary key (gen_seq);

-- ---------------------------------------------------------------------
-- 5. Customer: baru vs kembali (repeat), dengan perpindahan alamat
--    - order ke-n memilih "orang" lama dengan peluang p_repeat, condong
--      ke customer yang baru-baru ini belanja (power 4) → retensi meluruh
--    - sebagian order repeat memakai alamat baru (pindah) dan alamat itu
--      dipakai seterusnya → bahan SCD2 di dim_customer
-- ---------------------------------------------------------------------
drop table if exists sim.gen_customers;

create table sim.gen_customers as
with flagged as (
  select g.gen_seq, g.tpl_id, g.r_pick, g.r_move,
         (g.r_new >= bp.p_repeat or g.gen_seq <= 1000) as is_new
  from sim.gen_orders g cross join sim.build_params bp
),
counted as (
  select *, sum(is_new::int) over (order by gen_seq) as persons_so_far
  from flagged
),
assigned as (
  select gen_seq, tpl_id, r_move, is_new,
         case when is_new then persons_so_far
              else greatest(1, persons_so_far - floor(persons_so_far * power(r_pick, 4))::bigint)
         end as person_id
  from counted
),
moves as (
  select a.*,
         sum((a.is_new or a.r_move < bp.p_move)::int)
           over (partition by a.person_id order by a.gen_seq) as addr_grp
  from assigned a cross join sim.build_params bp
),
addr as (
  select m.*,
         first_value(m.tpl_id) over (partition by m.person_id, m.addr_grp order by m.gen_seq) as addr_tpl_id
  from moves m
)
select a.gen_seq,
       a.person_id,
       a.is_new,
       md5('olist-person-'   || a.person_id) as customer_unique_id,
       md5('olist-customer-' || a.gen_seq)   as customer_id,
       t.zip, t.city, t.state
from addr a
join sim.tpl_orders t on t.tpl_id = a.addr_tpl_id;

alter table sim.gen_customers add primary key (gen_seq);

-- ---------------------------------------------------------------------
-- 6. Isi OLTP
-- ---------------------------------------------------------------------
insert into oltp.product_category_name_translation
  (product_category_name, product_category_name_english, created_at, updated_at)
select product_category_name, product_category_name_english,
       (start_date - interval '1 month') at time zone 'UTC',
       (start_date - interval '1 month') at time zone 'UTC'
from olist_seed.product_category_name_translation cross join sim.build_params;

insert into oltp.products
select product_id, product_category_name,
       product_name_lenght::int, product_description_lenght::int, product_photos_qty::int,
       product_weight_g::int, product_length_cm::int, product_height_cm::int, product_width_cm::int,
       (start_date - interval '1 month') at time zone 'UTC',
       (start_date - interval '1 month') at time zone 'UTC'
from olist_seed.products cross join sim.build_params;

insert into oltp.sellers
select seller_id, seller_zip_code_prefix, seller_city, seller_state,
       (start_date - interval '1 month') at time zone 'UTC',
       (start_date - interval '1 month') at time zone 'UTC'
from olist_seed.sellers cross join sim.build_params;

insert into oltp.geolocation
  (geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, geolocation_city, geolocation_state,
   created_at, updated_at)
select geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, geolocation_city, geolocation_state,
       (start_date - interval '1 month') at time zone 'UTC',
       (start_date - interval '1 month') at time zone 'UTC'
from olist_seed.geolocation cross join sim.build_params;

insert into oltp.customers
select c.customer_id, c.customer_unique_id, c.zip, c.city, c.state,
       g.purchase_ts at time zone 'UTC', g.purchase_ts at time zone 'UTC'
from sim.gen_customers c
join sim.gen_orders g using (gen_seq);

-- milestone yang jatuh setelah as_of belum terjadi → NULL dan status diturunkan
insert into oltp.orders
with base as (
  select g.gen_seq, g.purchase_ts, t.order_status as tpl_status, t.d_delivered, t.d_carrier,
         c.customer_id, bp.as_of,
         g.purchase_ts + t.d_approved                     as approved_ts,
         g.purchase_ts + t.d_carrier                      as carrier_ts,
         g.purchase_ts + t.d_delivered                    as delivered_ts,
         g.purchase_ts::date + t.d_estimated_days         as estimated_ts
  from sim.gen_orders g
  join sim.tpl_orders t    using (tpl_id)
  join sim.gen_customers c using (gen_seq)
  cross join sim.build_params bp
),
eff as (
  select b.*,
         case when approved_ts  <= as_of then approved_ts  end as approved_eff,
         case when carrier_ts   <= as_of then carrier_ts   end as carrier_eff,
         case when delivered_ts <= as_of then delivered_ts end as delivered_eff
  from base b
),
open_status as (
  select e.*,
         case when as_of - approved_eff < interval '12 hours' then 'approved'
              when as_of - approved_eff < interval '36 hours' then 'invoiced'
              else 'processing' end as approved_stage
  from eff e
)
select md5('olist-order-' || gen_seq),
       customer_id,
       case tpl_status
         when 'delivered' then
           case when delivered_eff is not null
                  or (d_delivered is null and (carrier_eff is not null or d_carrier is null)) then 'delivered'
                when carrier_eff  is not null then 'shipped'
                when approved_eff is not null then approved_stage
                else 'created' end
         when 'shipped' then
           case when carrier_eff  is not null then 'shipped'
                when approved_eff is not null then approved_stage
                else 'created' end
         when 'invoiced'   then case when approved_eff is not null then 'invoiced'   else 'created' end
         when 'processing' then case when approved_eff is not null then 'processing' else 'created' end
         when 'approved'   then case when approved_eff is not null then 'approved'   else 'created' end
         else tpl_status
       end,
       purchase_ts,
       approved_eff,
       carrier_eff,
       delivered_eff,
       estimated_ts,
       purchase_ts at time zone 'UTC',
       greatest(purchase_ts, approved_eff, carrier_eff, delivered_eff) at time zone 'UTC'
from open_status;

insert into oltp.order_items
select md5('olist-order-' || g.gen_seq),
       i.order_item_id,
       i.product_id,
       i.seller_id,
       g.purchase_ts + (i.shipping_limit_date - t.p_ts),
       round(i.price * g.price_mult, 2),
       round(i.freight_value * g.price_mult, 2),
       g.purchase_ts at time zone 'UTC',
       g.purchase_ts at time zone 'UTC'
from sim.gen_orders g
join sim.tpl_orders t on t.tpl_id = g.tpl_id
join olist_seed.order_items i on i.order_id = t.tpl_order_id;

insert into oltp.order_payments
select md5('olist-order-' || g.gen_seq),
       p.payment_sequential,
       p.payment_type,
       p.payment_installments,
       round(p.payment_value * g.price_mult, 2),
       g.purchase_ts at time zone 'UTC',
       g.purchase_ts at time zone 'UTC'
from sim.gen_orders g
join sim.tpl_orders t on t.tpl_id = g.tpl_id
join olist_seed.order_payments p on p.order_id = t.tpl_order_id;

-- review_id = hash(review asli + tanggal): template yang sama terpilih dua kali
-- pada hari yang sama menghasilkan review_id yang sama untuk order berbeda,
-- meniru keanehan data Olist asli (review_id tidak unik antar order, ±0.5-1%).
insert into oltp.order_reviews
with rv as (
  select md5(r.review_id || '-' || to_char(g.day, 'YYYYMMDD'))           as review_id,
         md5('olist-order-' || g.gen_seq)                              as order_id,
         r.review_score,
         r.review_comment_title,
         r.review_comment_message,
         g.purchase_ts + (r.review_creation_date - t.p_ts)             as creation_ts,
         g.purchase_ts + (r.review_answer_timestamp - t.p_ts)          as answer_ts,
         bp.as_of
  from sim.gen_orders g
  join sim.tpl_orders t on t.tpl_id = g.tpl_id
  join olist_seed.order_reviews r on r.order_id = t.tpl_order_id
  cross join sim.build_params bp
)
select review_id, order_id, review_score, review_comment_title, review_comment_message,
       creation_ts,
       case when answer_ts <= as_of then answer_ts end,
       creation_ts at time zone 'UTC',
       coalesce(case when answer_ts <= as_of then answer_ts end, creation_ts) at time zone 'UTC'
from rv
where creation_ts <= as_of;

-- ---------------------------------------------------------------------
-- 7. Constraint & index (setelah bulk load)
-- ---------------------------------------------------------------------
alter table oltp.customers   add primary key (customer_id);
alter table oltp.geolocation add primary key (geolocation_id);
alter table oltp.orders      add primary key (order_id);
alter table oltp.order_items add primary key (order_id, order_item_id);
alter table oltp.order_payments add primary key (order_id, payment_sequential);
alter table oltp.order_reviews  add primary key (review_id, order_id);
alter table oltp.products    add primary key (product_id);
alter table oltp.sellers     add primary key (seller_id);
alter table oltp.product_category_name_translation add primary key (product_category_name);

alter table oltp.orders         add foreign key (customer_id) references oltp.customers;
alter table oltp.order_items    add foreign key (order_id)    references oltp.orders;
alter table oltp.order_items    add foreign key (product_id)  references oltp.products;
alter table oltp.order_items    add foreign key (seller_id)   references oltp.sellers;
alter table oltp.order_payments add foreign key (order_id)    references oltp.orders;
alter table oltp.order_reviews  add foreign key (order_id)    references oltp.orders;

-- index updated_at: dipakai extract incremental (watermark)
create index on oltp.customers (updated_at);
create index on oltp.geolocation (updated_at);
create index on oltp.orders (updated_at);
create index on oltp.order_items (updated_at);
create index on oltp.order_payments (updated_at);
create index on oltp.order_reviews (updated_at);
create index on oltp.products (updated_at);
create index on oltp.sellers (updated_at);
create index on oltp.product_category_name_translation (updated_at);

-- index aplikasi: customer lookup, order terbuka (simulator), query per tanggal
create index on oltp.customers (customer_unique_id);
create index on oltp.orders (customer_id);
create index on oltp.orders (order_purchase_timestamp);
create index on oltp.order_reviews (order_id);
create index on oltp.orders (order_status)
  where order_status in ('created', 'approved', 'invoiced', 'processing', 'shipped');

analyze oltp.customers;
analyze oltp.geolocation;
analyze oltp.orders;
analyze oltp.order_items;
analyze oltp.order_payments;
analyze oltp.order_reviews;
analyze oltp.products;
analyze oltp.sellers;
analyze oltp.product_category_name_translation;
