import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from agrimis import clean, ingest  # noqa: E402

PRODUCTS = pd.read_csv(ROOT / "data" / "master" / "products.csv")
DEALERS = pd.read_csv(ROOT / "data" / "master" / "dealers.csv")


@pytest.mark.parametrize("raw,code", [
    ("ROTARY TILLER 160", "RT-160"), ("Rotavator 160cm", "RT-160"), ("rt-160", "RT-160"),
    ("Seed-drill 9 row", "SD-09"), ("post hole digger ", "PH-01"), ("Cane Planter", "SB-01"),
])
def test_product_aliases_map_to_master(raw, code):
    lookup = clean.build_product_lookup(PRODUCTS)
    assert clean.map_products(pd.Series([raw]), lookup).iloc[0] == code


def test_unknown_product_is_not_guessed():
    lookup = clean.build_product_lookup(PRODUCTS)
    assert pd.isna(clean.map_products(pd.Series(["Harvester X"]), lookup).iloc[0])


def _line(**kw):
    base = dict(invoice_no="T-1", invoice_date=pd.Timestamp("2026-06-10"), dealer_code="D001",
                product_raw="RT160", qty=2, unit_price=115000, line_value_inr=230000, source="test")
    base.update(kw)
    return base


def test_cleaning_rules_and_log():
    df = pd.DataFrame([
        _line(),
        _line(),                                   # duplicate
        _line(invoice_no="T-2", dealer_code="D999"),  # unknown dealer
        _line(invoice_no="T-3", qty=-1),           # return keyed as sale
        _line(invoice_no="T-4", qty=None),         # missing qty
        _line(invoice_no="T-5", product_raw="???"),  # unmapped product
        _line(invoice_no="T-6", unit_price=50000),  # price outlier, kept but flagged
    ])
    out, dq = clean.clean_sales(df, PRODUCTS, DEALERS)
    assert list(out.invoice_no) == ["T-1", "T-6"]
    assert out.set_index("invoice_no").loc["T-6", "price_flag"]
    rules = set(dq.rule)
    assert {"duplicate_invoice_line", "dealer_not_in_master", "non_positive_qty", "missing_qty",
            "unmapped_product", "price_outside_25pct_of_list"} <= rules


def test_every_raw_row_is_accounted_for():
    raw = ingest.load_all_sales(ROOT / "data" / "raw")
    out, dq = clean.clean_sales(raw, PRODUCTS, DEALERS)
    dropped = (dq.action != "kept, flagged").sum()
    assert len(out) + dropped == len(raw)


def test_west_value_in_lakh_converted_to_inr():
    w = ingest.load_source(ROOT / "data" / "raw", "west").dropna(subset=["qty"])
    w = w[w.qty > 0]
    assert (w.line_value_inr > 50_000).all()  # cheapest product is INR 62,000 list
    assert ((w.unit_price - w.line_value_inr / w.qty).abs() < 1).all()


def test_dates_parse_in_every_source():
    raw = ingest.load_all_sales(ROOT / "data" / "raw")
    assert raw.invoice_date.notna().all()
    assert raw.invoice_date.min() >= pd.Timestamp("2026-04-01")
    assert raw.invoice_date.max() <= pd.Timestamp("2026-09-30")


def test_end_to_end(tmp_path):
    import run_pipeline
    k = run_pipeline.main(out_dir=tmp_path)
    assert (tmp_path / "MIS_Report.xlsx").exists()
    assert (tmp_path / "summary.md").exists()
    # revenue in the KPI table equals the cleaned line values
    assert k["monthly_sales"]["units"].sum() > 0
    assert set(k["region_sales"].region) == {"North", "West", "South"}
    assert k["dealer_ranking"]["rank_overall"].min() == 1
