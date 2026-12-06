"""Diagram star schema (matplotlib) — kotak berwarna = fact, abu-abu = dimensi, garis = FK."""
from __future__ import annotations

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

from . import viz

LINE_H = 0.026
HEADER_H = 0.042
WIDTH = 0.25

TABLES = {
    "dim_date": {
        "kind": "dim", "xy": (0.50, 0.97),
        "cols": ["PK date_sk (int YYYYMMDD)", "date, year, quarter, month", "month_name, iso_week",
                 "day_of_week, is_weekend", "-1 = unknown"],
    },
    "dim_product": {
        "kind": "dim", "xy": (0.13, 0.93), "note": "SCD1",
        "cols": ["PK product_sk = md5(product_id)", "NK product_id", "category_name_pt / _en",
                 "weight_g, length/height/width_cm", "photos_qty"],
    },
    "dim_seller": {
        "kind": "dim", "xy": (0.13, 0.30), "note": "SCD1",
        "cols": ["PK seller_sk = md5(seller_id)", "NK seller_id", "seller_city, seller_state",
                 "seller_zip_code_prefix"],
    },
    "dim_customer": {
        "kind": "dim", "xy": (0.50, 0.25), "note": "SCD2",
        "cols": ["PK customer_sk = md5(NK + valid_from)", "NK customer_unique_id",
                 "customer_city, customer_state, zip", "valid_from, valid_to, is_current"],
    },
    "fact_order_item": {
        "kind": "fact", "xy": (0.31, 0.66), "note": "transaction",
        "cols": ["DD order_id, order_item_id", "FK product_sk, seller_sk", "FK customer_sk",
                 "FK purchase_date_sk", "price, freight_value", "order_status, purchase_ts"],
    },
    "fact_order": {
        "kind": "fact", "xy": (0.70, 0.66), "note": "accumulating",
        "cols": ["DD order_id", "FK customer_sk", "FK purchase/approved/carrier/", "   delivered/estimated_date_sk",
                 "item_count, order_value, freight_total", "payment_total, max_installments",
                 "delivery_days, review_score", "is_delivered, is_late, is_canceled"],
    },
    "fact_order_payment": {
        "kind": "opt", "xy": (0.87, 0.30), "note": "opsional",
        "cols": ["DD order_id, payment_sequential", "FK customer_sk, purchase_date_sk",
                 "payment_value, payment_installments", "payment_type (degenerate)"],
    },
}

# (src, dst, label, belokan): belokan = titik tengah agar garis tidak menembus kotak lain
EDGES = [
    ("fact_order_item", "dim_product", "", None),
    ("fact_order_item", "dim_seller", "", None),
    ("fact_order_item", "dim_customer", "", None),
    ("fact_order_item", "dim_date", "", None),
    ("fact_order", "dim_customer", "", None),
    ("fact_order", "dim_date", "5 role (milestone)", None),
    ("fact_order_payment", "dim_customer", "opt", None),
    ("fact_order_payment", "dim_date", "opt", "elbow-up"),
]


def _box_height(name: str) -> float:
    return HEADER_H + LINE_H * len(TABLES[name]["cols"]) + 0.012


def _center(name: str) -> tuple[float, float]:
    x, top = TABLES[name]["xy"]
    return x, top - _box_height(name) / 2


def draw_star_schema(path=None):
    fig, ax = plt.subplots(figsize=(13, 8.2))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    for src, dst, label, route in EDGES:
        (x1, y1), (x2, y2) = _center(src), _center(dst)
        style = (0, (4, 3)) if label == "opt" else "-"
        xs, ys = ([x1, x1, x2], [y1, y2, y2]) if route == "elbow-up" else ([x1, x2], [y1, y2])
        ax.plot(xs, ys, color=viz.AXIS, linewidth=1.4, linestyle=style, zorder=1)
        if label and label != "opt":
            ax.text((x1 + x2) / 2 + 0.01, (y1 + y2) / 2, label, color=viz.INK_2, fontsize=8.5, zorder=3,
                    bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none"))

    for name, t in TABLES.items():
        x, top = t["xy"]
        h = _box_height(name)
        left = x - WIDTH / 2
        if t["kind"] == "fact":
            head_fc, head_ink, edge = viz.SERIES[0], "white", viz.SERIES[0]
        elif t["kind"] == "opt":
            head_fc, head_ink, edge = "#cce3fd", viz.INK, viz.SERIES[0]
        else:
            head_fc, head_ink, edge = "#efefef", viz.INK, viz.AXIS
        body = FancyBboxPatch((left, top - h), WIDTH, h, boxstyle="round,pad=0,rounding_size=0.008",
                              fc="white", ec=edge, lw=1.2, zorder=2,
                              linestyle=(0, (4, 3)) if t["kind"] == "opt" else "-")
        ax.add_patch(body)
        head = FancyBboxPatch((left, top - HEADER_H), WIDTH, HEADER_H,
                              boxstyle="round,pad=0,rounding_size=0.008", fc=head_fc, ec=edge, lw=1.2, zorder=2,
                              linestyle=(0, (4, 3)) if t["kind"] == "opt" else "-")
        ax.add_patch(head)
        ax.text(left + 0.01, top - HEADER_H / 2, name, color=head_ink, fontsize=10.5, fontweight="bold",
                va="center", zorder=3)
        if t.get("note"):
            ax.text(left + WIDTH - 0.01, top - HEADER_H / 2, t["note"], color=head_ink, fontsize=8,
                    va="center", ha="right", zorder=3)
        for i, col in enumerate(t["cols"]):
            ax.text(left + 0.01, top - HEADER_H - 0.006 - LINE_H * (i + 0.5), col, color=viz.INK,
                    va="center", zorder=3, family="DejaVu Sans Mono" if col[:2] in ("PK", "FK", "NK", "DD") else None,
                    size=8.1 if col[:2] in ("PK", "FK", "NK", "DD") else 8.6)

    ax.text(0.0, 0.02, "Kotak biru = fact table  ·  abu-abu = dimensi conformed  ·  garis = FK (banyak baris fact → "
                       "1 baris dimensi)  ·  putus-putus = fact opsional\nPK surrogate key · NK natural key · "
                       "DD degenerate dimension · FK foreign key ke dimensi",
            color=viz.INK_2, fontsize=8.5, va="bottom")
    ax.set_title("Star schema Olist · 2 fact utama + 1 opsional, 4 dimensi", loc="left")
    if path:
        fig.savefig(path, dpi=140, bbox_inches="tight", facecolor="white")
    return fig
