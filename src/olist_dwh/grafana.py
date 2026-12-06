"""Grafana: definisi dashboard (panel → SQL ke schema marts), uji query lewat API, dan screenshot."""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path

import pandas as pd
import requests

from .config import GRAFANA_AUTH, GRAFANA_DIR, GRAFANA_URL

DS = {"type": "grafana-postgresql-datasource", "uid": "olist-marts"}
DASHBOARD_UID = "olist-kpi"
DASHBOARD_FILE = GRAFANA_DIR / "dashboards" / "olist_kpi.json"

# langkah gelap dari palet tervalidasi (Grafana default memakai tema gelap)
BLUE, ORANGE, AQUA, YELLOW = "#338ced", "#e76624", "#00a888", "#d28e05"

STATE_VAR_SQL = ("select distinct customer_state from marts.dim_customer "
                 "where customer_state is not null order by 1")

# ------------------------------------------------------------------ panel
PANELS = [
    {
        "key": "gmv_total", "bq": "BQ1", "type": "stat", "title": "GMV (BRL)", "format": "table",
        "unit": "currencyBRL", "decimals": 0, "grid": (0, 0, 6, 4),
        "sql": """select sum(gmv) as "GMV"
from marts.agg_daily_sales
where $__timeFilter(sale_date)
  and customer_state in ($state)""",
    },
    {
        "key": "orders_total", "bq": "BQ1", "type": "stat", "title": "Jumlah order", "format": "table",
        "unit": "short", "decimals": 0, "grid": (6, 0, 6, 4),
        "sql": """select sum(orders) as "Order"
from marts.agg_daily_sales
where $__timeFilter(sale_date)
  and customer_state in ($state)""",
    },
    {
        "key": "aov", "bq": "BQ5", "type": "stat", "title": "AOV (BRL)", "format": "table",
        "unit": "currencyBRL", "decimals": 2, "grid": (12, 0, 6, 4),
        "sql": """select sum(f.order_value) / nullif(count(*), 0) as "AOV"
from marts.fact_order f
join marts.dim_customer c using (customer_sk)
where $__timeFilter(f.purchase_ts)
  and f.order_status not in ('canceled', 'unavailable')
  and c.customer_state in ($state)""",
    },
    {
        "key": "late_total", "bq": "BQ6", "type": "stat", "title": "Late delivery rate", "format": "table",
        "unit": "percent", "decimals": 1, "grid": (18, 0, 6, 4),
        "sql": """select 100.0 * avg(f.is_late::int) as "Late rate %"
from marts.fact_order f
join marts.dim_customer c using (customer_sk)
where $__timeFilter(f.purchase_ts)
  and f.is_delivered
  and c.customer_state in ($state)""",
    },
    {
        "key": "gmv_daily", "bq": "BQ1", "type": "timeseries", "title": "GMV harian", "format": "time_series",
        "unit": "currencyBRL", "decimals": 0, "grid": (0, 4, 24, 8),
        "description": "Dari agg_daily_sales (agregat harian × state) agar responsif di preset large.",
        "sql": """select $__timeGroupAlias(sale_date, '1d'),
       sum(gmv) as "GMV"
from marts.agg_daily_sales
where $__timeFilter(sale_date)
  and customer_state in ($state)
group by 1
order by 1""",
    },
    {
        "key": "late_by_state", "bq": "BQ6", "type": "barchart", "title": "Late rate per state", "format": "table",
        "unit": "percent", "decimals": 1, "grid": (0, 12, 12, 15), "x_field": "state",
        "sql": """select c.customer_state                    as state,
       100.0 * avg(f.is_late::int)         as "Late rate %"
from marts.fact_order f
join marts.dim_customer c using (customer_sk)
where $__timeFilter(f.purchase_ts)
  and f.is_delivered
  and c.customer_state in ($state)
group by 1
order by 2 desc""",
    },
    {
        "key": "review_late", "bq": "BQ7", "type": "barchart", "title": "Review: terlambat vs tepat waktu",
        "format": "table", "unit": "none", "decimals": 1, "grid": (12, 12, 6, 15), "x_field": "status_kirim",
        "min": 0, "max": 5,
        "sql": """select case when f.is_late then 'Terlambat' else 'Tepat waktu' end as status_kirim,
       avg(f.review_score) as "Avg review score"
from marts.fact_order f
join marts.dim_customer c using (customer_sk)
where $__timeFilter(f.purchase_ts)
  and f.is_delivered
  and f.review_score is not null
  and c.customer_state in ($state)
group by 1
order by 1 desc""",
    },
    {
        "key": "payment_mix", "bq": "BQ9", "type": "piechart", "title": "Payment mix", "format": "table",
        "unit": "currencyBRL", "decimals": 0, "grid": (18, 12, 6, 15),
        "sql": """select sum(p.payment_value) filter (where p.payment_type = 'credit_card') as credit_card,
       sum(p.payment_value) filter (where p.payment_type = 'boleto')      as boleto,
       sum(p.payment_value) filter (where p.payment_type = 'voucher')     as voucher,
       sum(p.payment_value) filter (where p.payment_type = 'debit_card')  as debit_card
from marts.fact_order_payment p
join marts.dim_customer c using (customer_sk)
where $__timeFilter(p.purchase_ts)
  and c.customer_state in ($state)""",
    },
    {
        "key": "cancel_monthly", "bq": "BQ10", "type": "timeseries", "title": "Cancellation rate bulanan",
        "format": "time_series", "unit": "percent", "decimals": 2, "grid": (0, 27, 24, 7),
        "description": "Bulan tidak punya panjang tetap, jadi memakai date_trunc('month'), bukan macro interval.",
        "sql": """select date_trunc('month', f.purchase_ts) as time,
       100.0 * avg(f.is_canceled::int)     as "Cancellation rate %"
from marts.fact_order f
join marts.dim_customer c using (customer_sk)
where $__timeFilter(f.purchase_ts)
  and c.customer_state in ($state)
group by 1
order by 1""",
    },
]


