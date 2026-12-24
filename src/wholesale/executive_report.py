"""Executive report and README results. Every number is read from the marts, so words and data cannot drift apart."""
from __future__ import annotations

import re

import pandas as pd

from .config import NOTICE, REPORTS, ROOT
from .forecast import Forecast
from .pipeline import Result

TAKE_UP = 0.20  # share of cross-sell and win-back potential assumed achievable


def k(v: float) -> str:
    return f"{'-' if v < 0 else ''}£{int(abs(v) / 1000 + .5):,}k"  # halves round up, as in Tableau and Excel


def mil(v: float) -> str:
    return f"£{v / 1e6:.2f}m"


def facts(m: dict[str, pd.DataFrame], fc: Forecast, res: Result, score: pd.DataFrame) -> dict:
    kpi, reg = m["mart_kpi"].iloc[0], m["mart_region"].set_index("region")
    cat, cust, rep = m["mart_category"].set_index("category"), m["mart_customer"], m["mart_rep"].set_index("sales_rep_id")
    sku, promo, pipe = m["mart_sku"], m["mart_promotion"], m["mart_open_pipeline"]
    b = m["mart_gp_bridge"].drop(columns="category").sum()
    disc = m["mart_discount_source"].pivot(index="source", columns="ytd", values="discount_value")
    ret = m["mart_retention"].query("dimension == 'Total'").iloc[0]
    loss = m["mart_loss"]
    drinks = promo[(promo.category == "Beers, Wines & Spirits") & promo.start_date.str.startswith("2026")]
    top_rep = rep["discretionary_rate"].idxmax()
    peers = rep.drop(top_rep)["discretionary_rate"].median()
    lapsing = cust[cust.status.isin(["At risk", "Inactive"])]
    kept = lapsing.last_52w_revenue.sum() * TAKE_UP
    s = fc.scores.set_index("model")
    return dict(
        kpi=kpi, reg=reg, cat=cat, rep=rep, sku=sku, promo=promo, b=b, ret=ret, drinks=drinks, disc=disc, lapsing=lapsing, scores=s, fc=fc,
        yoy=kpi.revenue / kpi.revenue_py - 1, gp_yoy=kpi.gross_profit / kpi.gross_profit_py - 1,
        gm=kpi.gross_profit / kpi.revenue, gm_py=kpi.gross_profit_py / kpi.revenue_py,
        aov=kpi.revenue / kpi.orders, aov_py=kpi.revenue_py / kpi.orders_py, attain=kpi.revenue / kpi.target,
        top_rep=rep.loc[top_rep], peer_rate=peers,
        excess=rep.loc[top_rep, "discretionary_discount"] * (1 - peers / rep.loc[top_rep, "discretionary_rate"]),
        breaches=res.exceptions[res.exceptions.rule == "Discount above authority"].sales_rep_id.eq(top_rep).mean(),
        reprice=sku[sku.recommended_increase > 0], cross=m["mart_cross_sell"], pipe=pipe,
        won=rep.won.sum(), lost=rep.lost.sum(), ne=rep[rep.region == "North East & Yorkshire"].iloc[0],
        ne_loss=loss[loss.region == "North East & Yorkshire"].set_index("lost_reason").deals,
        rest_loss=loss[loss.region != "North East & Yorkshire"].groupby("lost_reason").deals.sum(),
        price_loss=loss[loss.lost_reason == "Price"].lost_value.sum() / loss.lost_value.sum(),
        winback=kept, winback_gp=kept * kpi.gross_profit / kpi.revenue, raw=int(res.audit.rows.iloc[1]), lines=len(res.sales), score=score,
        inside=((fc.holdout.actual >= fc.holdout.low) & (fc.holdout.actual <= fc.holdout.high)).sum())


