"""Load cleaned data into a small SQLite star schema that reporting queries run against."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

SCHEMA = """
DROP TABLE IF EXISTS dim_product;  DROP TABLE IF EXISTS dim_dealer;
DROP TABLE IF EXISTS fact_sales;   DROP TABLE IF EXISTS fact_production;
DROP TABLE IF EXISTS fact_fg_stock; DROP TABLE IF EXISTS fact_warranty;

CREATE TABLE dim_product (product_code TEXT PRIMARY KEY, product_name TEXT, category TEXT,
                          list_price_inr REAL, monthly_capacity INTEGER);
CREATE TABLE dim_dealer  (dealer_code TEXT PRIMARY KEY, dealer_name TEXT, state TEXT, region TEXT);
CREATE TABLE fact_sales  (invoice_no TEXT, invoice_date TEXT, month TEXT, dealer_code TEXT REFERENCES dim_dealer,
                          product_code TEXT REFERENCES dim_product, qty INTEGER, unit_price REAL,
                          line_value_inr REAL, price_flag INTEGER, source TEXT);
CREATE TABLE fact_production (date TEXT, month TEXT, product_code TEXT REFERENCES dim_product,
                          planned_units REAL, produced_units INTEGER, rejected_units INTEGER);
CREATE TABLE fact_fg_stock (month TEXT, product_code TEXT REFERENCES dim_product, closing_stock INTEGER);
CREATE TABLE fact_warranty (claim_id TEXT PRIMARY KEY, claim_date TEXT, month TEXT, dealer_code TEXT,
                          product_code TEXT, failure_mode TEXT, cost_inr REAL);
"""


def load(db_path: Path, products, dealers, sales, production, fg_stock, warranty) -> sqlite3.Connection:
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    products.to_sql("dim_product", con, if_exists="append", index=False)
    dealers.to_sql("dim_dealer", con, if_exists="append", index=False)

    s = sales.assign(invoice_date=sales.invoice_date.dt.date.astype(str), month=sales.month.astype(str),
                     price_flag=sales.price_flag.astype(int))
    s[["invoice_no", "invoice_date", "month", "dealer_code", "product_code", "qty", "unit_price",
       "line_value_inr", "price_flag", "source"]].to_sql("fact_sales", con, if_exists="append", index=False)

    p = production.assign(month=pd.to_datetime(production.date).dt.to_period("M").astype(str))
    p.to_sql("fact_production", con, if_exists="append", index=False)
    fg_stock.assign(month=fg_stock.month.astype(str))[["month", "product_code", "closing_stock"]] \
        .to_sql("fact_fg_stock", con, if_exists="append", index=False)
    warranty.assign(month=pd.to_datetime(warranty.claim_date).dt.to_period("M").astype(str)) \
        .to_sql("fact_warranty", con, if_exists="append", index=False)
    con.commit()
    return con


def query(con: sqlite3.Connection, sql: str) -> pd.DataFrame:
    return pd.read_sql_query(sql, con)
