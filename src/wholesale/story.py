"""The words on the dashboards. Every number is worked out from the same tables the charts use."""
from __future__ import annotations

import pandas as pd

from .executive_report import TAKE_UP


def k(v: float) -> str:
    return f"{'-' if v < 0 else ''}£{int(abs(v) / 1000 + .5):,}K"


def mil(v: float) -> str:
    return f"£{v / 1e6:.2f}M"


def recovery_plan(t: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """What each fix could be worth in yearly gross profit. The rows overlap in places, so they are never added together."""
    sku, promo, rep, c = t["products"], t["promotions"], t["sales_reps"].set_index("sales_rep_name"), t["customers"]
    drinks = promo[(promo.category == "Beers, Wines & Spirits") & promo.start_date.str.startswith("2026")]
    top = rep.discretionary_rate.idxmax()
    peers = rep.drop(top).discretionary_rate.median()
    excess = rep.loc[top, "discretionary_discount"] * (1 - peers / rep.loc[top, "discretionary_rate"])
    lapsing = c[c.status.isin(["At risk", "Inactive"])]
    margin = c.gross_profit.sum() / c.revenue.sum()
    winback = lapsing.last_52w_revenue.sum() * TAKE_UP * margin
    cross = t["cross_sell"].potential_gross_profit.sum() * TAKE_UP
    rows = [
        (f"Reprice {(sku.recommended_increase > 0).sum()} products", "Pricing, January", sku.gp_impact_base.sum(),
         f"{k(sku.gp_impact_cautious.sum())} to {k(sku.gp_impact_base.sum())}"),
        ("Drop the deep drinks rebates", "Marketing, before summer", -drinks.incremental_gp.sum(),
         f"{k(-drinks.incremental_gp_high.sum())} to {k(-drinks.incremental_gp_low.sum())}"),
        ("Fill the obvious range gaps", "Account managers, by spring", cross, f"{k(cross)} if 1 in 5 say yes"),
        ("Win back quiet customers", "Account managers, this week", winback, f"{k(winback)} if 1 in 5 return"),
        ("Bring one rep's discounts into line", "Sales manager, now", excess, f"{k(excess)}"),
    ]
    out = pd.DataFrame(rows, columns=["action", "owner", "yearly_profit", "worth"])
    return out.sort_values("yearly_profit", ascending=False, ignore_index=True)


def build(t: dict[str, pd.DataFrame], scores: pd.DataFrame) -> dict[str, dict]:
    s = t["sales"][t["sales"].year == t["sales"].year.max()]
    rev, rev_py, gp, gp_py = s.revenue.sum(), s.revenue_py.sum(), s.gross_profit.sum(), s.gross_profit_py.sum()
    step = t["profit_bridge"].set_index("step").bar_size
    by_month = s.groupby("month_no")[["revenue", "revenue_py", "gross_profit", "gross_profit_py"]].sum()
    trailing = (by_month.gross_profit / by_month.gross_profit_py < by_month.revenue / by_month.revenue_py).sum()
    region = s.groupby("region")[["revenue", "target"]].sum()
    behind = (region.revenue < region.target).sum()
    cat = s.groupby("category")[["revenue", "revenue_py", "gross_profit", "gross_profit_py"]].sum()
    drinks = cat.loc["Beers, Wines & Spirits"]

    c = t["customers"]
    lapsing = c[c.status.isin(["At risk", "Inactive"])].sort_values("last_52w_revenue", ascending=False)
    under = c[c.margin_gap_gbp < 0]
    worst = under.nsmallest(10, "margin_gap_gbp")
    cross = t["cross_sell"].groupby("category").potential_gross_profit.sum().sort_values(ascending=False)
    keep = t["retention"].set_index("member")
    weakest = keep.drop("All customers").net_revenue_retention.idxmin()

    o = t["opportunities"]
    won, lost = o[o.status == "Won"], o[o.status == "Lost"]
    reasons = lost.groupby("lost_reason").value.sum().sort_values(ascending=False)
    slots = lost.assign(slot=lost.lost_reason.eq("Delivery slots")).groupby("region").slot.mean().sort_values(ascending=False)
    elsewhere = lost[lost.region != slots.index[0]].lost_reason.eq("Delivery slots").mean()
    source = o[o.status != "Open"].groupby("lead_source").won_flag.mean().sort_values(ascending=False)
    rep = t["sales_reps"].set_index("sales_rep_name")
    generous = rep.discretionary_discount.idxmax()

    p = t["price_v_cost"].set_index("category")
    gap = p.gap.sort_values(ascending=False)
    sku, promo, band = t["products"], t["promotions"], t["discount_bands"].set_index("band")
    year = promo[promo.start_date.str.startswith("2026")]
    bad = year[(year.category == "Beers, Wines & Spirits")]
    deep = band[band.index.str.contains("15-20|20%")]

    f = t["forecast"]
    ahead = f[f.series == "Next 12 weeks"]
    test = f[f.series == "Test forecast (holdout)"].merge(f[f.series == "Actual"][["week_start", "weekly_revenue"]], on="week_start", suffixes=("", "_real"))
    inside = ((test.weekly_revenue_real >= test.low) & (test.weekly_revenue_real <= test.high)).sum()
    model = float(scores.loc[scores.chosen, "holdout_wape"].iloc[0])
    naive = float(scores.loc[scores.model == "Same week last year", "holdout_wape"].iloc[0])
    plan = recovery_plan(t)

    return {
        "problem": dict(
            headline=f"We sold {k(rev - rev_py)} more this year and kept only {k(gp - gp_py)} of it as profit",
            answer=f"Each extra £1 of sales left us {(gp - gp_py) / (rev - rev_py) * 100:.0f}p. Last year's sales left {gp_py / rev_py * 100:.0f}p in the £1. "
                   f"Price rises brought in {k(step['List price rises'])}, but suppliers took {k(-step['Supplier cost rises'])} straight back.",
            gap_title="Profit lagged sales in " + ("every month" if trailing == len(by_month) else f"{trailing} of {len(by_month)} months"),
            region_title=f"{behind} of {len(region)} regions are behind target",
            cards=[("Drinks sell more and earn less", f"Beers, wines and spirits grew by {k(drinks.revenue - drinks.revenue_py)}, yet their profit fell by {k(drinks.gross_profit_py - drinks.gross_profit)}. Tab 4 shows why."),
                   ("Deeper discounts ate the extra volume", f"Selling more earned {k(step['Volume'])}. Deeper discounts gave {k(-step['Deeper discounts'])} of it away. Tabs 3 and 4 show where."),
                   ("Growth hides the problem", f"We are {rev / s.target.sum() - 1:.1%} ahead of the sales target, so the year looks fine at first glance. A profit target alongside it would show this early.")]),
        "customers": dict(
            headline=f"{len(lapsing)} customers worth {k(lapsing.last_52w_revenue.sum())} a year have gone quiet, and {len(under)} pay us too little",
            answer=f"We keep {keep.loc['All customers', 'customer_retention']:.0%} of customers, so this is not a crisis. It is a list of names to ring and terms to look at again.",
            cards=[("Ring these five first", f"The five biggest quiet accounts bought {k(lapsing.last_52w_revenue.head(5).sum())} in the last 52 weeks. {lapsing.customer_name.iloc[0]} is the largest."),
                   ("Reopen ten sets of terms", f"The ten lowest payers earn us {k(-worst.margin_gap_gbp.sum())} less than their mix of products should. Start with {worst.customer_name.iloc[0]}."),
                   (f"Offer {cross.index[0].lower()} and {cross.index[1].lower()}", f"Similar customers buy them and these do not. Filling both gaps completely would add {k(cross.iloc[:2].sum())} of profit.")],
            retention_title=f"Only {weakest.lower()} are spending less" if (keep.net_revenue_retention < 1).sum() == 1 else "Are existing customers spending more?"),
        "pipeline": dict(
            headline=f"For every £1 of new business we win, we lose £{lost.value.sum() / won.value.sum():.2f}, and price is the main reason",
            answer=f"Price explains {reasons.iloc[0] / reasons.sum():.0%} of lost value. The answer is not simply to go cheaper: the rep who discounts most does not win the most.",
            cards=[(f"{slots.index[0]} needs vans, not a pep talk", f"Delivery slots lose {slots.iloc[0]:.0%} of deals there and {elsewhere:.0%} elsewhere. Fix the slots before judging the salesperson."),
                   ("Put a limit on discretionary discount", f"{generous} gave away {k(rep.loc[generous, 'discretionary_discount'])}, {rep.loc[generous, 'discretionary_discount'] / rep.discretionary_discount.sum():.0%} of the team's total, and won {rep.loc[generous, 'conversion_rate']:.0%} of deals."),
                   (f"Ask happy customers for {source.index[0].lower()}s", f"{source.iloc[0]:.0%} of {source.index[0].lower()}s become customers, against {source.iloc[-1]:.0%} of {source.index[-1].lower()}s.")],
            slots_title=f"Delivery is a {slots.index[0].split(' & ')[0]} problem"),
        "pricing": dict(
            headline=f"Supplier costs outran our prices in {(gap > 0).sum()} of {len(gap)} categories. {gap.index[0]} is the worst",
            answer=f"{gap.index[0]} costs are up {p.loc[gap.index[0], 'cost_change']:.0%} since January 2024 and our prices only {p.loc[gap.index[0], 'price_change']:.0%}. "
                   f"Meanwhile our drinks promotions mostly paid people to buy what they were buying anyway.",
            cards=[(f"Raise {(sku.recommended_increase > 0).sum()} prices by up to {sku.recommended_increase.max():.0%}", f"Worth {k(sku.gp_impact_cautious.sum())} to {k(sku.gp_impact_base.sum())} of profit a year, depending on how many customers buy less."),
                   ("Drop the deep drinks rebates", f"The two this year lost {k(-bad.incremental_gp.sum())}. {bad.promo_name.iloc[0]} needed {bad.break_even_uplift.iloc[0]:.0%} more volume to break even and got {bad.volume_uplift.iloc[0]:.0%}."),
                   ("Ask for sign-off above 15% off", f"Sales at those discounts came to {k(deep.revenue.sum())} and earned {deep.gross_profit.sum() / deep.revenue.sum():.0%}, against {gp / rev:.0%} overall.")]),
        "plan": dict(
            headline=f"Expect about {mil(ahead.weekly_revenue.sum())} in the next 12 weeks, and use the quiet start to fix margin",
            answer=f"Sales dip to about {k(ahead.weekly_revenue.min())} a week over Christmas, then recover. January is the time to change prices, before volume returns.",
            kpis=[("Next 12 weeks", mil(ahead.weekly_revenue.sum()), f"{mil(ahead.low.sum())} to {mil(ahead.high.sum())}, adding weekly ranges"),
                  ("Typical miss when tested", f"{model:.1%}", f"{naive:.1%} if we had copied last year"),
                  ("Test weeks inside the range", f"{inside} of {len(test)}", "Fair, not perfect. Plan with the range"),
                  ("Biggest single fix", plan.worth.iloc[0], plan.action.iloc[0] + ", profit a year")],
            cards=[("This week", "Ring the quiet customers and cap discretionary discounts. Neither needs a system change."),
                   ("January", "Reprice in two waves, starting with dairy. Watch volume weekly and stop if it falls past break-even."),
                   ("Before summer", "Replace drinks rebates with a smaller offer, and test it in one region before running it everywhere.")]),
    }
