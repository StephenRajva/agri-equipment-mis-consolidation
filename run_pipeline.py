"""One command: raw exports -> cleaned data -> SQLite star schema -> MIS workbook + charts + summary."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from agrimis import clean, ingest, kpis, report, warehouse  # noqa: E402


def main(raw_dir: Path = ROOT / "data" / "raw", out_dir: Path = ROOT / "reports") -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    products = pd.read_csv(ROOT / "data" / "master" / "products.csv")
    dealers = pd.read_csv(ROOT / "data" / "master" / "dealers.csv")

    raw_sales = ingest.load_all_sales(raw_dir)
    sales, dq = clean.clean_sales(raw_sales, products, dealers)
    dq_sum = clean.dq_summary(len(raw_sales), len(sales), dq)
    dq.to_csv(out_dir / "data_quality_log.csv", index=False)

    lookup = clean.build_product_lookup(products)
    fg = ingest.load_fg_stock(raw_dir)
    fg["product_code"] = clean.map_products(fg["product_raw"], lookup)
    production = pd.read_csv(raw_dir / "production_log.csv")
    warranty = pd.read_csv(raw_dir / "warranty_claims.csv")

    con = warehouse.load(out_dir / "mis.sqlite", products, dealers, sales, production, fg, warranty)
    k = kpis.all_kpis(con)
    con.close()

    report.write_workbook(out_dir / "MIS_Report.xlsx", k, dq_sum)
    report.write_charts(out_dir / "figures", k)
    report.write_summary(out_dir / "summary.md", k, dq_sum, len(raw_sales), len(sales))
    print((out_dir / "summary.md").read_text(encoding="utf-8"))
    return k


if __name__ == "__main__":
    main()
