"""Path, koneksi database, dan preset ukuran data."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "olist"
SQL_DIR = ROOT / "sql"
DBT_DIR = ROOT / "dbt" / "olist_dwh"
GRAFANA_DIR = ROOT / "grafana"
DOCS_DIR = ROOT / "docs"

PG = {
    "host": os.getenv("DWH_HOST", "localhost"),
    "port": int(os.getenv("DWH_PORT", "5437")),
    "dbname": os.getenv("DWH_DB", "olist"),
    "user": os.getenv("DWH_USER", "dwh"),
    "password": os.getenv("DWH_PASSWORD", "dwh"),
}
# user read-only untuk Grafana (dibuat oleh sql/00_init.sql)
PG_READONLY = {**PG, "user": "grafana_ro", "password": os.getenv("GRAFANA_RO_PASSWORD", "grafana_ro")}

GRAFANA_URL = os.getenv("GRAFANA_URL", "http://localhost:3300")
GRAFANA_AUTH = ("admin", "admin")

# Jumlah order OLTP hasil inflasi. PRD memakai preset `large` (±1.5 juta order).
PRESETS = {"small": 100_000, "medium": 500_000, "large": 1_500_000}
DEFAULT_PRESET = os.getenv("OLIST_PRESET", "large")

# 9 tabel Olist (nama tabel di schema oltp & raw)
OLTP_TABLES = [
    "customers",
    "geolocation",
    "order_items",
    "order_payments",
    "order_reviews",
    "orders",
    "products",
    "sellers",
    "product_category_name_translation",
]

# file CSV Kaggle → nama tabel
CSV_FILES = {
    "customers": "olist_customers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "product_category_name_translation": "product_category_name_translation.csv",
}

# dataset publik Olist di Kaggle: bisa diunduh tanpa login/API key (zip ±45 MB)
KAGGLE_URL = "https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce"
ZIP_PATH = ROOT / "data" / "olist.zip"
