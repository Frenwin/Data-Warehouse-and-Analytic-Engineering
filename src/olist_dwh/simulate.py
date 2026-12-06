"""Simulator aktivitas OLTP harian (padanan `make simulate` di PRD), dengan opsi --inject-dq.

Satu panggilan `simulate()` = satu batch aktivitas aplikasi, dijalankan dalam SATU transaksi:
  1. order baru (customer baru / customer lama) + item + payment
  2. order terbuka bergerak ke milestone berikutnya (approved → invoiced → processing → shipped → delivered)
     dan sebagian kecil dibatalkan  → fact_order (accumulating snapshot) harus di-upsert
  3. review baru untuk order yang baru diterima (skor lebih rendah bila terlambat) + sebagian review diedit
  4. customer pindah alamat                           → versi baru di dim_customer (SCD2)
  5. koreksi kategori produk                          → dim_product ditimpa (SCD1)
  6. (opsional) inject_dq: price <= 0, delivered < purchase, status tidak dikenal
Semua UPDATE otomatis mengisi updated_at = now() lewat trigger oltp.touch_updated_at.
"""
from __future__ import annotations

import json

import pandas as pd

from .db import connect, query

SETUP_SQL = """
create table if not exists sim.run_log (
  sim_run_id      bigserial primary key,
  ran_at          timestamptz not null default now(),
  params          jsonb,
  summary         jsonb
);
create table if not exists sim.events (
  sim_run_id  bigint not null,
  event       text   not null,
  key         text   not null,
  detail      jsonb
);
create table if not exists sim.dq_injections (
  injection_id bigserial primary key,
  sim_run_id   bigint not null,
  kind         text   not null,
  table_name   text   not null,
  pk           jsonb  not null,
  original     jsonb,
  injected     jsonb,
  fixed_at     timestamptz
);
"""

OPEN_STATUSES = "('created', 'approved', 'invoiced', 'processing', 'shipped')"


def setup() -> None:
    with connect() as conn:
        for stmt in SETUP_SQL.split(";"):
            if stmt.strip():
                conn.execute(stmt)


def _exec(conn, sql: str, params=None) -> int:
    return conn.execute(sql, params).rowcount


