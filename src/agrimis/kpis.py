"""Management KPIs computed with SQL against the star schema."""
from __future__ import annotations

import sqlite3

import pandas as pd

from .warehouse import query

MONTHLY_SALES_SQL = """
SELECT s.month, p.product_code, p.product_name,
       SUM(s.qty) AS units, ROUND(SUM(s.line_value_inr) / 1e5, 2) AS revenue_lakh
FROM fact_sales s JOIN dim_product p USING (product_code)
GROUP BY s.month, p.product_code ORDER BY s.month, p.product_code
"""

REGION_SALES_SQL = """
SELECT d.region, s.month, SUM(s.qty) AS units, ROUND(SUM(s.line_value_inr) / 1e5, 2) AS revenue_lakh
FROM fact_sales s JOIN dim_dealer d USING (dealer_code)
GROUP BY d.region, s.month ORDER BY d.region, s.month
"""

DEALER_RANK_SQL = """
SELECT d.dealer_code, d.dealer_name, d.region, SUM(s.qty) AS units,
       ROUND(SUM(s.line_value_inr) / 1e5, 2) AS revenue_lakh,
       RANK() OVER (ORDER BY SUM(s.line_value_inr) DESC) AS rank_overall,
       RANK() OVER (PARTITION BY d.region ORDER BY SUM(s.line_value_inr) DESC) AS rank_in_region
FROM fact_sales s JOIN dim_dealer d USING (dealer_code)
GROUP BY d.dealer_code ORDER BY rank_overall
"""

PRODUCTION_SQL = """
SELECT month, product_code, ROUND(SUM(planned_units)) AS planned, SUM(produced_units) AS produced,
       SUM(rejected_units) AS rejected,
       ROUND(100.0 * SUM(produced_units) / SUM(planned_units), 1) AS plan_attainment_pct,
       ROUND(100.0 * SUM(rejected_units) / NULLIF(SUM(produced_units), 0), 2) AS rejection_pct
FROM fact_production GROUP BY month, product_code ORDER BY month, product_code
"""

WARRANTY_SQL = """
WITH sold AS (SELECT product_code, SUM(qty) AS units FROM fact_sales GROUP BY product_code),
     claims AS (SELECT product_code, COUNT(*) AS claims, SUM(cost_inr) AS cost FROM fact_warranty GROUP BY product_code)
SELECT p.product_code, p.product_name, sold.units AS units_sold, claims.claims,
       ROUND(100.0 * claims.claims / sold.units, 2) AS claims_per_100_units,
       ROUND(claims.cost / 1e5, 2) AS claim_cost_lakh
FROM dim_product p JOIN sold USING (product_code) JOIN claims USING (product_code)
ORDER BY claims_per_100_units DESC
"""

FAILURE_SQL = """
SELECT failure_mode, COUNT(*) AS claims, ROUND(SUM(cost_inr) / 1e5, 2) AS cost_lakh
FROM fact_warranty GROUP BY failure_mode ORDER BY claims DESC
"""


def stock_cover(con: sqlite3.Connection) -> pd.DataFrame:
    """Days of finished-goods cover = closing stock / average daily sales in that month."""
    sql = """
    SELECT f.month, f.product_code, f.closing_stock, COALESCE(SUM(s.qty), 0) AS units_sold
    FROM fact_fg_stock f LEFT JOIN fact_sales s ON s.month = f.month AND s.product_code = f.product_code
    GROUP BY f.month, f.product_code ORDER BY f.month, f.product_code
    """
    df = query(con, sql)
    days = pd.PeriodIndex(df["month"], freq="M").days_in_month
    daily = df["units_sold"] / days
    df["days_of_cover"] = (df["closing_stock"] / daily.where(daily > 0)).round(1)
    df["status"] = pd.cut(df["days_of_cover"], [-1, 7, 30, 1e9], labels=["Low (<7d)", "OK", "Excess (>30d)"])
    return df


def all_kpis(con: sqlite3.Connection) -> dict[str, pd.DataFrame]:
    return {
        "monthly_sales": query(con, MONTHLY_SALES_SQL),
        "region_sales": query(con, REGION_SALES_SQL),
        "dealer_ranking": query(con, DEALER_RANK_SQL),
        "production": query(con, PRODUCTION_SQL),
        "warranty_by_product": query(con, WARRANTY_SQL),
        "failure_modes": query(con, FAILURE_SQL),
        "stock_cover": stock_cover(con),
    }
