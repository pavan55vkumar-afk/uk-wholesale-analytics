# Data dictionary

All data is synthetic. Files in `data/raw/` are the inputs. Everything in `data/processed/` is rebuilt by `python run.py`.

## Weekly sales files

`data/raw/weekly_sales/sales_week_YYYY-MM-DD.csv`, one file per week, one row per invoice line. The files contain planted faults.

| Column | Meaning |
|---|---|
| `invoice_line_id` | Unique line number. Repeats are duplicates or corrections |
| `order_id` | Order number. A credit note has its own number |
| `order_date` | Mixes `2026-12-14` and `14/12/2026` |
| `customer_id`, `sales_rep_id`, `sku` | Links to the master files |
| `region` | Contains blanks and spelling variants |
| `quantity` | Cases or units. Negative means a return |
| `list_price`, `unit_cost` | Pounds per unit, before discount |
| `discount_pct` | Total discount as a fraction: 0.08 is 8% |
| `promo_code` | Blank when there was no promotion |
| `line_revenue` | Invoiced value after discount. Some rows contain `£` and commas |

## Master files

| File | One row per | Used for |
|---|---|---|
| `customers.csv` | Customer | Segment, region, salesperson, agreed discount, where they came from |
| `products.csv` | Product | Category, pack size, supplier |
| `price_history.csv` | Product and price change | The cost and list price in force on any date |
| `promotions.csv` | Promotion | Dates, category, discount |
| `targets.csv` | Month, region and category | Revenue and margin targets, 2025 and 2026 |
| `opportunities.csv` | Sales deal | Pipeline, conversion, lost reasons |
| `opportunity_stages.csv` | Deal and stage | When each deal entered each stage |
| `sales_reps.csv` | Salesperson | Region and role |
| `category_terms.csv` | Category | How much of the agreed discount applies |

`data/reference/injected_faults.csv` lists every planted fault. The pipeline never reads it. It is used only to score the pipeline afterwards.

## Metric definitions

| Metric | Definition |
|---|---|
| Revenue | Quantity × list price × (1 − discount), net of returns, excluding VAT |
| Gross profit | Revenue − quantity × unit cost |
| Gross margin | Gross profit ÷ revenue |
| Growth on last year | Same dates in both years |
| Orders | Different order numbers with a positive quantity. Credit notes are not orders |
| Average order value | Revenue ÷ orders |
| At risk | No order for 3 times the customer's own usual gap (at least 21 days) |
| Inactive | No order for 90 to 365 days |
| Lost | No order for more than 365 days |
| Customer retention | Customers who bought in the previous 52 weeks and again in the last 52 |
| Gross revenue retention | Share of last year's spend kept, ignoring any increases |
| Net revenue retention | Same customers' spend now ÷ their spend a year ago |
| Margin gap | Actual profit − profit expected from the categories the customer buys |
| Discretionary discount | Total discount − agreed discount − promotion discount |
| Conversion rate | Won ÷ (won + lost). Open deals are left out |
| Weighted pipeline | Deal value × our past win rate from that stage |
| Forecast error (WAPE) | Total absolute error ÷ total actual sales |