def simulate(n_orders: int = 1200, p_repeat: float = 0.08, n_address_changes: int = 300,
             n_category_fixes: int = 10, inject_dq: bool = False, seed: float | None = None,
             verbose: bool = True) -> dict:
    """Jalankan satu batch aktivitas OLTP. Mengembalikan ringkasan jumlah baris per jenis aktivitas."""
    setup()
    params = dict(n_orders=n_orders, p_repeat=p_repeat, n_address_changes=n_address_changes,
                  n_category_fixes=n_category_fixes, inject_dq=inject_dq, seed=seed)
    s: dict[str, int] = {}
    with connect() as conn, conn.transaction():
        if seed is not None:
            conn.execute("select setseed(%s)", (seed,))
        run_id = conn.execute("insert into sim.run_log (params) values (%s) returning sim_run_id",
                              (json.dumps(params),)).fetchone()[0]
        conn.execute("create temp table sim_clock on commit drop as "
                     "select date_trunc('second', now() at time zone 'UTC')::timestamp as ts")

        # ---------------------------------------------------------------- 1. order baru
        conn.execute("""
        create temp table sim_new on commit drop as
        with tpl as (
          select t.*, row_number() over () as k
          from (select * from sim.tpl_orders where order_status = 'delivered' order by random() limit %(n)s) t
        ),
        returning_pool as (
          -- customer lama (aktif 180 hari terakhir), alamat = versi terbaru
          select row_number() over () as r, x.*
          from (
            select distinct on (customer_unique_id)
                   customer_unique_id, customer_zip_code_prefix as zip, customer_city as city,
                   customer_state as state
            from oltp.customers
            where customer_unique_id in (
              select customer_unique_id from oltp.customers
              where created_at > now() - interval '180 days'
              order by random() limit greatest(1, (%(n)s * %(p)s * 2)::int))
            order by customer_unique_id, updated_at desc
          ) x
        ),
        flagged as (
          select tpl.*, random() < %(p)s as is_returning,
                 1 + floor(random() * greatest(1, (select count(*) from returning_pool)))::int as r_pick,
                 random() as r_status, random() as r_time, random() as r_price
          from tpl
        )
        select f.k,
               md5('sim-order-' || %(run)s || '-' || f.k || '-' || random()::text)    as order_id,
               md5('sim-customer-' || %(run)s || '-' || f.k || '-' || random()::text) as customer_id,
               case when f.is_returning and rp.customer_unique_id is not null then rp.customer_unique_id
                    else md5('sim-person-' || %(run)s || '-' || f.k || '-' || random()::text) end as customer_unique_id,
               case when f.is_returning and rp.customer_unique_id is not null then rp.zip   else f.zip   end as zip,
               case when f.is_returning and rp.customer_unique_id is not null then rp.city  else f.city  end as city,
               case when f.is_returning and rp.customer_unique_id is not null then rp.state else f.state end as state,
               f.is_returning and rp.customer_unique_id is not null as is_returning,
               f.tpl_order_id,
               f.p_ts                                                               as tpl_purchase_ts,
               c.ts - f.r_time * interval '50 minutes'                              as purchase_ts,
               f.r_status,
               f.d_estimated_days,
               (power(1 + bp.price_growth, (c.ts::date - bp.start_date) / 365.25)
                 * (0.97 + 0.06 * f.r_price))::numeric(12,6)                        as price_mult
        from flagged f
        left join returning_pool rp on rp.r = f.r_pick
        cross join sim_clock c
        cross join sim.build_params bp
        """, {"n": n_orders, "p": p_repeat, "run": run_id})

        s["customers_new_rows"] = _exec(conn, """
            insert into oltp.customers
              (customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state)
            select customer_id, customer_unique_id, zip, city, state from sim_new""")
        s["orders_new"] = _exec(conn, """
            insert into oltp.orders
              (order_id, customer_id, order_status, order_purchase_timestamp, order_approved_at,
               order_estimated_delivery_date)
            select n.order_id, n.customer_id,
                   case when n.r_status < 0.6 then 'approved' else 'created' end,
                   n.purchase_ts,
                   case when n.r_status < 0.6
                        then least(c.ts, n.purchase_ts + interval '2 minutes' + n.r_status * interval '15 minutes') end,
                   n.purchase_ts::date + n.d_estimated_days
            from sim_new n cross join sim_clock c""")
        s["orders_new_returning_customer"] = conn.execute(
            "select count(*) from sim_new where is_returning").fetchone()[0]
        s["order_items_new"] = _exec(conn, """
            insert into oltp.order_items
              (order_id, order_item_id, product_id, seller_id, shipping_limit_date, price, freight_value)
            select n.order_id, i.order_item_id, i.product_id, i.seller_id,
                   n.purchase_ts + (i.shipping_limit_date - n.tpl_purchase_ts),
                   round(i.price * n.price_mult, 2), round(i.freight_value * n.price_mult, 2)
            from sim_new n join olist_seed.order_items i on i.order_id = n.tpl_order_id""")
        s["order_payments_new"] = _exec(conn, """
            insert into oltp.order_payments
              (order_id, payment_sequential, payment_type, payment_installments, payment_value)
            select n.order_id, p.payment_sequential, p.payment_type, p.payment_installments,
                   round(p.payment_value * n.price_mult, 2)
            from sim_new n join olist_seed.order_payments p on p.order_id = n.tpl_order_id""")

        # ---------------------------------------------------------------- 2. milestone order terbuka
        # hanya order 60 hari terakhir (order lama yang "macet" di template dibiarkan)
        recent = "order_purchase_timestamp > (select ts from sim_clock) - interval '60 days'"
        s["orders_approved"] = _exec(conn, f"""
            update oltp.orders set order_status = 'approved',
                   order_approved_at = least((select ts from sim_clock),
                                             order_purchase_timestamp + interval '10 minutes' + random() * interval '8 hours')
            where order_status = 'created' and {recent}
              and order_purchase_timestamp < (select ts from sim_clock) - interval '20 minutes'
              and order_id not in (select order_id from sim_new)
              and random() < 0.85""")
        s["orders_invoiced"] = _exec(conn, f"""
            update oltp.orders set order_status = 'invoiced'
            where order_status = 'approved' and {recent}
              and order_approved_at < (select ts from sim_clock) - interval '6 hours' and random() < 0.7""")
        s["orders_processing"] = _exec(conn, f"""
            update oltp.orders set order_status = 'processing'
            where order_status = 'invoiced' and {recent}
              and order_approved_at < (select ts from sim_clock) - interval '18 hours' and random() < 0.7""")
        shipped = conn.execute(f"""
            update oltp.orders set order_status = 'shipped',
                   order_delivered_carrier_date = greatest(order_approved_at + interval '1 hour',
                                                           (select ts from sim_clock) - random() * interval '6 hours')
            where order_status in ('invoiced', 'processing') and {recent}
              and order_approved_at < (select ts from sim_clock) - interval '1 day' and random() < 0.5
            returning order_id""").fetchall()
        s["orders_shipped"] = len(shipped)
        delivered = conn.execute(f"""
            update oltp.orders set order_status = 'delivered',
                   order_delivered_customer_date = greatest(order_delivered_carrier_date + interval '2 hours',
                                                            (select ts from sim_clock) - random() * interval '8 hours')
            where order_status = 'shipped' and {recent}
              and order_delivered_carrier_date < (select ts from sim_clock) - interval '2 days' and random() < 0.35
            returning order_id""").fetchall()
        s["orders_delivered"] = len(delivered)
        canceled = conn.execute(f"""
            update oltp.orders set order_status = 'canceled'
            where order_status in ('created', 'approved') and {recent}
              and order_purchase_timestamp < (select ts from sim_clock) - interval '1 hour'
              and order_id not in (select order_id from sim_new)
              and random() < 0.01
            returning order_id""").fetchall()
        s["orders_canceled"] = len(canceled)
        conn.cursor().executemany(
            "insert into sim.events (sim_run_id, event, key) values (%s, %s, %s)",
            [(run_id, "delivered", r[0]) for r in delivered] + [(run_id, "shipped", r[0]) for r in shipped]
            + [(run_id, "canceled", r[0]) for r in canceled])

        # ---------------------------------------------------------------- 3. review
        s["reviews_new"] = _exec(conn, """
            insert into oltp.order_reviews
              (review_id, order_id, review_score, review_creation_date, review_answer_timestamp)
            select md5('sim-review-' || o.order_id || '-' || random()::text),
                   o.order_id,
                   case when o.order_delivered_customer_date::date > o.order_estimated_delivery_date::date
                        then (array[1,1,1,2,2,3,3,4,5,5])[1 + floor(random() * 10)::int]
                        else (array[1,3,4,4,5,5,5,5,5,5])[1 + floor(random() * 10)::int] end,
                   date_trunc('day', c.ts),
                   c.ts
            from oltp.orders o cross join sim_clock c
            where o.order_status = 'delivered'
              and o.order_delivered_customer_date > c.ts - interval '30 days'
              and not exists (select 1 from oltp.order_reviews r where r.order_id = o.order_id)
              and random() < 0.4""")
        s["reviews_edited"] = _exec(conn, """
            update oltp.order_reviews r
            set review_score = least(5, r.review_score + 2),
                review_answer_timestamp = (select ts from sim_clock)
            where (r.review_id, r.order_id) in (
              select review_id, order_id from oltp.order_reviews
              where review_score <= 2 and review_creation_date > (select ts from sim_clock) - interval '60 days'
              order by random() limit 25)""")

        # ---------------------------------------------------------------- 4. customer pindah alamat (SCD2)
        movers = conn.execute("""
            with movers as (
              select row_number() over () as rn, m.*
              from (
                select distinct on (customer_unique_id)
                       customer_id, customer_unique_id, customer_city, customer_state
                from oltp.customers
                where customer_unique_id in (
                  select customer_unique_id from oltp.customers
                  where created_at > now() - interval '2 years'
                  order by random() limit %(n)s)
                order by customer_unique_id, updated_at desc
              ) m
            ),
            addr as (
              select row_number() over () as rn, a.*
              from (select customer_zip_code_prefix as zip, customer_city as city, customer_state as state
                    from olist_seed.customers order by random() limit %(n)s) a
            )
            update oltp.customers c
            set customer_zip_code_prefix = a.zip, customer_city = a.city, customer_state = a.state
            from movers m join addr a using (rn)
            where c.customer_id = m.customer_id
              and a.city || '|' || a.state <> m.customer_city || '|' || m.customer_state
            returning c.customer_unique_id, m.customer_city, m.customer_state, a.city, a.state
        """, {"n": n_address_changes}).fetchall()
        s["customer_address_changes"] = len(movers)
        conn.cursor().executemany(
            "insert into sim.events (sim_run_id, event, key, detail) values (%s, 'address_change', %s, %s)",
            [(run_id, r[0], json.dumps({"from": f"{r[1]}/{r[2]}", "to": f"{r[3]}/{r[4]}"})) for r in movers])

        # ---------------------------------------------------------------- 5. koreksi kategori (SCD1)
        fixes = conn.execute("""
            with picked as (
              select product_id, product_category_name from oltp.products
              where product_category_name is not null order by random() limit %(n)s
            ),
            newcat as (
              select p.product_id, p.product_category_name as old_cat,
                     (select t.product_category_name from oltp.product_category_name_translation t
                      where t.product_category_name <> p.product_category_name
                      order by random() limit 1) as new_cat
              from picked p
            )
            update oltp.products pr set product_category_name = n.new_cat
            from newcat n where pr.product_id = n.product_id
            returning pr.product_id, n.old_cat, n.new_cat
        """, {"n": n_category_fixes}).fetchall()
        s["product_category_fixes"] = len(fixes)
        conn.cursor().executemany(
            "insert into sim.events (sim_run_id, event, key, detail) values (%s, 'category_fix', %s, %s)",
            [(run_id, r[0], json.dumps({"from": r[1], "to": r[2]})) for r in fixes])

        # ---------------------------------------------------------------- 6. injeksi masalah data quality
        if inject_dq:
            s.update(_inject_dq(conn, run_id))

        conn.execute("update sim.run_log set summary = %s where sim_run_id = %s", (json.dumps(s), run_id))
    if verbose:
        print(f"simulasi run #{run_id}" + ("  (+ inject_dq)" if inject_dq else ""))
        for k, v in s.items():
            print(f"  {k:32s} {v:>8,}")
    s["sim_run_id"] = run_id
    return s


