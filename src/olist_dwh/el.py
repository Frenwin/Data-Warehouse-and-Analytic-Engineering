"""Extract–Load incremental OLTP → raw dengan watermark updated_at (sesuai PRD §ELT-1).

Per tabel, dalam SATU transaksi:
    insert into raw.<t> select <kolom>, now() from oltp.<t>
     where updated_at > <watermark lama> and updated_at <= <run_started_at>;
    update raw.etl_watermark set last_updated_at = <run_started_at>;

Batas atas `run_started_at` memastikan baris yang di-commit selama proses berjalan tidak terlewat:
baris itu punya updated_at > run_started_at sehingga ikut terambil di run berikutnya.
Run pertama otomatis menjadi full load karena watermark awal 1900-01-01.
"""
from __future__ import annotations

import time

import pandas as pd
from psycopg import sql

from .config import OLTP_TABLES
from .db import connect, query, run_sql_file


def setup_raw() -> None:
    """Buat tabel raw.*, raw.etl_watermark, raw.etl_run_log (idempotent)."""
    run_sql_file("04_raw_schema.sql", verbose=False)


def reset_raw() -> None:
    """Kosongkan raw dan kembalikan watermark ke 1900-01-01 (untuk mengulang lab dari awal)."""
    setup_raw()
    with connect() as conn:
        for t in OLTP_TABLES:
            conn.execute(sql.SQL("truncate raw.{}").format(sql.Identifier(t)))
        conn.execute("update raw.etl_watermark set last_updated_at = '1900-01-01'")
        conn.execute("truncate raw.etl_run_log")
        conn.execute("select setval('raw.etl_run_seq', 1, false)")


def _columns(conn, table: str) -> list[str]:
    rows = conn.execute(
        """select column_name from information_schema.columns
           where table_schema = 'oltp' and table_name = %s order by ordinal_position""", (table,)).fetchall()
    return [r[0] for r in rows]


def run_el(tables: list[str] | None = None, verbose: bool = True) -> pd.DataFrame:
    """Satu run EL untuk semua tabel. Mengembalikan ringkasan per tabel."""
    tables = tables or OLTP_TABLES
    out = []
    with connect() as conn:
        run_started_at = conn.execute("select now()").fetchone()[0]
        run_id = conn.execute("select nextval('raw.etl_run_seq')").fetchone()[0]
        if verbose:
            print(f"EL run_id={run_id}  run_started_at={run_started_at:%Y-%m-%d %H:%M:%S.%f %Z}")
        for t in tables:
            cols = sql.SQL(", ").join(sql.Identifier(c) for c in _columns(conn, t))
            t0 = time.perf_counter()
            with conn.transaction():
                wm_from = conn.execute(
                    "select last_updated_at from raw.etl_watermark where table_name = %s for update", (t,)
                ).fetchone()[0]
                cur = conn.execute(
                    sql.SQL("""insert into raw.{t} ({cols}, _loaded_at)
                               select {cols}, now() from oltp.{t}
                               where updated_at > %s and updated_at <= %s""").format(
                        t=sql.Identifier(t), cols=cols),
                    (wm_from, run_started_at))
                n = cur.rowcount
                conn.execute("update raw.etl_watermark set last_updated_at = %s where table_name = %s",
                             (run_started_at, t))
                dur = time.perf_counter() - t0
                conn.execute(
                    """insert into raw.etl_run_log
                         (run_id, table_name, run_started_at, watermark_from, watermark_to, rows_loaded, duration_s)
                       values (%s, %s, %s, %s, %s, %s, %s)""",
                    (run_id, t, run_started_at, wm_from, run_started_at, n, round(dur, 2)))
            if verbose:
                print(f"  {t:36s} {n:>10,} baris  {dur:6.1f}s   (updated_at > {wm_from:%Y-%m-%d %H:%M:%S})")
            out.append({"run_id": run_id, "table": t, "rows_loaded": n, "seconds": round(dur, 1),
                        "watermark_from": wm_from, "watermark_to": run_started_at})
        for t in tables:  # statistik planner untuk model staging
            if any(r["table"] == t and r["rows_loaded"] for r in out):
                conn.execute(sql.SQL("analyze raw.{}").format(sql.Identifier(t)))
    return pd.DataFrame(out)


def watermarks() -> pd.DataFrame:
    return query("select table_name, last_updated_at from raw.etl_watermark order by table_name")


def run_log(last_n_runs: int = 5) -> pd.DataFrame:
    return query("""
        select run_id, table_name, rows_loaded, duration_s, watermark_from, watermark_to
        from raw.etl_run_log
        where run_id > (select coalesce(max(run_id), 0) - %s from raw.etl_run_log)
        order by run_id, table_name""", (last_n_runs,))
