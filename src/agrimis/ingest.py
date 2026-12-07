"""Read each office's export and map it onto one standard sales schema.

Standard schema: invoice_no, invoice_date, dealer_code, product_raw, qty,
unit_price, line_value_inr, source.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

STANDARD_COLS = ["invoice_no", "invoice_date", "dealer_code", "product_raw", "qty",
                 "unit_price", "line_value_inr", "source"]

# Source-specific configuration: how each office names its columns and writes dates.
SOURCES = {
    "north": {
        "file": "sales_register_north.xlsx",
        "columns": {"Inv No": "invoice_no", "Inv Date": "invoice_date", "Dealer Code": "dealer_code",
                    "Item Description": "product_raw", "Qty (Nos)": "qty", "Rate": "unit_price"},
        "date_format": "%d-%m-%Y",
    },
    "west": {
        "file": "sales_register_west.xlsx",
        "columns": {"Bill_No": "invoice_no", "Bill_Date": "invoice_date", "Dealer": "dealer_code",
                    "Model": "product_raw", "Units": "qty", "Value (Lakh)": "value_lakh"},
        "date_format": None,  # already a real Excel date
    },
    "south": {
        "file": "sales_register_south.csv",
        "columns": {"Invoice": "invoice_no", "Date": "invoice_date", "Dealer Code": "dealer_code",
                    "Product Name": "product_raw", "Quantity": "qty", "Price/Unit": "unit_price"},
        "date_format": "%m/%d/%Y",
    },
}


def _read(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    return pd.read_csv(path)


def load_source(raw_dir: Path, name: str) -> pd.DataFrame:
    cfg = SOURCES[name]
    df = _read(Path(raw_dir) / cfg["file"])
    df.columns = [str(c).strip() for c in df.columns]  # south has trailing spaces
    missing = set(cfg["columns"]) - set(df.columns)
    if missing:
        raise ValueError(f"{name}: expected columns not found: {sorted(missing)}")
    df = df.rename(columns=cfg["columns"])[list(cfg["columns"].values())]

    if cfg["date_format"]:
        df["invoice_date"] = pd.to_datetime(df["invoice_date"].astype(str).str.strip(),
                                            format=cfg["date_format"], errors="coerce")
    else:
        df["invoice_date"] = pd.to_datetime(df["invoice_date"], errors="coerce")

    df["qty"] = pd.to_numeric(df["qty"], errors="coerce")
    if "value_lakh" in df.columns:  # west reports line value in lakhs, not unit price
        df["line_value_inr"] = pd.to_numeric(df.pop("value_lakh"), errors="coerce") * 1e5
        df["unit_price"] = (df["line_value_inr"] / df["qty"]).round(0)
    else:
        df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce")
        df["line_value_inr"] = df["qty"] * df["unit_price"]

    for c in ("invoice_no", "dealer_code", "product_raw"):
        df[c] = df[c].astype(str).str.strip()
    df["source"] = name
    return df[STANDARD_COLS]


def load_all_sales(raw_dir: Path) -> pd.DataFrame:
    return pd.concat([load_source(raw_dir, n) for n in SOURCES], ignore_index=True)


def load_fg_stock(raw_dir: Path) -> pd.DataFrame:
    """Stores sends month-end stock wide (one column per month). Melt it to long form."""
    wide = pd.read_excel(Path(raw_dir) / "fg_stock_month_end.xlsx")
    long = wide.melt(id_vars="product", var_name="month", value_name="closing_stock")
    long["month"] = pd.to_datetime(long["month"], format="%b-%y").dt.to_period("M")
    return long.rename(columns={"product": "product_raw"})