def _inject_dq(conn, run_id: int) -> dict:
    """Suntik 3 jenis masalah: price <= 0, delivered < purchase, status yang belum dikenal."""
    out = {}
    rows = conn.execute("""
        with picked as (
          select i.order_id, i.order_item_id, i.price
          from oltp.order_items i join sim_new n using (order_id)
          order by random() limit 3
        ), upd as (
          update oltp.order_items i
          set price = case when p.order_item_id % 2 = 0 then -15.50 else 0 end
          from picked p where i.order_id = p.order_id and i.order_item_id = p.order_item_id
          returning i.order_id, i.order_item_id, p.price as old_price, i.price as new_price
        ) select * from upd""").fetchall()
    for r in rows:
        conn.execute("""insert into sim.dq_injections (sim_run_id, kind, table_name, pk, original, injected)
                        values (%s, 'price_not_positive', 'order_items', %s, %s, %s)""",
                     (run_id, json.dumps({"order_id": r[0], "order_item_id": r[1]}),
                      json.dumps({"price": float(r[2])}), json.dumps({"price": float(r[3])})))
    out["dq_price_not_positive"] = len(rows)

    rows = conn.execute(f"""
        with picked as (
          select order_id, order_status, order_delivered_customer_date
          from oltp.orders
          where order_status = 'shipped'
            and order_purchase_timestamp > (select ts from sim_clock) - interval '30 days'
          order by random() limit 2
        )
        update oltp.orders o
        set order_status = 'delivered',
            order_delivered_customer_date = o.order_purchase_timestamp - interval '3 days'
        from picked p where o.order_id = p.order_id
        returning o.order_id, p.order_status, p.order_delivered_customer_date""").fetchall()
    for r in rows:
        conn.execute("""insert into sim.dq_injections (sim_run_id, kind, table_name, pk, original, injected)
                        values (%s, 'delivered_before_purchase', 'orders', %s, %s, %s)""",
                     (run_id, json.dumps({"order_id": r[0]}),
                      json.dumps({"order_status": r[1], "order_delivered_customer_date": None}),
                      json.dumps({"order_status": "delivered"})))
    out["dq_delivered_before_purchase"] = len(rows)

    rows = conn.execute("""
        with picked as (select n.order_id, o.order_status from sim_new n join oltp.orders o using (order_id)
                        order by random() limit 1)
        update oltp.orders o set order_status = 'lost_in_transit'
        from picked p where o.order_id = p.order_id
        returning o.order_id, p.order_status""").fetchall()
    for r in rows:
        conn.execute("""insert into sim.dq_injections (sim_run_id, kind, table_name, pk, original, injected)
                        values (%s, 'unknown_status', 'orders', %s, %s, %s)""",
                     (run_id, json.dumps({"order_id": r[0]}), json.dumps({"order_status": r[1]}),
                      json.dumps({"order_status": "lost_in_transit"})))
    out["dq_unknown_status"] = len(rows)
    return out


