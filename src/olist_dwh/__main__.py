"""CLI: python -m olist_dwh <perintah>  (notebook memanggil fungsi yang sama).

  up            docker compose up -d + schema & role (sql/00_init.sql)
  seed          unduh zip Olist dari Kaggle → 9 CSV → schema olist_seed
  build-oltp    bangun OLTP inflated (--preset small|medium|large)
  simulate      satu batch aktivitas OLTP (--orders N, --inject-dq, --seed X)
  fix-dq        perbaiki di OLTP baris hasil --inject-dq
  el            extract-load incremental oltp → raw (watermark)
  dbt-run       dbt run (--full-refresh opsional)
  dbt-test      dbt test
  recon         rekonsiliasi OLTP vs marts + quality gate (pakai hasil dbt test terakhir)
  cycle         simulate → el → dbt run → dbt test → recon
  dashboard     tulis ulang grafana/dashboards/olist_kpi.json
"""
from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # console Windows (cp1252) tidak bisa mencetak '→'
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="python -m olist_dwh", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("up")
    sub.add_parser("seed")
    b = sub.add_parser("build-oltp")
    b.add_argument("--preset", default="large", choices=["small", "medium", "large"])
    s = sub.add_parser("simulate")
    s.add_argument("--orders", type=int, default=1200)
    s.add_argument("--inject-dq", action="store_true")
    s.add_argument("--seed", type=float, default=None)
    sub.add_parser("fix-dq")
    sub.add_parser("el")
    r = sub.add_parser("dbt-run")
    r.add_argument("--full-refresh", action="store_true")
    sub.add_parser("dbt-test")
    sub.add_parser("recon")
    c = sub.add_parser("cycle")
    c.add_argument("--orders", type=int, default=1200)
    c.add_argument("--inject-dq", action="store_true")
    sub.add_parser("dashboard")
    args = ap.parse_args(argv)

    if args.cmd == "up":
        from . import infra
        from .db import run_sql_file
        infra.ensure_docker()
        print(infra.compose("up", "-d", "--quiet-pull"))
        infra.wait_for_postgres()
        run_sql_file("00_init.sql")
    elif args.cmd == "seed":
        from .seed import acquire_dataset, load_seed
        print(acquire_dataset().to_string(index=False))
        print(load_seed().to_string(index=False))
    elif args.cmd == "build-oltp":
        from .inflate import build_oltp
        build_oltp(args.preset)
    elif args.cmd == "simulate":
        from .simulate import simulate
        simulate(n_orders=args.orders, inject_dq=args.inject_dq, seed=args.seed)
    elif args.cmd == "fix-dq":
        from .simulate import fix_dq
        fix_dq()
    elif args.cmd == "el":
        from . import el
        el.setup_raw()
        el.run_el()
    elif args.cmd == "dbt-run":
        from .dbt_runner import dbt
        return dbt("run", *(["--full-refresh"] if args.full_refresh else []), check=False)
    elif args.cmd == "dbt-test":
        from .dbt_runner import dbt
        return dbt("test", check=False)
    elif args.cmd == "recon":
        from .dbt_runner import run_results
        from .recon import monthly_reconciliation, quality_gate
        return 0 if quality_gate(run_results(), monthly_reconciliation()) else 1
    elif args.cmd == "cycle":
        from . import el
        from .dbt_runner import dbt, run_results
        from .recon import monthly_reconciliation, quality_gate
        from .simulate import simulate
        simulate(n_orders=args.orders, inject_dq=args.inject_dq)
        el.run_el()
        dbt("run")
        dbt("test", check=False)
        return 0 if quality_gate(run_results(), monthly_reconciliation()) else 1
    elif args.cmd == "dashboard":
        from .grafana import write_dashboard
        print("ditulis:", write_dashboard())
    return 0


if __name__ == "__main__":
    sys.exit(main())
