"""Bangun OLTP Olist inflated (schema oltp) dari olist_seed — seluruh generator berjalan di SQL."""
from __future__ import annotations

import time

import pandas as pd

from .config import DEFAULT_PRESET, PRESETS
from .db import connect, run_sql_file

DEFAULT_PARAMS = {
    "start_date": "2019-01-01",  # order historis mulai
    "growth": 0.17,              # pertumbuhan volume order ±18.5%/tahun (exp(0.17))
    "p_repeat": 0.06,            # peluang sebuah order berasal dari customer lama
    "p_move": 0.12,              # peluang customer lama memakai alamat baru (pindah) → SCD2
    "price_growth": 0.045,       # kenaikan harga ±4.5%/tahun → AOV naik (BQ5)
    "seed": 0.42,                # setseed() agar hasil bisa diulang
}


def build_oltp(preset: str = DEFAULT_PRESET, **overrides) -> pd.DataFrame:
    """Drop & create schema oltp lalu isi dengan ±PRESETS[preset] order."""
    if preset not in PRESETS:
        raise ValueError(f"preset harus salah satu dari {list(PRESETS)}")
    params = {**DEFAULT_PARAMS, **overrides, "target_orders": PRESETS[preset]}
    # validasi tipe sebelum disubstitusi ke SQL
    float(params["growth"]), float(params["p_repeat"]), float(params["p_move"])
    float(params["price_growth"]), float(params["seed"]), int(params["target_orders"])
    pd.Timestamp(params["start_date"])

    t0 = time.perf_counter()
    with connect() as conn:
        conn.execute("set work_mem = '256MB'")
        conn.execute("set maintenance_work_mem = '512MB'")
        print("== 02_oltp_schema.sql")
        run_sql_file("02_oltp_schema.sql", conn)
        print("\n== 03_inflate_oltp.sql", {k: params[k] for k in sorted(params)})
        log = run_sql_file("03_inflate_oltp.sql", conn, params=params)
    print(f"\nselesai dalam {time.perf_counter() - t0:.0f}s")
    return pd.DataFrame(log, columns=["statement", "rows", "seconds"])
