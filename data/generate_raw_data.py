"""Generate SYNTHETIC raw exports for a fictional farm-implements manufacturer.

The point of this generator is realism of *mess*, not of numbers: each regional
office exports its sales register differently (column names, date formats,
product spellings, units), some rows are duplicated, some are missing values,
and a few dealer codes do not exist in the master. The pipeline in src/agrimis
has to clean all of that up.

No real company data is used. Run:  python data/generate_raw_data.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw"
MASTER = ROOT / "master"

PRODUCTS = [
    # code, canonical name, category, list price (INR), monthly capacity (units)
    ("RT-160", "Rotary Tiller 160 cm", "Tillage", 115000, 420),
    ("RT-210", "Rotary Tiller 210 cm", "Tillage", 132000, 300),
    ("SD-09", "Seed Drill 9 Row", "Sowing", 98000, 160),
    ("MP-02", "Mulcher Pro", "Residue Mgmt", 185000, 90),
    ("PH-01", "Post Hole Digger", "Utility", 62000, 120),
    ("SB-01", "Sugarcane Bud Planter", "Planting", 245000, 40),
]

# Spellings the regional offices actually type (the cleaning step must map these)
ALIASES = {
    "RT-160": ["Rotary Tiller 160 cm", "ROTARY TILLER 160", "Rotavator 160cm", "RT160", "rt-160"],
    "RT-210": ["Rotary Tiller 210 cm", "Rotavator 210 CM", "RT 210", "rotary tiller 210"],
    "SD-09": ["Seed Drill 9 Row", "SEED DRILL 9R", "Seed-drill 9 row", "SD09"],
    "MP-02": ["Mulcher Pro", "MULCHER PRO", "Mulcher-Pro", "MP02"],
    "PH-01": ["Post Hole Digger", "POST HOLE DIGGER", "PHD", "post hole digger "],
    "SB-01": ["Sugarcane Bud Planter", "Cane Planter", "SUGARCANE BUD PLANTER", "SB01"],
}

REGIONS = {
    "North": ["Punjab", "Haryana", "Uttar Pradesh"],
    "West": ["Gujarat", "Maharashtra", "Rajasthan"],
    "South": ["Tamil Nadu", "Karnataka", "Andhra Pradesh"],
}

MONTHS = pd.period_range("2026-04", "2026-09", freq="M")  # H1 of FY 2026-27
SEASONAL = {4: 0.8, 5: 0.9, 6: 1.25, 7: 1.15, 8: 0.85, 9: 1.05}  # kharif sowing peak


def make_master(rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame]:
    products = pd.DataFrame(PRODUCTS, columns=["product_code", "product_name", "category", "list_price_inr", "monthly_capacity"])
    rows = []
    n = 1
    for region, states in REGIONS.items():
        for state in states:
            for _ in range(rng.integers(3, 5)):
                rows.append((f"D{n:03d}", f"Dealer {n:03d} ({state})", state, region))
                n += 1
    dealers = pd.DataFrame(rows, columns=["dealer_code", "dealer_name", "state", "region"])
    return products, dealers


def sales_rows(rng, products, dealers, region):
    d = dealers[dealers.region == region]
    weight = {"North": 1.1, "West": 1.0, "South": 0.8}[region]
    out = []
    inv = 1
    for m in MONTHS:
        for _, dl in d.iterrows():
            for _, p in products.iterrows():
                # regional demand ~ one third of plant capacity, shaped by the sowing season
                lam = weight * SEASONAL[m.month] * p.monthly_capacity * 0.31 / max(len(d), 1)
                if p.product_code == "SB-01" and region == "North":
                    lam *= 0.3  # little sugarcane planting demand in this fictional north
                for _ in range(2):  # dealers typically raise two orders a month
                  qty = rng.poisson(lam / 2)
                  if qty == 0:
                    continue
                  day = int(rng.integers(1, 28))
                  disc = float(rng.choice([0, 0.02, 0.05, 0.08], p=[0.4, 0.3, 0.2, 0.1]))
                  out.append({
                    "invoice_no": f"{region[0]}-{m.year}{m.month:02d}-{inv:05d}",
                    "date": pd.Timestamp(m.year, m.month, day),
                    "dealer_code": dl.dealer_code,
                    "product": rng.choice(ALIASES[p.product_code]),
                    "qty": int(qty),
                    "unit_price": round(p.list_price_inr * (1 - disc)),
                  })
                  inv += 1
    return pd.DataFrame(out)


def inject_mess(df: pd.DataFrame, rng, region: str) -> pd.DataFrame:
    df = df.copy()
    # duplicates (same invoice re-exported)
    dup = df.sample(frac=0.02, random_state=SEED)
    df = pd.concat([df, dup], ignore_index=True)
    # missing quantities and an unknown dealer code
    df.loc[df.sample(frac=0.01, random_state=SEED + 1).index, "qty"] = np.nan
    df.loc[df.sample(n=3, random_state=SEED + 2).index, "dealer_code"] = "D999"
    # one negative qty that is really a sales return keyed wrongly
    df.loc[df.sample(n=2, random_state=SEED + 3).index, "qty"] = -1
    return df.sample(frac=1, random_state=SEED).reset_index(drop=True)


def main() -> None:
    rng = np.random.default_rng(SEED)
    RAW.mkdir(parents=True, exist_ok=True)
    MASTER.mkdir(parents=True, exist_ok=True)
    products, dealers = make_master(rng)
    products.to_csv(MASTER / "products.csv", index=False)
    dealers.to_csv(MASTER / "dealers.csv", index=False)

    # --- North office: Excel, its own column names, dd-mm-yyyy text dates
    n = inject_mess(sales_rows(rng, products, dealers, "North"), rng, "North")
    n = n.rename(columns={"invoice_no": "Inv No", "date": "Inv Date", "dealer_code": "Dealer Code",
                          "product": "Item Description", "qty": "Qty (Nos)", "unit_price": "Rate"})
    n["Inv Date"] = n["Inv Date"].dt.strftime("%d-%m-%Y")
    n.to_excel(RAW / "sales_register_north.xlsx", index=False, sheet_name="Sales")

    # --- West office: Excel, value in lakhs instead of unit price, ISO dates
    w = inject_mess(sales_rows(rng, products, dealers, "West"), rng, "West")
    w["value_lakh"] = (w["qty"] * w["unit_price"] / 1e5).round(4)
    w = w.drop(columns="unit_price").rename(columns={"invoice_no": "Bill_No", "date": "Bill_Date",
                                                       "dealer_code": "Dealer", "product": "Model", "qty": "Units",
                                                       "value_lakh": "Value (Lakh)"})
    w.to_excel(RAW / "sales_register_west.xlsx", index=False, sheet_name="Register")

    # --- South office: CSV, mm/dd/yyyy dates (US-style laptop locale), trailing spaces
    s = inject_mess(sales_rows(rng, products, dealers, "South"), rng, "South")
    s["date"] = s["date"].dt.strftime("%m/%d/%Y")
    s.columns = ["Invoice ", "Date ", "Dealer Code ", "Product Name ", "Quantity ", "Price/Unit "]
    s.to_csv(RAW / "sales_register_south.csv", index=False)

    # --- Production log (plant) : daily output per product, with rejects
    prod = []
    for day in pd.date_range(MONTHS[0].start_time, MONTHS[-1].end_time, freq="D"):
        if day.weekday() == 6:
            continue  # Sunday off
        for _, p in products.iterrows():
            planned = p.monthly_capacity / 26
            made = max(0, int(rng.normal(planned * 0.92, planned * 0.12)))
            rej = int(rng.binomial(made, 0.025)) if made else 0
            prod.append((day.date().isoformat(), p.product_code, round(planned, 1), made, rej))
    pd.DataFrame(prod, columns=["date", "product_code", "planned_units", "produced_units", "rejected_units"]) \
        .to_csv(RAW / "production_log.csv", index=False)

    # --- Month-end finished-goods stock (stores), wide format the way stores sends it
    inv = {"product": [p[1] for p in PRODUCTS]}
    for m in MONTHS:
        cap = np.array([p[4] for p in PRODUCTS])
        inv[m.strftime("%b-%y")] = (cap * rng.uniform(0.15, 1.3, len(PRODUCTS))).round().astype(int)
    pd.DataFrame(inv).to_excel(RAW / "fg_stock_month_end.xlsx", index=False, sheet_name="FG Stock")

    # --- Warranty / service claims
    claims = []
    cap = np.array([p[4] for p in PRODUCTS], dtype=float)
    risk = np.array([1.0, 1.1, 0.9, 1.4, 0.7, 1.8])  # relative failure propensity by product
    w = cap * risk / (cap * risk).sum()
    for i in range(170):
        p = PRODUCTS[int(rng.choice(len(PRODUCTS), p=w))]
        claims.append({
            "claim_id": f"WC{i+1:04d}",
            "claim_date": (MONTHS[0].start_time + pd.Timedelta(days=int(rng.integers(0, 182)))).date().isoformat(),
            "dealer_code": dealers.dealer_code.iloc[int(rng.integers(0, len(dealers)))],
            "product_code": p[0],
            "failure_mode": rng.choice(["Blade wear", "Gearbox oil leak", "Bearing failure", "Chain breakage",
                                        "Frame crack", "Seed metering jam"], p=[0.3, 0.22, 0.18, 0.14, 0.06, 0.10]),
            "cost_inr": int(rng.gamma(2.0, 1800)),
        })
    pd.DataFrame(claims).to_csv(RAW / "warranty_claims.csv", index=False)
    print(f"Wrote raw exports to {RAW} and master data to {MASTER}")


if __name__ == "__main__":
    main()
