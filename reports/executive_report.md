# Executive sales performance report

**Thames & Shire Wholesale, 1 January to 20 December 2026, compared with the same dates in 2025**

> Independent portfolio project. Fictional company, 100% synthetic data. This file is written by `src/wholesale/executive_report.py` from the SQL results.

## The short version

Sales are strong but the extra revenue is barely reaching profit. Revenue grew 9.9% to £8.89m and beat target by £343k. Gross profit grew only 3.0%, because gross margin fell from 21.8% to 20.4%.

The main cause is supplier costs, which rose faster in percentage terms than our prices. Two smaller leaks are easier to fix: drinks promotions were too deep to pay for themselves, and one salesperson gives away far more discount than anyone else.

| Measure | This year | Last year | Change |
|---|---:|---:|---:|
| Revenue | £8.89m | £8.09m | +9.9% |
| Revenue against target | 104.0% | | £343k ahead |
| Gross profit | £1.81m | £1.76m | +3.0% |
| Gross margin | 20.4% | 21.8% | -136 basis points |
| Orders | 10,016 | 9,314 | +7.5% |
| Average order value | £887 | £869 | +2.2% |

![Revenue against target](figures/1_revenue_against_target.png)

## Why profit grew less than revenue

Selling more added £121k and list price rises added £347k. Supplier cost rises took back £343k, and deeper discounts took another £67k. The change in product mix was small (-£6k).

Price rises covered the cost increase in pounds (101%), but not in percentage terms, so margin still fell. Once discounts are counted, we recovered 82%.

![Gross profit bridge](figures/2_gross_profit_bridge.png)

| Category | Revenue | Growth | Gross margin | Margin change (basis points) |
|---|---:|---:|---:|---:|
| Beers, Wines & Spirits | £2.22m | +8.4% | 16.3% | -273 |
| Ambient & Dry Goods | £1.64m | +11.3% | 21.7% | -89 |
| Chilled & Dairy | £1.40m | +8.9% | 12.6% | -330 |
| Soft Drinks & Mixers | £1.24m | +10.1% | 29.3% | +29 |
| Fresh Meat & Poultry | £1.17m | +10.5% | 17.7% | -69 |
| Frozen Foods | £0.94m | +10.8% | 25.8% | -9 |
| Catering Supplies | £0.29m | +11.5% | 38.5% | +100 |

## Regions

| Region | Revenue | Growth | Against target | Variance | Gross margin | Margin change (basis points) |
|---|---:|---:|---:|---:|---:|---:|
| London & South East | £2.79m | +11.1% | 104.8% | £129k | 20.4% | -121 |
| Midlands | £1.53m | +16.0% | 109.2% | £128k | 21.2% | -124 |
| North West | £1.45m | +13.9% | 108.8% | £117k | 19.3% | -160 |
| South West | £1.12m | +3.2% | 98.2% | -£21k | 20.2% | -141 |
| Scotland & Wales | £1.09m | +10.9% | 104.8% | £50k | 21.5% | -123 |
| North East & Yorkshire | £0.91m | -1.0% | 93.8% | -£60k | 19.6% | -182 |

South West and North East & Yorkshire missed target. In North East & Yorkshire, delivery slots are the reason given for 32% of lost deals, against 9% elsewhere. The region has won 3 of 62 closed deals since November 2023. That points to a service problem first and a sales problem second.

## Promotions

Of 14 promotions since 2024, 2 clearly made money and 8 clearly lost it. The two drinks promotions in 2026 cost £61k of gross profit. At a 12% discount, "Summer Football Drinks" needed volume to rise 218% to break even. It rose about 17%.

![Promotion results](figures/3_promotion_results.png)

## Customers

- **Retention is sound.** 92% of customers from the previous 52 weeks are still buying. Existing customers now spend 102% of what they did, after losses.
- **36 customers have gone quiet.** They were worth £762k a year. They are judged against their own ordering rhythm, so a weekly buyer is flagged long before a monthly one.
- **Cross-selling.** 228 active customers do not buy a category that at least 60% of similar customers do. Filling every gap at normal spend would add £248k of gross profit. A 20% success rate would add £50k.

## Sales pipeline

There are 25 open deals worth £529k a year. Weighted by our own past win rates, that is £290k. The CRM's default percentages would say £248k, because they undervalue early-stage deals. We have won 30% of closed deals. Price accounts for 39% of lost value.

## Recommended actions

Values are gross profit over roughly a year unless stated. They overlap, so they should not be added together.

| | Action | Worth | How sure are we? |
|---|---|---:|---|
| 1 | Raise list prices on 34 products by up to 5%, starting with dairy. Ask suppliers for cost relief on the 13 worst. | £108k to £138k | Depends on how customers react. Range assumes volume falls 2% or 1% for each 1% on price. Trial it first. |
| 2 | Cap drinks promotions at the point where they pay, or swap discount for added value such as free mixers. | up to £61k | Good evidence: every drinks promotion since 2024 lost money. |
| 3 | Require sign-off for discounts more than 8 points above contract and promotion. 96% of breaches come from Callum Davies. | £21k | Strong evidence on the discount. Talk to them before acting, as there may be a local reason. |
| 4 | Fix delivery slots in North East & Yorkshire before spending more on sales there. | £60k revenue shortfall | The reason codes are consistent, but the cost of extra slots is not in this data. |
| 5 | Call the 36 quiet customers, largest first. | about £31k | Assumes 20% come back. |

## Next 12 weeks

We expect £1.87m of revenue between 21 December and 14 March, with the usual Christmas and January dip. On 12 weeks the model had not seen, its average error was 8.9%, against 13.1% from repeating last year. It ran 3% low, and 8 of 12 weeks fell inside its 80% range, so treat the range as slightly too narrow.

![Forecast](figures/5_forecast.png)

## Limits of this analysis

- All data is synthetic. The findings show the method and are not evidence about any real business.
- Gross margin excludes delivery, wages and overheads, so a "profitable" customer may still be expensive to serve.
- Promotion results compare each promotion with the four weeks before it, adjusted for how other categories moved. They do not capture stock bought early or sales taken from other products.
- Targets were set as last year plus 6%. They are a simple yardstick.