def fix_dq(verbose: bool = True) -> pd.DataFrame:
    """Perbaiki di SUMBER (OLTP) semua baris hasil injeksi yang belum diperbaiki. updated_at ikut berubah
    (trigger), sehingga EL + dbt incremental berikutnya mengganti baris yang salah di marts."""
    setup()
    fixed = []
    with connect() as conn, conn.transaction():
        todo = conn.execute("""select injection_id, kind, pk, original from sim.dq_injections
                               where fixed_at is null order by injection_id""").fetchall()
        for inj_id, kind, pk, original in todo:
            if kind == "price_not_positive":
                conn.execute("update oltp.order_items set price = %s where order_id = %s and order_item_id = %s",
                             (original["price"], pk["order_id"], pk["order_item_id"]))
            elif kind == "delivered_before_purchase":
                conn.execute("""update oltp.orders set order_status = %s, order_delivered_customer_date = null
                                where order_id = %s""", (original["order_status"], pk["order_id"]))
            elif kind == "unknown_status":
                conn.execute("update oltp.orders set order_status = %s where order_id = %s",
                             (original["order_status"], pk["order_id"]))
            conn.execute("update sim.dq_injections set fixed_at = now() where injection_id = %s", (inj_id,))
            fixed.append({"injection_id": inj_id, "kind": kind, "key": json.dumps(pk), "restored": json.dumps(original)})
    df = pd.DataFrame(fixed)
    if verbose:
        print(f"{len(df)} baris diperbaiki di OLTP")
    return df


def last_events(event: str, limit: int = 5) -> pd.DataFrame:
    return query("""select sim_run_id, event, key, detail from sim.events
                    where event = %s and sim_run_id = (select max(sim_run_id) from sim.events)
                    limit %s""", (event, limit))