def _panel_json(i: int, p: dict) -> dict:
    x, y, w, h = p["grid"]
    defaults = {"unit": p["unit"], "decimals": p["decimals"], "color": {"mode": "fixed", "fixedColor": BLUE}}
    if "min" in p:
        defaults["min"], defaults["max"] = p["min"], p["max"]
    panel = {
        "id": i, "type": p["type"], "title": f'{p["title"]} · {p["bq"]}', "datasource": DS,
        "description": p.get("description", ""),
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [{"refId": "A", "datasource": DS, "editorMode": "code", "rawQuery": True,
                     "format": p["format"], "rawSql": p["sql"]}],
        "fieldConfig": {"defaults": defaults, "overrides": []},
    }
    if p["type"] == "stat":
        panel["options"] = {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                            "colorMode": "none", "graphMode": "none", "textMode": "value", "justifyMode": "center"}
    elif p["type"] == "timeseries":
        defaults["custom"] = {"lineWidth": 2, "fillOpacity": 10, "showPoints": "never", "spanNulls": True}
        panel["options"] = {"legend": {"showLegend": False}, "tooltip": {"mode": "single"}}
    elif p["type"] == "barchart":
        defaults["custom"] = {"fillOpacity": 100, "lineWidth": 0, "axisSoftMin": 0}
        panel["options"] = {"orientation": "horizontal", "xField": p["x_field"], "showValue": "always",
                            "barWidth": 0.7, "groupWidth": 0.7, "legend": {"showLegend": False},
                            "tooltip": {"mode": "single"}, "xTickLabelSpacing": 0}
    elif p["type"] == "piechart":
        defaults["color"] = {"mode": "palette-classic"}
        panel["fieldConfig"]["overrides"] = [
            {"matcher": {"id": "byName", "options": name},
             "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": color}}]}
            for name, color in [("credit_card", BLUE), ("boleto", ORANGE), ("voucher", AQUA), ("debit_card", YELLOW)]]
        panel["options"] = {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                            "pieType": "donut", "displayLabels": ["percent"],
                            "legend": {"showLegend": True, "displayMode": "table", "placement": "bottom",
                                       "values": ["percent"]},
                            "tooltip": {"mode": "single"}}
    return panel


