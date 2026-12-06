"""Jalankan dbt dari notebook: output di-stream baris per baris + ringkasan run_results.json."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

from .config import DBT_DIR


def _dbt_exe() -> str:
    exe = Path(sys.executable).with_name("dbt.exe" if os.name == "nt" else "dbt")
    return str(exe) if exe.exists() else "dbt"


def dbt(*args: str, check: bool = True, quiet_lines: tuple[str, ...] = ()) -> int:
    """`dbt <args>` dengan DBT_PROFILES_DIR = dbt/olist_dwh. Return code; raise kalau check=True dan gagal."""
    env = {**os.environ, "DBT_PROFILES_DIR": str(DBT_DIR), "PYTHONIOENCODING": "utf-8",
           "DBT_USE_COLORS": "false", "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    cmd = [_dbt_exe(), *args]
    print("$ dbt " + " ".join(args), flush=True)
    proc = subprocess.Popen(cmd, cwd=DBT_DIR, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", bufsize=1)
    assert proc.stdout is not None
    for line in proc.stdout:
        if quiet_lines and any(q in line for q in quiet_lines):
            continue
        print(line, end="", flush=True)
    rc = proc.wait()
    if check and rc != 0:
        raise RuntimeError(f"dbt {' '.join(args)} gagal (exit {rc})")
    return rc


def run_results() -> pd.DataFrame:
    """Ringkasan target/run_results.json dari perintah dbt terakhir."""
    path = DBT_DIR / "target" / "run_results.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for r in data["results"]:
        uid = r["unique_id"]
        rows.append({
            "node": uid.split(".", 2)[-1] if uid.startswith("test.") else uid.split(".")[-1],
            "type": uid.split(".")[0],
            "status": r["status"],
            "failures": r.get("failures"),
            "seconds": round(r.get("execution_time") or 0, 1),
            "rows_affected": (r.get("adapter_response") or {}).get("rows_affected"),
            "message": r.get("message"),
        })
    return pd.DataFrame(rows)
