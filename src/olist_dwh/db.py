"""Helper koneksi PostgreSQL (psycopg 3) untuk notebook dan CLI."""
from __future__ import annotations

import re
import time
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import psycopg

from .config import PG, SQL_DIR


def connect(autocommit: bool = True, **overrides) -> psycopg.Connection:
    params = {**PG, **overrides}
    conn = psycopg.connect(**params, autocommit=autocommit, connect_timeout=10)
    return conn


def query(sql: str, params=None, conn: psycopg.Connection | None = None) -> pd.DataFrame:
    """Jalankan SELECT dan kembalikan DataFrame (tanpa SQLAlchemy)."""
    own = conn is None
    conn = conn or connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            cols = [d.name for d in cur.description] if cur.description else []
            rows = cur.fetchall() if cur.description else []
        df = pd.DataFrame(rows, columns=cols)
        # numeric Postgres -> Decimal; ubah ke float agar enak dihitung/diplot
        for c in df.columns:
            if len(df) and df[c].map(lambda v: v.__class__.__name__ == "Decimal").any():
                df[c] = pd.to_numeric(df[c], errors="coerce")
        return df
    finally:
        if own:
            conn.close()


def execute(sql: str, params=None, conn: psycopg.Connection | None = None) -> int:
    own = conn is None
    conn = conn or connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.rowcount
    finally:
        if own:
            conn.close()


def split_statements(sql: str) -> list[str]:
    """Pecah file SQL per ';' (aman untuk blok $$ ... $$ dan komentar --)."""
    stmts, buf, in_dollar = [], [], False
    for line in sql.splitlines():
        stripped = line.strip()
        if not in_dollar and stripped.startswith("--"):
            continue
        buf.append(line)
        if line.count("$$") % 2 == 1:
            in_dollar = not in_dollar
        if not in_dollar and stripped.endswith(";"):
            stmt = "\n".join(buf).strip()
            if stmt.strip(";").strip():
                stmts.append(stmt)
            buf = []
    tail = "\n".join(buf).strip()
    if tail.strip(";").strip():
        stmts.append(tail)
    return stmts


def run_sql_file(path: str | Path, conn: psycopg.Connection | None = None, params: dict | None = None,
                 verbose: bool = True) -> list[tuple[str, int, float]]:
    """Eksekusi file SQL statement per statement, cetak durasi tiap statement.

    `params` mengganti placeholder ${nama} di file SQL (hanya nilai numerik/tanggal yang sudah divalidasi).
    """
    path = Path(path)
    if not path.is_absolute():
        path = SQL_DIR / path
    sql = path.read_text(encoding="utf-8")
    for key, value in (params or {}).items():
        sql = sql.replace("${" + key + "}", str(value))
    leftover = re.findall(r"\$\{(\w+)\}", sql)
    if leftover:
        raise ValueError(f"placeholder tanpa nilai di {path.name}: {sorted(set(leftover))}")
    own = conn is None
    conn = conn or connect()
    log = []
    try:
        for stmt in split_statements(sql):
            label = re.sub(r"\s+", " ", stmt)[:90]
            t0 = time.perf_counter()
            with conn.cursor() as cur:
                cur.execute(stmt)
                rc = cur.rowcount
            dt = time.perf_counter() - t0
            log.append((label, rc, dt))
            if verbose:
                rc_txt = f"{rc:>10,}" if rc is not None and rc >= 0 else " " * 10
                print(f"{dt:7.1f}s {rc_txt}  {label}")
    finally:
        if own:
            conn.close()
    return log


@contextmanager
def timer(label: str):
    t0 = time.perf_counter()
    yield
    print(f"[{label}] {time.perf_counter() - t0:.1f}s")


def table_counts(schema: str, conn: psycopg.Connection | None = None) -> pd.DataFrame:
    """Jumlah baris (exact) + ukuran tiap tabel di satu schema."""
    tables = query(
        """select table_name from information_schema.tables
           where table_schema = %s and table_type = 'BASE TABLE' order by table_name""",
        (schema,), conn)["table_name"].tolist()
    rows = []
    for t in tables:
        n = query(f'select count(*) as n from "{schema}"."{t}"', conn=conn)["n"].iat[0]
        size = query("select pg_size_pretty(pg_total_relation_size(%s::regclass)) as s",
                     (f'"{schema}"."{t}"',), conn)["s"].iat[0]
        rows.append({"table": f"{schema}.{t}", "rows": int(n), "size": size})
    return pd.DataFrame(rows)
