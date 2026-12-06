"""Rekonsiliasi OLTP vs marts + quality gate sebelum dashboard diperbarui."""
from __future__ import annotations

import pandas as pd

from .db import query

GMV_FILTER = "not in ('canceled', 'unavailable')"


def monthly_reconciliation() -> pd.DataFrame:
    """GMV & jumlah order per bulan: dihitung langsung dari OLTP vs dari marts."""
    oltp = query(f"""
        select date_trunc('month', o.order_purchase_timestamp)::date as month,
               sum(i.price)               as oltp_gmv,
               count(distinct o.order_id) as oltp_orders
        from oltp.orders o
        join oltp.order_items i using (order_id)
        where o.order_status {GMV_FILTER}
        group by 1""")
    mart = query(f"""
        select date_trunc('month', purchase_ts)::date as month,
               sum(price)               as mart_gmv,
               count(distinct order_id) as mart_orders
        from marts.fact_order_item
        where order_status {GMV_FILTER}
        group by 1""")
    df = oltp.merge(mart, on="month", how="outer").fillna(0).sort_values("month").reset_index(drop=True)
    df["gmv_diff"] = (df["oltp_gmv"] - df["mart_gmv"]).round(2)
    df["orders_diff"] = (df["oltp_orders"] - df["mart_orders"]).astype(int)
    return df


def totals_reconciliation() -> pd.DataFrame:
    """Total beberapa metrik kunci di OLTP vs marts."""
    q = query(f"""
    select 'GMV (status valid)' as metric,
           (select sum(i.price) from oltp.orders o join oltp.order_items i using (order_id)
             where o.order_status {GMV_FILTER})                                        as oltp,
           (select sum(price) from marts.fact_order_item where order_status {GMV_FILTER}) as marts
    union all
    select 'Jumlah order (semua status)',
           (select count(*) from oltp.orders),
           (select count(*) from marts.fact_order)
    union all
    select 'Jumlah item',
           (select count(*) from oltp.order_items),
           (select count(*) from marts.fact_order_item)
    union all
    select 'Total payment_value',
           (select sum(payment_value) from oltp.order_payments),
           (select sum(payment_value) from marts.fact_order_payment)
    union all
    select 'Order canceled',
           (select count(*) from oltp.orders where order_status = 'canceled'),
           (select count(*) from marts.fact_order where is_canceled)
    union all
    select 'Customer unik (customer_unique_id)',
           (select count(distinct customer_unique_id) from oltp.customers),
           (select count(distinct customer_unique_id) from marts.dim_customer where customer_sk <> '-1')
    """)
    q["diff"] = (q["oltp"] - q["marts"]).round(2)
    q["match"] = q["diff"].abs() <= 0.01
    return q


def quality_gate(test_results: pd.DataFrame, monthly: pd.DataFrame) -> bool:
    """Dashboard boleh diperbarui hanya jika semua test lulus DAN GMV marts = GMV OLTP."""
    tests = test_results[test_results["type"] == "test"]
    failed = tests[tests["status"].isin(["fail", "error"])]
    gmv_ok = bool((monthly["gmv_diff"].abs() <= 0.01).all() and (monthly["orders_diff"] == 0).all())
    ok = failed.empty and gmv_ok
    print(f"dbt test : {len(tests) - len(failed)}/{len(tests)} lulus" + (f"  → GAGAL: {', '.join(failed['node'])}"
                                                                         if len(failed) else ""))
    print(f"rekonsiliasi GMV & order per bulan : {'cocok' if gmv_ok else 'TIDAK cocok'}")
    print("QUALITY GATE:", "PASS — dashboard boleh diperbarui" if ok else "FAIL — dashboard TIDAK diperbarui")
    return ok
