"""Unduh dataset Olist langsung dari Kaggle dan muat apa adanya ke schema olist_seed.

Notebook 00 menulis langkah unduh & ekstrak secara eksplisit di sel; acquire_dataset() adalah padanannya
untuk CLI (`python -m olist_dwh seed`).
"""
from __future__ import annotations

import subprocess
import time
import zipfile

import pandas as pd

from .config import CSV_FILES, DATA_DIR, KAGGLE_URL, ZIP_PATH
from .db import connect, run_sql_file


def acquire_dataset() -> pd.DataFrame:
    """Unduh zip Olist dari Kaggle (tanpa login) kalau belum ada, lalu ekstrak 9 CSV ke data/olist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not ZIP_PATH.exists():
        # perintah cURL yang disediakan halaman dataset Kaggle (-f: gagal kalau HTTP error)
        print(f"download dari {KAGGLE_URL} ...")
        subprocess.run(["curl", "-fsL", "-o", str(ZIP_PATH), KAGGLE_URL], check=True)
    with zipfile.ZipFile(ZIP_PATH) as zf:
        zf.extractall(DATA_DIR)
    return pd.DataFrame([{"table": t, "file": f, "size_mb": round((DATA_DIR / f).stat().st_size / 1e6, 1)}
                         for t, f in CSV_FILES.items()])


def load_seed() -> pd.DataFrame:
    """Buat ulang schema olist_seed dan COPY ke-9 CSV."""
    with connect() as conn:
        run_sql_file("01_seed_schema.sql", conn, verbose=False)
        out = []
        for table, f in CSV_FILES.items():
            t0 = time.perf_counter()
            with conn.cursor() as cur:
                with cur.copy(f"copy olist_seed.{table} from stdin with (format csv, header true)") as cp:
                    with open(DATA_DIR / f, "rb") as fh:
                        while chunk := fh.read(1 << 20):
                            cp.write(chunk)
                n = conn.execute(f"select count(*) from olist_seed.{table}").fetchone()[0]
            conn.execute(f"analyze olist_seed.{table}")  # statistik planner, hanya tabel ini
            out.append({"table": f"olist_seed.{table}", "rows": n, "seconds": round(time.perf_counter() - t0, 1)})
    return pd.DataFrame(out)
