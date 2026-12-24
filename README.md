# UK Wholesale Sales & Commercial Performance Analytics

**Sales grew by £798k, but only £53k of that became profit. Where did the rest go, and what should the business do about it?**

This project answers that question for Thames & Shire Wholesale, a fictional UK food and drinks wholesaler that supplies restaurants, hotels, pubs and shops.

[![Dashboard page 1: sold £798K more, kept only £53K of it as profit](docs/images/1_the_problem.png)](https://public.tableau.com/app/profile/pavan.kumar.vaikutherisal/viz/UK_Wholesale_Commercial_Performance/1Theproblem)

**[Open the live dashboards on Tableau Public](https://public.tableau.com/app/profile/pavan.kumar.vaikutherisal/viz/UK_Wholesale_Commercial_Performance/1Theproblem)**. They tell one story in five pages:

| Page | Question it answers |
|---|---|
| [1 The problem](https://public.tableau.com/app/profile/pavan.kumar.vaikutherisal/viz/UK_Wholesale_Commercial_Performance/1Theproblem) ([picture](docs/images/1_the_problem.png)) | Where did the money from £798k of extra sales go? |
| [2 Customers](https://public.tableau.com/app/profile/pavan.kumar.vaikutherisal/viz/UK_Wholesale_Commercial_Performance/2Customers) ([picture](docs/images/2_customers.png)) | Who should we ring, and whose terms should we look at again? |
| [3 Sales pipeline](https://public.tableau.com/app/profile/pavan.kumar.vaikutherisal/viz/UK_Wholesale_Commercial_Performance/3Salespipeline) ([picture](docs/images/3_sales_pipeline.png)) | Why do we lose deals, and does discounting win them? |
| [4 Pricing and promotions](https://public.tableau.com/app/profile/pavan.kumar.vaikutherisal/viz/UK_Wholesale_Commercial_Performance/4Pricingandpromotions) ([picture](docs/images/4_pricing_and_promotions.png)) | Which prices and promotions are costing us profit? |
| [5 The plan](https://public.tableau.com/app/profile/pavan.kumar.vaikutherisal/viz/UK_Wholesale_Commercial_Performance/5Theplan) ([picture](docs/images/5_the_plan.png)) | What is each fix worth, who owns it, and what do the next 12 weeks look like? |

## Why the question matters now

- Food businesses keep very little of what they sell. IGD, a UK food industry body, worked through a sample £20.24 shopping basket and found about [29p of profit across the whole chain](https://www.igd.com/articles/thin-margins-are-a-warning-sign-for-a-food-system-under-strain/72868), roughly 1.5% (published April 2026, using January 2025 conditions).
- Wholesalers sit between suppliers and caterers. In the year to November 2026, prices rose [3.6% in restaurants and hotels but 1.5% for food and non-alcoholic drinks](https://www.ons.gov.uk/economy/inflationandpriceindices/bulletins/consumerpriceinflation/november2026) (ONS, consumer prices).

These are background only. They were not used to create the data.

## What the analysis found

1 January to 20 December 2026, compared with the same dates in 2025. This table is written by the code, so it always matches the data.

<!-- results:start -->
| Question | Answer from the data |
|---|---|
| Are we growing? | Revenue is up 9.9% to £8.89m, 104% of target. Gross profit is up only 3.0%. |
| Why the gap? | Margin fell 136 basis points. Supplier cost rises cost £343k and deeper discounts £67k, against £347k from list price rises. |
| Do promotions pay? | 2 of 14 clearly did. The two 2026 drinks promotions lost £61k. |
| Where is discount leaking? | 96% of over-authority discounts come from one salesperson. |
| What should prices do? | Raise 34 products by up to 5%, worth £108k to £138k a year depending on how volume reacts. |
| Can we trust the data? | 214,797 raw rows cleaned to 212,889. The pipeline caught 5,070 of 5,081 deliberately planted faults. |
| What comes next? | £1.87m in the next 12 weeks. Test error 8.9%, against 13.1% for repeating last year. |
<!-- results:end -->

Read the [executive report](reports/executive_report.md) for the explanations and recommended actions.

## What is in the project

| Part | What it does | Where |
|---|---|---|
| Tableau | Five pages that go from the problem to the plan, each ending in actions. Click a region or category on page 1 to filter it | [`tableau/`](tableau) |
| Python and pandas | Imports weekly files, removes duplicates, repairs gaps, checks revenue, works out profit and flags unusual lines | [`pipeline.py`](src/wholesale/pipeline.py) |
| SQL | Star schema and 23 result tables. Each metric is defined once and used everywhere | [`sql/`](sql) |
| Excel | Weekly report with live formulas. Change the yellow week cell and every figure updates | [`reports/weekly/`](reports/weekly) |
| Power Query | The same cleaning rules rebuilt in M, and checked against Python on Microsoft's own Power Query engine: 212,889 rows, revenue and gross profit all agree to the penny | [`power_query/`](power_query) |
| Forecast | Five methods compared, then tested once on 12 weeks they had not seen | [`forecast.py`](src/wholesale/forecast.py) |
| Tests | 24 checks, run on every push to main | [`tests/`](tests) |

## How it fits together

```mermaid
flowchart LR
    A[155 weekly sales files] --> B[Python pipeline]
    M[Customers, prices, targets, CRM] --> B
    B --> C[(SQLite star schema)]
    B --> Q[Quarantine and review list]
    C --> D[SQL result tables]
    D --> E[Tableau workbook]
    D --> F[Weekly Excel report]
    D --> G[Executive report]
    B --> H[Forecast] --> E & G
    A --> P[Power Query version] --> R[Check against Python totals]
```

## Run it

Python 3.13 is the version tested.

```bash
pip install -r requirements.txt
python run.py                     # clean, analyse and rebuild every output (about a minute)
python run.py --week 2026-12-07   # weekly Excel report as it would have looked on that date
python -m pytest                  # run the checks
```

Open `tableau/UK_Wholesale_Commercial_Performance.twbx` in Tableau Public or Tableau Desktop. It was checked in the current Tableau Public app on a Mac; older versions are untested. The data is packed inside.

## Choices worth explaining

- **Fair comparisons.** Growth compares the same dates in both years. December's target is scaled to the days elapsed, following the shape of last December's sales.
- **Repair from evidence, never from averages.** A missing cost comes from the price list on that date. A missing discount is solved from the invoice total. Rows that cannot be repaired are set aside and counted.
- **Flag, don't delete.** Unusual lines stay in reported revenue and go on a review list. Likely keying errors are left out of the pricing analysis only.
- **Profit bridge that adds up.** The gap between two years splits into volume, mix, list price, discount and supplier cost, with nothing left over.
- **Promotions judged against what would have happened anyway.** Each is compared with the weeks before it and with other categories over the same weeks, with a range to show the uncertainty.
- **Pipeline weighted by our own win rates**, instead of the CRM's default percentages.
- **Forecast tested honestly.** The model was chosen on earlier weeks and scored once on the last 12. Another method, Holt-Winters, turned out slightly better on those 12 weeks. I kept the original choice, because switching after seeing the answer would make the test meaningless.

## About the data

This is an independent portfolio project using **synthetic data prepared using AI**. It is not connected to any real company.

- The findings show how the analysis works. They are not facts about a real wholesaler.
- The files include deliberate errors, listed in `data/reference/`, so the cleaning can be scored. Real files would probably be harder.
- Gross profit leaves out delivery, wages and overheads.
- The price recommendations assume how customers react. A real business should trial them first.

More detail: [data dictionary](docs/data_dictionary.md) · [methods and decisions](docs/methods.md) · [Power Query guide](docs/power_query_guide.md)
