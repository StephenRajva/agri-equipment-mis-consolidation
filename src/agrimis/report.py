"""Write the monthly MIS pack: an Excel workbook (with live formulas), charts and a markdown summary."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.dataframe import dataframe_to_rows

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def _sheet(wb: Workbook, name: str, df: pd.DataFrame):
    ws = wb.create_sheet(name)
    for r in dataframe_to_rows(df.astype(object).where(df.notna(), None), index=False, header=True):
        ws.append(r)
    for c in ws[1]:
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for i, col in enumerate(df.columns, 1):
        width = max(len(str(col)), *(len(str(v)) for v in df[col].head(200))) + 2
        ws.column_dimensions[get_column_letter(i)].width = min(width, 40)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def write_workbook(path: Path, k: dict[str, pd.DataFrame], dq_summary: pd.DataFrame) -> None:
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"

    ms = _sheet(wb, "Monthly Sales", k["monthly_sales"])
    _sheet(wb, "Region Sales", k["region_sales"])
    _sheet(wb, "Dealer Ranking", k["dealer_ranking"])
    pr = _sheet(wb, "Production", k["production"])
    _sheet(wb, "Stock Cover", k["stock_cover"].assign(status=k["stock_cover"]["status"].astype(str)))
    wr = _sheet(wb, "Warranty", k["warranty_by_product"])
    _sheet(wb, "Failure Modes", k["failure_modes"])
    _sheet(wb, "Data Quality", dq_summary)

    n_ms, n_pr, n_wr = len(k["monthly_sales"]) + 1, len(k["production"]) + 1, len(k["warranty_by_product"]) + 1
    summary["A1"] = "Monthly MIS - Farm Implements (SYNTHETIC DATA, H1 FY2026-27)"
    summary["A1"].font = Font(bold=True, size=14)
    # KPI tiles are Excel formulas over the data sheets, so the pack recalculates if a sheet is corrected.
    rows = [
        ("Units sold", f"=SUM('Monthly Sales'!D2:D{n_ms})", "#,##0"),
        ("Revenue (INR lakh)", f"=SUM('Monthly Sales'!E2:E{n_ms})", "#,##0.00"),
        ("Avg realised price (INR)", "=B4*100000/B3", "#,##0"),
        ("Units produced", f"=SUM(Production!D2:D{n_pr})", "#,##0"),
        ("Plan attainment %", f"=SUM(Production!D2:D{n_pr})/SUM(Production!C2:C{n_pr})", "0.0%"),
        ("Rejection %", f"=SUM(Production!E2:E{n_pr})/SUM(Production!D2:D{n_pr})", "0.00%"),
        ("Warranty claims per 100 units", f"=SUM(Warranty!D2:D{n_wr})/SUM(Warranty!C2:C{n_wr})*100", "0.00"),
    ]
    summary["A2"], summary["B2"] = "KPI", "Value"
    for c in (summary["A2"], summary["B2"]):
        c.fill, c.font = HEADER_FILL, HEADER_FONT
    for i, (label, formula, fmt) in enumerate(rows, start=3):
        summary.cell(i, 1, label)
        cell = summary.cell(i, 2, formula)
        cell.number_format = fmt
    summary.column_dimensions["A"].width = 34
    summary.column_dimensions["B"].width = 16

    # Native Excel charts (render in Excel / LibreOffice, no images needed)
    rs = k["region_sales"].pivot(index="month", columns="region", values="revenue_lakh").reset_index()
    piv = _sheet(wb, "Region Pivot", rs)
    ch = LineChart()
    ch.title, ch.y_axis.title = "Revenue by region (INR lakh)", "INR lakh"
    ch.add_data(Reference(piv, min_col=2, max_col=piv.max_column, min_row=1, max_row=piv.max_row), titles_from_data=True)
    ch.set_categories(Reference(piv, min_col=1, min_row=2, max_row=piv.max_row))
    ch.width, ch.height = 18, 8
    summary.add_chart(ch, "D2")

    fm = wb["Failure Modes"]
    bc = BarChart()
    bc.title = "Warranty claims by failure mode"
    bc.add_data(Reference(fm, min_col=2, min_row=1, max_row=fm.max_row), titles_from_data=True)
    bc.set_categories(Reference(fm, min_col=1, min_row=2, max_row=fm.max_row))
    bc.width, bc.height = 18, 8
    summary.add_chart(bc, "D19")
    wb.save(path)


def write_charts(fig_dir: Path, k: dict[str, pd.DataFrame]) -> None:
    fig_dir.mkdir(parents=True, exist_ok=True)
    rs = k["region_sales"].pivot(index="month", columns="region", values="revenue_lakh")
    ax = rs.plot(marker="o", figsize=(7, 3.6))
    ax.set_title("Revenue by region (INR lakh) - synthetic data"); ax.set_xlabel(""); ax.set_ylabel("INR lakh")
    ax.grid(alpha=0.3); plt.tight_layout(); plt.savefig(fig_dir / "revenue_by_region.png", dpi=130); plt.close()

    w = k["warranty_by_product"].set_index("product_name")["claims_per_100_units"].sort_values()
    ax = w.plot.barh(figsize=(7, 3.6), color="#1F4E78")
    ax.set_title("Warranty claims per 100 units sold"); ax.set_ylabel("")
    plt.tight_layout(); plt.savefig(fig_dir / "warranty_rate.png", dpi=130); plt.close()

    sc = k["stock_cover"].pivot(index="month", columns="product_code", values="days_of_cover")
    ax = sc.plot(figsize=(7, 3.6), marker=".")
    ax.axhline(30, ls="--", c="grey"); ax.axhline(7, ls="--", c="grey")
    ax.set_title("Finished-goods days of cover (7-30 day band)"); ax.set_xlabel(""); ax.set_ylabel("days")
    plt.tight_layout(); plt.savefig(fig_dir / "stock_cover.png", dpi=130); plt.close()


def write_summary(path: Path, k: dict[str, pd.DataFrame], dq_summary: pd.DataFrame, raw_rows: int, clean_rows: int) -> None:
    ms, pr, w, sc, fm = (k[x] for x in ("monthly_sales", "production", "warranty_by_product", "stock_cover", "failure_modes"))
    reg = k["region_sales"].groupby("region")["revenue_lakh"].sum().sort_values(ascending=False)
    peak = ms.groupby("month")["units"].sum().idxmax()
    excess = sc[sc["status"].astype(str) == "Excess (>30d)"]
    low = sc[sc["status"].astype(str) == "Low (<7d)"]
    top_fm = fm.iloc[0]
    lines = [
        "# MIS summary (synthetic data, Apr-Sep 2026)", "",
        f"- **Data consolidation:** {raw_rows} raw sales lines from 3 regional registers -> {clean_rows} clean lines; "
        f"{raw_rows - clean_rows} excluded with a logged reason (see `Data Quality` sheet).",
        f"- **Sales:** {int(ms['units'].sum())} units, INR {ms['revenue_lakh'].sum():,.1f} lakh. Peak month {peak}. "
        + ", ".join(f"{r} {v:,.1f}" for r, v in reg.items()) + " lakh by region.",
        f"- **Production:** plan attainment {100 * pr['produced'].sum() / pr['planned'].sum():.1f}%, "
        f"rejection {100 * pr['rejected'].sum() / pr['produced'].sum():.2f}%.",
        f"- **Stock cover:** {len(excess)} product-months above 30 days of cover, {len(low)} below 7 days.",
        f"- **Warranty:** highest claim rate {w.iloc[0]['product_name']} ({w.iloc[0]['claims_per_100_units']} per 100 units); "
        f"top failure mode '{top_fm['failure_mode']}' ({int(top_fm['claims'])} claims).",
        "", "## Data-quality log", "", dq_summary.to_markdown(index=False),
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
