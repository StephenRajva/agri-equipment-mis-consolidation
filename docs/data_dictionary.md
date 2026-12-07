# Data dictionary

## Standard sales schema (after ingest)

| Column | Type | Notes |
|---|---|---|
| invoice_no | text | as in source register |
| invoice_date | date | parsed per source (`dd-mm-yyyy` North, Excel date West, `mm/dd/yyyy` South) |
| dealer_code | text | must exist in `data/master/dealers.csv` |
| product_raw | text | free-text product description from the register |
| product_code | text | mapped from `product_raw` via the product master + alias table |
| qty | int | units; must be > 0 |
| unit_price | INR | West: derived as line value / qty |
| line_value_inr | INR | West: `Value (Lakh)` × 100,000 |
| price_flag | bool | unit price more than 25% away from list price |
| source | text | north / west / south |

## Star schema (`reports/mis.sqlite`)

- `dim_product(product_code PK, product_name, category, list_price_inr, monthly_capacity)`
- `dim_dealer(dealer_code PK, dealer_name, state, region)`
- `fact_sales(invoice_no, invoice_date, month, dealer_code FK, product_code FK, qty, unit_price, line_value_inr, price_flag, source)`
- `fact_production(date, month, product_code FK, planned_units, produced_units, rejected_units)`
- `fact_fg_stock(month, product_code FK, closing_stock)`
- `fact_warranty(claim_id PK, claim_date, month, dealer_code, product_code, failure_mode, cost_inr)`

## KPI definitions

| KPI | Definition |
|---|---|
| Plan attainment % | Σ produced ÷ Σ planned |
| Rejection % | Σ rejected ÷ Σ produced |
| Days of cover | month-end FG stock ÷ (units sold in month ÷ days in month); Low < 7, Excess > 30 |
| Claims per 100 units | warranty claims ÷ units sold × 100 (same period) |
| Dealer rank | `RANK()` by revenue, overall and within region |

## Data-quality rules

| Rule | Action |
|---|---|
| duplicate_invoice_line | dropped (first occurrence kept) |
| unmapped_product | dropped, add spelling to alias table |
| dealer_not_in_master | dropped, sent to sales ops |
| missing_qty | dropped |
| non_positive_qty | dropped (likely a return keyed as a sale) |
| unparseable_date | dropped |
| price_outside_25pct_of_list | kept and flagged |
