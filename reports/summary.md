# MIS summary (synthetic data, Apr-Sep 2026)

- **Data consolidation:** 1786 raw sales lines from 3 regional registers -> 1721 clean lines; 65 excluded with a logged reason (see `Data Quality` sheet).
- **Sales:** 5911 units, INR 6,955.4 lakh. Peak month 2026-06. North 2,548.8, West 2,402.8, South 2,003.8 lakh by region.
- **Production:** plan attainment 85.4%, rejection 2.59%.
- **Stock cover:** 13 product-months above 30 days of cover, 1 below 7 days.
- **Warranty:** highest claim rate Sugarcane Bud Planter (5.3 per 100 units); top failure mode 'Blade wear' (45 claims).

## Data-quality log

| rule                    | action                                      |   rows |
|:------------------------|:--------------------------------------------|-------:|
| dealer_not_in_master    | dropped (send to sales ops)                 |      9 |
| duplicate_invoice_line  | dropped                                     |     32 |
| missing_qty             | dropped                                     |     18 |
| non_positive_qty        | dropped (likely sales return keyed as sale) |      6 |
| TOTAL raw rows read     |                                             |   1786 |
| TOTAL clean rows loaded |                                             |   1721 |
