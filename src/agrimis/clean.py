"""Standardise, validate and de-duplicate sales lines; log every data-quality issue.

Rows are never silently dropped: each excluded or corrected row is written to the
data-quality log with the rule that caught it, so the numbers in the MIS can be
reconciled back to the source registers.
"""
from __future__ import annotations

import re

import pandas as pd


def _key(text: str) -> str:
    """Normalise a product description for matching: lower case, alphanumerics only."""
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


# Extra spellings seen in the registers that do not normalise to the master name.
PRODUCT_ALIASES = {
    "rotarytiller160": "RT-160", "rotavator160cm": "RT-160", "rt160": "RT-160",
    "rotarytiller210": "RT-210", "rotavator210cm": "RT-210", "rt210": "RT-210",
    "seeddrill9r": "SD-09", "seeddrill9row": "SD-09", "sd09": "SD-09",
    "mulcherpro": "MP-02", "mp02": "MP-02",
    "postholedigger": "PH-01", "phd": "PH-01",
    "sugarcanebudplanter": "SB-01", "caneplanter": "SB-01", "sb01": "SB-01",
}


def build_product_lookup(products: pd.DataFrame) -> dict[str, str]:
    lookup = dict(PRODUCT_ALIASES)
    for code, name in zip(products.product_code, products.product_name):
        lookup[_key(name)] = code
        lookup[_key(code)] = code
    return lookup


def map_products(raw: pd.Series, lookup: dict[str, str]) -> pd.Series:
    return raw.map(lambda s: lookup.get(_key(s)))


def clean_sales(sales: pd.DataFrame, products: pd.DataFrame, dealers: pd.DataFrame):
    """Return (clean_sales, dq_log)."""
    df = sales.copy()
    issues: list[pd.DataFrame] = []

    def log(mask, rule, action):
        if mask.any():
            part = df.loc[mask, ["source", "invoice_no", "dealer_code", "product_raw", "qty"]].copy()
            part["rule"] = rule
            part["action"] = action
            issues.append(part)

    # 1. exact duplicates (same invoice re-exported)
    dup = df.duplicated(subset=["source", "invoice_no", "dealer_code", "product_raw", "qty", "invoice_date"], keep="first")
    log(dup, "duplicate_invoice_line", "dropped")
    df = df[~dup]

    # 2. product description -> product code
    df["product_code"] = map_products(df["product_raw"], build_product_lookup(products))
    bad = df["product_code"].isna()
    log(bad, "unmapped_product", "dropped")
    df = df[~bad]

    # 3. unknown dealer codes
    bad = ~df["dealer_code"].isin(dealers["dealer_code"])
    log(bad, "dealer_not_in_master", "dropped (send to sales ops)")
    df = df[~bad]

    # 4. missing or non-positive quantity / unparseable date
    bad = df["qty"].isna()
    log(bad, "missing_qty", "dropped")
    df = df[~bad]
    bad = df["qty"] <= 0
    log(bad, "non_positive_qty", "dropped (likely sales return keyed as sale)")
    df = df[~bad]
    bad = df["invoice_date"].isna()
    log(bad, "unparseable_date", "dropped")
    df = df[~bad]

    # 5. price sanity: more than 25% away from list price
    lp = df["product_code"].map(products.set_index("product_code")["list_price_inr"])
    dev = (df["unit_price"] - lp).abs() / lp
    log(dev > 0.25, "price_outside_25pct_of_list", "kept, flagged")
    df["price_flag"] = dev > 0.25

    df["qty"] = df["qty"].astype(int)
    df["month"] = df["invoice_date"].dt.to_period("M")
    dq = pd.concat(issues, ignore_index=True) if issues else pd.DataFrame(
        columns=["source", "invoice_no", "dealer_code", "product_raw", "qty", "rule", "action"])
    return df.reset_index(drop=True), dq


def dq_summary(raw_rows: int, clean_rows: int, dq: pd.DataFrame) -> pd.DataFrame:
    s = dq.groupby(["rule", "action"]).size().rename("rows").reset_index()
    s.loc[len(s)] = ["TOTAL raw rows read", "", raw_rows]
    s.loc[len(s)] = ["TOTAL clean rows loaded", "", clean_rows]
    return s