def executive_report(f: dict) -> str:
    x, reg, cat, rp, dr, b, ne = f["kpi"], f["reg"], f["cat"], f["reprice"], f["drinks"], f["b"], f["ne"]
    chosen, naive = f["scores"].loc[f["fc"].chosen], f["scores"].loc["Same week last year"]
    region_rows = "\n".join(f"| {r} | {mil(v.revenue)} | {v.yoy_growth:+.1%} | {v.attainment:.1%} | {k(v.variance)} | {v.gross_margin:.1%} | {(v.gross_margin - v.gross_margin_py) * 1e4:+.0f} |"
                            for r, v in reg.iterrows())
    cat_rows = "\n".join(f"| {c} | {mil(v.revenue)} | {v.yoy_growth:+.1%} | {v.gross_margin:.1%} | {v.margin_change_bps:+.0f} |" for c, v in cat.iterrows())
    behind = reg[reg.attainment < 1]
    ne_slots, rest_slots = f["ne_loss"].get("Delivery slots", 0) / f["ne_loss"].sum(), f["rest_loss"]["Delivery slots"] / f["rest_loss"].sum()
    cs = f["cross"]
    return f"""# Executive sales performance report

**Thames & Shire Wholesale, 1 January to 20 December 2026, compared with the same dates in 2025**

> {NOTICE} This file is written by `src/wholesale/executive_report.py` from the SQL results.

## The short version

Sales are strong but the extra revenue is barely reaching profit. Revenue grew {f['yoy']:.1%} to {mil(x.revenue)} and beat target by {k(x.revenue - x.target)}. Gross profit grew only {f['gp_yoy']:.1%}, because gross margin fell from {f['gm_py']:.1%} to {f['gm']:.1%}.

The main cause is supplier costs, which rose faster in percentage terms than our prices. Two smaller leaks are easier to fix: drinks promotions were too deep to pay for themselves, and one salesperson gives away far more discount than anyone else.

| Measure | This year | Last year | Change |
|---|---:|---:|---:|
| Revenue | {mil(x.revenue)} | {mil(x.revenue_py)} | {f['yoy']:+.1%} |
| Revenue against target | {f['attain']:.1%} | | {k(x.revenue - x.target)} ahead |
| Gross profit | {mil(x.gross_profit)} | {mil(x.gross_profit_py)} | {f['gp_yoy']:+.1%} |
| Gross margin | {f['gm']:.1%} | {f['gm_py']:.1%} | {(f['gm'] - f['gm_py']) * 1e4:+.0f} basis points |
| Orders | {x.orders:,.0f} | {x.orders_py:,.0f} | {x.orders / x.orders_py - 1:+.1%} |
| Average order value | £{f['aov']:,.0f} | £{f['aov_py']:,.0f} | {f['aov'] / f['aov_py'] - 1:+.1%} |

![Revenue against target](figures/1_revenue_against_target.png)

## Why profit grew less than revenue

Selling more added {k(b.volume_effect)} and list price rises added {k(b.list_price_effect)}. Supplier cost rises took back {k(abs(b.supplier_cost_effect))}, and deeper discounts took another {k(abs(b.discount_effect))}. The change in product mix was small ({k(b.mix_effect)}).

Price rises covered the cost increase in pounds ({b.list_price_effect / abs(b.supplier_cost_effect):.0%}), but not in percentage terms, so margin still fell. Once discounts are counted, we recovered {(b.list_price_effect + b.discount_effect) / abs(b.supplier_cost_effect):.0%}.

![Gross profit bridge](figures/2_gross_profit_bridge.png)

| Category | Revenue | Growth | Gross margin | Margin change (basis points) |
|---|---:|---:|---:|---:|
{cat_rows}

## Regions

| Region | Revenue | Growth | Against target | Variance | Gross margin | Margin change (basis points) |
|---|---:|---:|---:|---:|---:|---:|
{region_rows}

{' and '.join(behind.index)} missed target. In North East & Yorkshire, delivery slots are the reason given for {ne_slots:.0%} of lost deals, against {rest_slots:.0%} elsewhere. The region has won {ne.won:.0f} of {ne.won + ne.lost:.0f} closed deals since November 2023. That points to a service problem first and a sales problem second.

## Promotions

Of {len(f['promo'])} promotions since 2024, {(f['promo'].verdict == 'Made profit').sum()} clearly made money and {(f['promo'].verdict == 'Lost profit').sum()} clearly lost it. The two drinks promotions in 2026 cost {k(abs(dr.incremental_gp.sum()))} of gross profit. At a {dr.iloc[0].promo_discount_pct:.0%} discount, "{dr.iloc[0].promo_name}" needed volume to rise {dr.iloc[0].break_even_uplift:.0%} to break even. It rose about {dr.iloc[0].volume_uplift:.0%}.

![Promotion results](figures/3_promotion_results.png)

## Customers

- **Retention is sound.** {f['ret'].customer_retention:.0%} of customers from the previous 52 weeks are still buying. Existing customers now spend {f['ret'].net_revenue_retention:.0%} of what they did, after losses.
- **{len(f['lapsing'])} customers have gone quiet.** They were worth {k(f['lapsing'].last_52w_revenue.sum())} a year. They are judged against their own ordering rhythm, so a weekly buyer is flagged long before a monthly one.
- **Cross-selling.** {cs.customer_id.nunique()} active customers do not buy a category that at least 60% of similar customers do. Filling every gap at normal spend would add {k(cs.potential_gross_profit.sum())} of gross profit. A {TAKE_UP:.0%} success rate would add {k(cs.potential_gross_profit.sum() * TAKE_UP)}.

## Sales pipeline

There are {len(f['pipe'])} open deals worth {k(f['pipe'].expected_revenue.sum())} a year. Weighted by our own past win rates, that is {k(f['pipe'].weighted_historic.sum())}. The CRM's default percentages would say {k(f['pipe'].weighted_crm.sum())}, because they undervalue early-stage deals. We have won {f['won'] / (f['won'] + f['lost']):.0%} of closed deals. Price accounts for {f['price_loss']:.0%} of lost value.

## Recommended actions

Values are gross profit over roughly a year unless stated. They overlap, so they should not be added together.

| | Action | Worth | How sure are we? |
|---|---|---:|---|
| 1 | Raise list prices on {len(rp)} products by up to 5%, starting with dairy. Ask suppliers for cost relief on the {rp.recommendation.str.contains('renegotiate').sum()} worst. | {k(rp.gp_impact_cautious.sum())} to {k(rp.gp_impact_base.sum())} | Depends on how customers react. Range assumes volume falls 2% or 1% for each 1% on price. Trial it first. |
| 2 | Cap drinks promotions at the point where they pay, or swap discount for added value such as free mixers. | up to {k(abs(dr.incremental_gp.sum()))} | Good evidence: every drinks promotion since 2024 lost money. |
| 3 | Require sign-off for discounts more than 8 points above contract and promotion. {f['breaches']:.0%} of breaches come from {f['top_rep'].sales_rep_name}. | {k(f['excess'])} | Strong evidence on the discount. Talk to them before acting, as there may be a local reason. |
| 4 | Fix delivery slots in North East & Yorkshire before spending more on sales there. | {k(abs(reg.loc['North East & Yorkshire', 'variance']))} revenue shortfall | The reason codes are consistent, but the cost of extra slots is not in this data. |
| 5 | Call the {len(f['lapsing'])} quiet customers, largest first. | about {k(f['winback_gp'])} | Assumes {TAKE_UP:.0%} come back. |

## Next 12 weeks

We expect {mil(f['fc'].future.predicted.sum())} of revenue between 21 December and 14 March, with the usual Christmas and January dip. On 12 weeks the model had not seen, its average error was {chosen.holdout_wape:.1%}, against {naive.holdout_wape:.1%} from repeating last year. It ran {abs(chosen.holdout_bias):.0%} {'low' if chosen.holdout_bias < 0 else 'high'}, and {f['inside']} of 12 weeks fell inside its 80% range, so treat the range as slightly too narrow.

![Forecast](figures/5_forecast.png)

## Limits of this analysis

- All data is synthetic. The findings show the method and are not evidence about any real business.
- Gross margin excludes delivery, wages and overheads, so a "profitable" customer may still be expensive to serve.
- Promotion results compare each promotion with the four weeks before it, adjusted for how other categories moved. They do not capture stock bought early or sales taken from other products.
- Targets were set as last year plus 6%. They are a simple yardstick.
"""