def build_dashboard() -> dict:
    return {
        "uid": DASHBOARD_UID,
        "title": "Olist DWH — KPI (marts)",
        "description": "Modul 9: dashboard KPI dari star schema Olist (schema marts, user read-only grafana_ro).",
        "tags": ["olist", "dwh", "modul-9"],
        "timezone": "utc",
        "editable": False,
        "graphTooltip": 1,
        "time": {"from": "now-1y/d", "to": "now/d"},
        "refresh": "",
        "schemaVersion": 39,
        "version": 1,
        "templating": {"list": [{
            "name": "state", "label": "State", "type": "query", "datasource": DS,
            "query": STATE_VAR_SQL, "definition": STATE_VAR_SQL, "refresh": 1, "sort": 1,
            "multi": True, "includeAll": True,
            "current": {"selected": True, "text": ["All"], "value": ["$__all"]},
        }]},
        "panels": [_panel_json(i + 1, p) for i, p in enumerate(PANELS)],
    }


def write_dashboard(path: Path = DASHBOARD_FILE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build_dashboard(), indent=2, ensure_ascii=False), encoding="utf-8")
    return path


# ------------------------------------------------------------------ API
def api(method: str, path: str, **kw):
    r = requests.request(method, GRAFANA_URL + path, auth=GRAFANA_AUTH, timeout=60, **kw)
    r.raise_for_status()
    return r.json() if r.content else None


def wait_healthy(timeout_s: int = 90) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            h = requests.get(GRAFANA_URL + "/api/health", timeout=5).json()
            if h.get("database") == "ok":
                return h
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2)
    raise TimeoutError("Grafana tidak sehat")


def _states_sql(states: list[str]) -> str:
    return ",".join("'" + s.replace("'", "''") + "'" for s in states)


def run_panel_query(sql: str, fmt: str, states: list[str], time_from: str = "now-1y/d",
                    time_to: str = "now/d") -> dict:
    """Eksekusi SQL panel lewat Grafana (/api/ds/query). Macro $__timeFilter dll. diekspansi di backend Grafana;
    variable $state diganti di sini (di browser, frontend Grafana yang melakukannya)."""
    body = {"from": time_from, "to": time_to, "queries": [{
        "refId": "A", "datasource": DS, "rawSql": sql.replace("$state", _states_sql(states)),
        "format": fmt, "rawQuery": True, "intervalMs": 86_400_000, "maxDataPoints": 1500}]}
    t0 = time.perf_counter()
    res = api("POST", "/api/ds/query", json=body)["results"]["A"]
    ms = (time.perf_counter() - t0) * 1000
    if res.get("error"):
        return {"ok": False, "rows": 0, "ms": round(ms), "error": res["error"], "frame": None}
    frames = res.get("frames", [])
    rows, frame = 0, None
    if frames:
        f = frames[0]
        names = [fld["name"] for fld in f["schema"]["fields"]]
        values = f["data"]["values"]
        rows = len(values[0]) if values else 0
        frame = pd.DataFrame(dict(zip(names, values))) if values else pd.DataFrame(columns=names)
        executed = f["schema"].get("meta", {}).get("executedQueryString")
    else:
        executed = None
    return {"ok": True, "rows": rows, "ms": round(ms), "error": None, "frame": frame, "executed_sql": executed}


def screenshot(path: Path, width: int = 1600, height: int = 1420, time_from: str = "now-1y/d",
               extra_query: str = "") -> Path:
    """Screenshot dashboard dengan Edge/Chrome headless (Grafana anonymous viewer, mode kiosk)."""
    browsers = [Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")]
    exe = next((b for b in browsers if b.exists()), None)
    if exe is None:
        raise RuntimeError("Edge/Chrome tidak ditemukan")
    url = (f"{GRAFANA_URL}/d/{DASHBOARD_UID}/?orgId=1&from={time_from}&to=now%2Fd&kiosk"
           f"{extra_query}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    with tempfile.TemporaryDirectory() as profile:  # profil browser sekali pakai
        cmd = [str(exe), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
               f"--user-data-dir={profile}", f"--window-size={width},{height}",
               "--virtual-time-budget=30000", f"--screenshot={path}", url]
        subprocess.run(cmd, capture_output=True, timeout=120)
    if not path.exists():
        raise RuntimeError("screenshot gagal dibuat")
    return path