def readme_results(f: dict) -> str:
    x, dr, s = f["kpi"], f["drinks"], f["scores"]
    rp = f["reprice"]
    planted = f["score"]
    return f"""| Question | Answer from the data |
|---|---|
| Are we growing? | Revenue is up {f['yoy']:.1%} to {mil(x.revenue)}, {f['attain']:.0%} of target. Gross profit is up only {f['gp_yoy']:.1%}. |
| Why the gap? | Margin fell {(f['gm_py'] - f['gm']) * 1e4:.0f} basis points. Supplier cost rises cost {k(abs(f['b'].supplier_cost_effect))} and deeper discounts {k(abs(f['b'].discount_effect))}, against {k(f['b'].list_price_effect)} from list price rises. |
| Do promotions pay? | {(f['promo'].verdict == 'Made profit').sum()} of {len(f['promo'])} clearly did. The two 2026 drinks promotions lost {k(abs(dr.incremental_gp.sum()))}. |
| Where is discount leaking? | {f['breaches']:.0%} of over-authority discounts come from one salesperson. |
| What should prices do? | Raise {len(rp)} products by up to 5%, worth {k(rp.gp_impact_cautious.sum())} to {k(rp.gp_impact_base.sum())} a year depending on how volume reacts. |
| Can we trust the data? | {f['raw']:,} raw rows cleaned to {f['lines']:,}. The pipeline caught {planted.caught.sum():,} of {planted.planted.sum():,} deliberately planted faults. |
| What comes next? | {mil(f['fc'].future.predicted.sum())} in the next 12 weeks. Test error {s.loc[f['fc'].chosen, 'holdout_wape']:.1%}, against {s.loc['Same week last year', 'holdout_wape']:.1%} for repeating last year. |"""


def write(m, fc, res, score) -> dict:
    f = facts(m, fc, res, score)
    (REPORTS / "executive_report.md").write_text(executive_report(f), encoding="utf-8")
    readme = ROOT / "README.md"
    if readme.exists():
        text = re.sub(r"(<!-- results:start -->\n).*?(<!-- results:end -->)", lambda g: g[1] + readme_results(f) + "\n" + g[2],
                      readme.read_text(encoding="utf-8"), flags=re.S)
        readme.write_text(text, encoding="utf-8")
    return f
