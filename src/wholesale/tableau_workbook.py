"""Build the packaged Tableau workbook: five pages that tell one story, from the problem to the plan."""
from __future__ import annotations

import tempfile
import zipfile
from pathlib import Path

import pandas as pd

from . import config as cfg, story
from .tableau_xml import (BPS, BREAK, CHANGE, CLARET, Dashboard, GBP, GBP_K, GBP_M, GREEN, INK, INT, MUSTARD, MUTED, PCT, SIGN, SLATE, STONE,
                          Sheet, Source, workbook)

NAME = "UK_Wholesale_Commercial_Performance"
IGD = "Why it matters: IGD puts profit across the whole UK food chain at about 1.5p in every £1 of a sample shopping basket (IGD, April 2026)."


def kpi(src: Source, name: str, heading: str, field: str, below: list, colour=INK) -> Sheet:
    """A headline number with one supporting line. `below` mixes plain text and '@field' references."""
    text = [(heading, 9, False, MUTED), ("Æ\n", 9, False, MUTED), ("@" + field, 18, True, colour), ("Æ\n", 9, False, MUTED)]
    s = Sheet(name, src).mark("Text", None, text=text + [(b, 9, False, MUTED) for b in below])
    return s.rule("cell", "<format attr='text-align' value='left' />")


def bars(src: Source, name: str, title: str, subtitle: str, dim: str, measure: str, colour=SLATE, colour_by=None, label=None,
         direction="DESC", sort_by=None) -> Sheet:
    s = Sheet(name, src, title, subtitle).shelf(rows=[f"none:{dim}"], cols=[measure])
    s.sort(f"none:{dim}", sort_by or measure, direction)
    return s.mark("Bar", colour, label=label or measure, colour_by=colour_by).hide_axis(measure, "cols").hide_field_label()


def define_sources(t: dict[str, pd.DataFrame]) -> dict[str, Source]:
    status = {"Active": STONE, "At risk": MUSTARD, "Inactive": CLARET, "Lost": STONE}
    return {
        "sales": Source("sales", "Sales, prior year and targets", t["sales"], {"revenue": GBP_K, "target": GBP_K, "gross_profit": GBP_K},
                        {"Gross margin": ("SUM([gross_profit]) / SUM([revenue])", PCT),
                         "Margin change bps": ("(SUM([gross_profit]) / SUM([revenue]) - SUM([gross_profit_py]) / SUM([revenue_py])) * 10000", BPS),
                         "Total revenue": ("SUM([revenue]) / 1000000", GBP_M), "Total gross profit": ("SUM([gross_profit]) / 1000000", GBP_M),
                         "YoY growth": ("SUM([revenue]) / SUM([revenue_py]) - 1", CHANGE),
                         "Growth %": ("SUM([revenue]) / SUM([revenue_py]) - 1", "*+0%;-0%"),
                         "Margin points": ("(SUM([gross_profit]) / SUM([revenue]) - SUM([gross_profit_py]) / SUM([revenue_py])) * 10000", "*+0;-0"),
                         "Profit growth": ("SUM([gross_profit]) / SUM([gross_profit_py]) - 1", "*+0%;-0%;0%"),
                         "Margin direction": ("IF SUM([gross_profit]) / SUM([revenue]) >= SUM([gross_profit_py]) / SUM([revenue_py]) THEN 'Gain' ELSE 'Loss' END", None),
                         "GP YoY growth": ("SUM([gross_profit]) / SUM([gross_profit_py]) - 1", CHANGE),
                         "MoM growth": ("SUM([revenue]) / SUM([revenue_pm]) - 1", CHANGE),
                         "Monthly change": ("SUM([revenue]) / SUM([revenue_pm]) - 1", "*+0%;-0%;0%"),
                         "Target attainment": ("SUM([revenue]) / SUM([target])", PCT),
                         "Variance to target": ("SUM([revenue]) - SUM([target])", '*+£#,##0,"K";-£#,##0,"K"'),
                         "Orders": ("COUNTD([order_id])", INT), "Average order value": ("SUM([revenue]) / COUNTD([order_id])", GBP)},
                        {"Margin direction": SIGN}, dims=["year"]),
        "customers": Source("customers", "Customers", t["customers"], {"revenue": GBP_K, "gross_profit": GBP_K, "margin_gap_gbp": GBP,
                                                                      "last_52w_revenue": GBP_K, "days_since_order": INT},
                            {"Gross margin": ("SUM([gross_profit]) / SUM([revenue])", PCT),
                             "Customers": ("COUNTD([customer_id])", INT),
                             "Active customers": ("SUM(IIF([status] = 'Active', 1, 0))", INT),
                             "Lapsing customers": ("SUM(IIF([status] = 'At risk' OR [status] = 'Inactive', 1, 0))", INT),
                             "Revenue lapsing": ("SUM(IIF([status] = 'At risk' OR [status] = 'Inactive', [last_52w_revenue], 0))", GBP_K),
                             "Profit below expected": ("SUM(IIF([margin_gap_gbp] < 0, [margin_gap_gbp], 0))", '*£#,##0,"K";-£#,##0,"K"'),
                             "Customers below expected": ("SUM(IIF([margin_gap_gbp] < 0, 1, 0))", INT),
                             "Orders per active customer": ("SUM(IIF([status] = 'Active', [orders], 0)) / SUM(IIF([status] = 'Active', 1, 0))", "*0.0")},
                            {"status": status, "terms": {"Ten lowest payers": CLARET, "Everyone else": STONE}}),
        "retention": Source("retention", "Retention", t["retention"], {"customer_retention": PCT, "net_revenue_retention": PCT,
                                                                      "gross_revenue_retention": PCT},
                            {"Direction": ("IF SUM([net_revenue_retention]) >= 1 THEN 'Gain' ELSE 'Loss' END", None)}, {"Direction": SIGN}),
        "cross_sell": Source("cross_sell", "Cross-sell gaps", t["cross_sell"], {"potential_revenue": GBP_K, "potential_gross_profit": GBP_K},
                             {"Customers with a gap": ("COUNTD([customer_id])", INT)}),
        "opportunities": Source("opportunities", "Opportunities", t["opportunities"], {"value": GBP_K, "weighted_value": GBP_K},
                                {"Conversion rate": ("AVG([won_flag])", PCT),
                                 "Open deals": ("SUM(IIF([status] = 'Open', 1, 0))", INT), "Won deals": ("SUM(IIF([status] = 'Won', 1, 0))", INT),
                                 "Lost deals": ("SUM(IIF([status] = 'Lost', 1, 0))", INT),
                                 "Expected revenue": ("SUM(IIF([status] = 'Open', [value], 0))", GBP_K),
                                 "Weighted pipeline": ("SUM([weighted_value])", GBP_K),
                                 "Lost to delivery": ("SUM(IIF([lost_reason] = 'Delivery slots', 1, 0)) / SUM(IIF([status] = 'Lost', 1, 0))", "*0%"),
                                 "Won value": ("SUM(IIF([status] = 'Won', [value], 0)) / 1000000", GBP_M),
                                 "Lost value": ("SUM(IIF([status] = 'Lost', [value], 0)) / 1000000", GBP_M)}, {"status": {"Open": STONE, "Won": GREEN, "Lost": CLARET}}),
        "sales_reps": Source("sales_reps", "Sales representatives", t["sales_reps"],
                             {"revenue": GBP_K, "conversion_rate": PCT, "discretionary_discount": GBP_K, "gross_margin": PCT, "won_value": GBP_K},
                             colours={"standout": {"Discounts most": CLARET, "Wins least": MUSTARD, "Rest of the team": SLATE}}),
        "products": Source("products", "Products", t["products"], {"gp_impact_base": GBP, "gross_margin": PCT, "gross_margin_py": PCT,
                                                                  "recommended_increase": PCT, "break_even_volume_loss": PCT, "margin_change_bps": INT},
                           {"Margin": ("SUM([gross_profit]) / SUM([revenue])", PCT), "Profit at stake": ("SUM([gp_impact_base])", GBP_K),
                            "Cautious case": ("SUM([gp_impact_cautious])", GBP_K),
                            "Products to reprice": ("SUM(IIF([recommended_increase] > 0, 1, 0))", INT)}),
        "promotions": Source("promotions", "Promotions", t["promotions"], {"incremental_gp": "*£#,##0;-£#,##0", "volume_uplift": PCT, "break_even_uplift": PCT},
                             {"Promotion profit effect": ("SUM([incremental_gp])", '*£#,##0,"K";-£#,##0,"K"')},
                             {"verdict": {"Made profit": GREEN, "About break-even": STONE, "Lost profit": CLARET}}),
        "price_v_cost": Source("price_v_cost", "Price against cost", t["price_v_cost"], {"cost_change": "*0%", "price_change": "*0%", "gap": PCT},
                               colours={"direction": SIGN}),
        "discount_bands": Source("discount_bands", "Discount bands", t["discount_bands"], {"gross_margin": PCT, "revenue": GBP_K}),
        "profit_bridge": Source("profit_bridge", "Gross profit bridge", t["profit_bridge"], {"bar_start": GBP_K, "bar_size": '*£#,##0,"K";-£#,##0,"K"'},
                                colours={"direction": {"Total": SLATE, "Increase": GREEN, "Decrease": CLARET}}),
        "forecast": Source("forecast", "Weekly forecast", t["forecast"], {"actual": GBP_K, "predicted": GBP_K, "low": GBP_K, "high": GBP_K, "weekly_revenue": GBP_K},
                           colours={"series": {"Actual": SLATE, "Test forecast (holdout)": MUSTARD, "Next 12 weeks": GREEN}}),
        "plan": Source("plan", "Recovery plan", t["plan"], {"yearly_profit": GBP_K}),
    }


def problem(s: Source, bridge: Source, w: dict) -> tuple[Dashboard, str]:
    d = Dashboard("1 The problem", "1 OF 5   THE PROBLEM", w["headline"], w["answer"], answer_width=900)
    cards = [
        kpi(s, "KPI revenue", "Revenue", "usr:Total revenue", ["@usr:YoY growth", " on last year"]),
        kpi(s, "KPI profit", "Gross profit", "usr:Total gross profit", ["@usr:GP YoY growth", " on last year"]),
        kpi(s, "KPI margin", "Gross margin", "usr:Gross margin", ["@usr:Margin change bps", " on last year"], CLARET),
        kpi(s, "KPI target", "Against sales target", "usr:Target attainment", ["@usr:Variance to target", " to target"]),
        kpi(s, "KPI mom", "Month on month", "usr:MoM growth", ["Last full month"]).keep("none:is_last_full_month", "Yes"),
        kpi(s, "KPI order value", "Average order value", "usr:Average order value", ["@usr:Orders", " orders"]),
    ]
    gap = Sheet("Growth gap", s, w["gap_title"], "Growth on last year. Grey: sales. Red: gross profit")
    gap.dual("rows", "usr:Growth %", "usr:Profit growth", "none:month_label").mark("Line", SLATE)
    gap.mark("Line", SLATE, axis=("y", "usr:Growth %"), size=1.6).mark("Line", CLARET, axis=("y", "usr:Profit growth"), size=1.6)
    gap.axis_title("usr:Growth %", "rows")
    fall = Sheet("Profit bridge", bridge, "Where the money went", "Gross profit, last year to this year, whole business")
    fall.shelf(rows=["sum:bar_start"], cols=["none:step"]).sort("none:step", "sum:step_order", "ASC").hide_field_label()
    fall.mark("GanttBar", colour_by="none:direction", size_by="sum:bar_size", label="sum:bar_size").hide_axis("sum:bar_start", "rows")
    monthly = Sheet("Monthly revenue", s, "Sales look healthy on their own", "Bars: revenue. Mustard line: target")
    monthly.dual("rows", "sum:revenue", "sum:target", "none:month_label").mark("Bar", SLATE, size=.8).mark("Bar", SLATE, axis=("y", "sum:revenue"), size=.8)
    monthly.mark("Line", MUSTARD, axis=("y", "sum:target")).axis_title("sum:revenue", "rows")
    region = Sheet("Region", s, w["region_title"], "Bar: revenue. Mustard: target. Click to filter")
    region.dual("cols", "sum:revenue", "sum:target", "none:region").sort("none:region", "sum:revenue").mark("Bar", SLATE)
    region.mark("Bar", SLATE, label="usr:Target attainment", axis=("x", "sum:revenue")).mark("GanttBar", MUSTARD, axis=("x", "sum:target"))
    region.hide_axis("sum:revenue", "cols").hide_field_label()
    category = bars(s, "Category", "Drinks bring in the most money", "Revenue by category. Click one to filter", "category", "sum:revenue")
    margin = Sheet("Category margin", s, "Dairy and drinks lost most margin", "Change on last year. 100 points = 1p in the £1")
    margin.shelf(rows=["none:category"], cols=["usr:Margin points"]).sort("none:category", "usr:Margin points", "ASC")
    margin.mark("Bar", colour_by="usr:Margin direction", label="usr:Margin points").hide_axis("usr:Margin points", "cols").hide_field_label()
    mom = Sheet("Growth on prior month", s, "Sales swing with the seasons", "Change on the month before")
    mom.shelf(rows=["usr:Monthly change"], cols=["none:month_label"]).mark("Line", SLATE).axis_title("usr:Monthly change", "rows")
    for chart in (gap, monthly, mom):
        chart.sort("none:month_label", "avg:month_no", "ASC").flat_labels("none:month_label").hide_field_label()
    for sheet in [*cards, gap, monthly, region, category, margin, mom]:
        if sheet.name != "KPI mom":
            sheet.keep("none:year", 2026, group=1)
        sheet.keep("none:region", group=2).keep("none:category", group=3)
    d.row(104, 82, *[(c, 202) for c in cards], title=False)
    d.filter(cards[0], "none:region", 916, 66, 150, 38)
    d.filter(cards[0], "none:category", 1074, 66, 152, 38)
    d.row(188, 222, (gap, 372), (fall, 478), (monthly, 362))
    d.row(412, 220, (region, 310), (category, 280), (margin, 288), (mom, 334))
    d.advice("WHAT IS BEHIND IT", w["cards"], IGD)
    return d, d.click_to_filter(region, category)


def customers(c: Source, r: Source, x: Source, w: dict) -> Dashboard:
    d = Dashboard("2 Customers", "2 OF 5   WHO", w["headline"], w["answer"])
    cards = [
        kpi(c, "KPI active", "Active customers", "usr:Active customers", ["@usr:Orders per active customer", " orders each this year"]),
        kpi(r, "KPI retention", "Customers kept", "sum:customer_retention", ["Last 52 weeks v prior 52"]).keep("none:dimension", "Total"),
        kpi(r, "KPI NRR", "Spend kept", "sum:net_revenue_retention", ["@sum:gross_revenue_retention", " before growth"]).keep("none:dimension", "Total"),
        kpi(c, "KPI lapsing", "Gone quiet", "usr:Lapsing customers", ["@usr:Revenue lapsing", " a year"], CLARET),
        kpi(c, "KPI gap", "Paying too little", "usr:Profit below expected", ["@usr:Customers below expected", " customers"], CLARET),
        kpi(x, "KPI cross-sell", "Cross-sell potential", "sum:potential_gross_profit", ["@usr:Customers with a gap", " customers"], GREEN),
    ]
    top = Sheet("Top customers", c, "Our ten biggest customers", "Grey: revenue. Green: the profit we keep from it")
    top.dual("cols", "sum:revenue", "sum:gross_profit", "none:customer_name").sort("none:customer_name", "sum:revenue").mark("Bar", STONE)
    top.mark("Bar", STONE, label="sum:revenue", axis=("x", "sum:revenue")).mark("Bar", GREEN, axis=("x", "sum:gross_profit"), size=.7)
    top.between("none:revenue_rank", 1, 10).hide_axis("sum:revenue", "cols").hide_field_label()
    scatter = Sheet("Revenue and margin", c, "Big does not always mean profitable", "One dot per customer. Red: the ten lowest payers for what they buy")
    scatter.shelf(rows=["usr:Gross margin"], cols=["sum:revenue"]).mark("Circle", colour_by="none:terms", detail=["none:customer_name", "none:segment"])
    scatter.between("sum:revenue", 3000, 400000).axis_title("usr:Gross margin", "rows", "Gross margin").axis_title("sum:revenue", "cols", "Revenue this year")
    lapse = Sheet("Win-back list", c, "Who to ring first", "Yearly spend. Mustard: slowing down. Red: stopped ordering")
    lapse.shelf(rows=["none:customer_name", "none:sales_rep_name"], cols=["sum:last_52w_revenue"]).sort("none:customer_name", "sum:last_52w_revenue")
    lapse.mark("Bar", colour_by="none:status", label="sum:last_52w_revenue").between("none:risk_rank", 1, 8).hide_axis("sum:last_52w_revenue", "cols").hide_field_label()
    low = bars(c, "Low payers", "Whose terms to reopen", "Profit short of what their basket should earn", "customer_name", "sum:margin_gap_gbp", CLARET,
               direction="ASC").between("none:gap_rank", 1, 8)
    freq = Sheet("Order frequency", c, "How often they order", "Number of customers").shelf(rows=["none:order_frequency"], cols=["usr:Customers"])
    freq.mark("Bar", SLATE, label="usr:Customers").hide_axis("usr:Customers", "cols").hide_field_label().between("sum:orders", 1, 9999)
    seg = bars(r, "Retention by segment", w["retention_title"], "Spend this year from customers we had last year", "member", "sum:net_revenue_retention",
               colour_by="usr:Direction")
    cross = bars(x, "Cross-sell by category", "What to offer next", "Profit if they bought like similar customers", "category", "sum:potential_gross_profit", GREEN)
    d.row(104, 82, *[(k, 202) for k in cards], title=False)
    d.row(188, 222, (lapse, 432), (scatter, 400), (top, 380))
    d.row(412, 220, (low, 320), (cross, 310), (seg, 310), (freq, 272))
    d.advice("DO THIS NEXT", w["cards"])
    return d


def pipeline(o: Source, reps: Source, w: dict) -> Dashboard:
    d = Dashboard("3 Sales pipeline", "3 OF 5   NEW BUSINESS", w["headline"], w["answer"])
    cards = [
        kpi(o, "KPI open deals", "Open deals", "usr:Open deals", ["New business in progress"]),
        kpi(o, "KPI expected", "If we win them all", "usr:Expected revenue", ["Expected revenue a year"]),
        kpi(o, "KPI weighted", "What we should expect", "usr:Weighted pipeline", ["At our past win rates"], GREEN),
        kpi(o, "KPI conversion", "Deals we win", "usr:Conversion rate", ["@usr:Won deals", " won, ", "@usr:Lost deals", " lost"]),
        kpi(o, "KPI won", "Won", "usr:Won value", ["A year, since Nov 2023"], GREEN),
        kpi(o, "KPI lost", "Lost", "usr:Lost value", ["A year, since Nov 2023"], CLARET),
    ]
    lost = bars(o, "Loss reasons", "Why we lose", "Yearly value of lost deals", "lost_reason", "sum:value", CLARET).keep("none:status", "Lost")
    rep = Sheet("Discount and winning", reps, "Discounting more does not win more", "One dot per salesperson. Hover for names. Mustard: wins least")
    rep.shelf(rows=["sum:conversion_rate"], cols=["sum:discretionary_discount"]).mark("Circle", colour_by="none:standout", label="none:name_shown", detail=["none:sales_rep_name"])
    rep.axis_title("sum:conversion_rate", "rows", "Deals won").axis_title("sum:discretionary_discount", "cols", "Discount given at own discretion this year")
    slots = bars(o, "Delivery losses", w["slots_title"], "Share of lost deals blamed on delivery slots", "region", "usr:Lost to delivery", MUSTARD).keep("none:status", "Lost")
    rep_won = bars(reps, "Rep wins", "What each person has won", "Yearly value of deals won since November 2023", "sales_rep_name", "sum:won_value", GREEN)
    source = bars(o, "Conversion by source", "Where the best leads come from", "Share of deals won", "lead_source", "usr:Conversion rate")
    stage = Sheet("Open pipeline by stage", o, "What is in the pipeline now", "Grey: full value. Green: what we should expect")
    stage.dual("rows", "usr:Expected revenue", "usr:Weighted pipeline", "none:stage").keep("none:status", "Open").mark("Bar", STONE)
    stage.mark("Bar", STONE, label="usr:Expected revenue", axis=("y", "usr:Expected revenue"), size=1.4)
    stage.mark("Bar", GREEN, axis=("y", "usr:Weighted pipeline"), size=.7).hide_axis("usr:Expected revenue", "rows").hide_field_label()
    new = Sheet("New deals and outcomes", o, "Deals each quarter", "Green: won. Red: lost. Grey: still open").shelf(rows=["sum:deals"], cols=["none:quarter"])
    new.mark("Bar", colour_by="none:status").axis_title("sum:deals", "rows").hide_field_label()
    d.row(104, 82, *[(k, 202) for k in cards], title=False)
    d.row(188, 222, (lost, 350), (rep, 482), (slots, 380))
    d.row(412, 220, (rep_won, 330), (source, 290), (stage, 296), (new, 296))
    d.advice("DO THIS NEXT", w["cards"], "Some people have closed few deals, so treat these as reasons to talk, not verdicts.")
    return d


def pricing(p: Source, promo: Source, price: Source, band: Source, w: dict) -> Dashboard:
    d = Dashboard("4 Pricing and promotions", "4 OF 5   WHY IT LEAKS", w["headline"], w["answer"])
    cards = [
        kpi(p, "KPI sku margin", "Gross margin this year", "usr:Margin", ["All products"]),
        kpi(p, "KPI reprice", "Products to reprice", "usr:Products to reprice", ["Cost has outrun price by 1.5% or more"], "#a87415"),
        kpi(p, "KPI price gain", "Worth, a year", "usr:Profit at stake", ["@usr:Cautious case", " if volume falls twice as fast"], GREEN),
        kpi(promo, "KPI promo", "What promotions did to profit", "usr:Promotion profit effect", ["2024 to 2026, against no promotion"], CLARET),
    ]
    cost = Sheet("Price against cost", price, "Where costs beat our price rises", "Cost rise v our price rise since January 2024. Red: costs won")
    cost.shelf(rows=["none:category"], cols=["sum:gap"]).sort("none:category", "sum:gap").hide_axis("sum:gap", "cols").hide_field_label()
    cost.mark("Bar", colour_by="none:direction", text=[("@sum:cost_change", 9, True, INK), (" v ", 9, False, MUTED),
                                                       ("@sum:price_change", 9, True, INK)])
    action = Sheet("Price recommendations", p, "Which prices to change first", "Suggested rise and profit gained a year. Hover for the volume it can afford to lose")
    action.shelf(rows=["none:product_name", "none:category"], cols=["sum:gp_impact_base"]).sort("none:product_name", "sum:gp_impact_base")
    action.mark("Bar", GREEN, text=[("+", 9, False, INK), ("@sum:recommended_increase", 9, False, INK), (" | ", 9, False, MUTED), ("@sum:gp_impact_base", 9, True, INK)],
                detail=["sum:break_even_volume_loss", "none:recommendation"])
    action.between("none:action_rank", 1, 9).hide_axis("sum:gp_impact_base", "cols").hide_field_label()
    promos = bars(promo, "Promotion results", "Did this year's promotions pay?", "Profit against running no promotion", "promo_name", "sum:incremental_gp",
                  colour_by="none:verdict", direction="ASC").keep("none:promo_year", "2026")
    disc = bars(band, "Discount bands", "Past 15% off, little is left", "Gross margin at each level of discount", "band", "sum:gross_margin",
                sort_by="sum:band_no", direction="ASC")
    erosion = bars(p, "Margin erosion", "Products that slipped most", "Margin points lost on last year. 100 points = 1p in the £1", "product_name", "sum:margin_change_bps", CLARET,
                   direction="ASC").between("none:fall_rank", 1, 8)
    d.row(104, 82, *[(k, 303) for k in cards], title=False)
    d.row(188, 244, (cost, 480), (action, 732))
    d.row(434, 198, (promos, 440), (disc, 352), (erosion, 420))
    d.advice("DO THIS NEXT", w["cards"])
    return d


def plan(f: Source, fixes: Source, w: dict) -> Dashboard:
    d = Dashboard("5 The plan", "5 OF 5   WHAT NOW", w["headline"], w["answer"])
    for i, (heading, value, below) in enumerate(w["kpis"]):
        d.text(14 + i * 303, 107, 297, 76, [(heading, 9, False, MUTED), BREAK, (value, 16, True, INK), BREAK, (below, 9, False, MUTED)], "#ffffff", pad=5)
    worth = Sheet("Recovery plan", fixes, "What each fix is worth", "Extra gross profit a year. Some overlap, so do not add them up")
    worth.shelf(rows=["none:action", "none:owner"], cols=["sum:yearly_profit"]).sort("none:action", "sum:yearly_profit")
    worth.mark("Bar", GREEN, label="none:worth").hide_axis("sum:yearly_profit", "cols").hide_field_label()
    line = Sheet("Weekly forecast", f, "Can we trust the forecast?", "Weekly revenue. Grey: actual. Mustard: test on unseen weeks. Green: next 12")
    line.shelf(rows=["sum:weekly_revenue"], cols=["none:week_start"]).mark("Line", colour_by="none:series")
    line.axis_title("sum:weekly_revenue", "rows").axis_title("none:week_start", "cols")
    table = Sheet("Forecast range", f, "The next 12 weeks", "Expected revenue each week, with the likely low and high").keep("none:series", "Next 12 weeks")
    table.shelf(rows=["sum:predicted"], cols=["none:week_start"]).mark("Bar", GREEN, size=1.0, text=[
        ("@sum:predicted", 9, True, INK), ("Æ\n", 8, False, MUTED), ("@sum:low", 8, False, MUTED), (" to ", 8, False, MUTED), ("@sum:high", 8, False, MUTED)])
    table.hide_axis("sum:predicted", "rows").axis_title("none:week_start", "cols")
    d.row(188, 234, (worth, 640), (line, 572))
    d.row(424, 208, (table, 1212))
    d.advice("WHEN", w["cards"])
    return d


def build(tables: dict[str, pd.DataFrame], scores: pd.DataFrame) -> Path:
    s, words = define_sources(tables), story.build(tables, scores)
    first, actions = problem(s["sales"], s["profit_bridge"], words["problem"])
    dashboards = [first, customers(s["customers"], s["retention"], s["cross_sell"], words["customers"]),
                  pipeline(s["opportunities"], s["sales_reps"], words["pipeline"]),
                  pricing(s["products"], s["promotions"], s["price_v_cost"], s["discount_bands"], words["pricing"]),
                  plan(s["forecast"], s["plan"], words["plan"])]
    xml = workbook(list(s.values()), dashboards, actions)
    cfg.TABLEAU_DIR.mkdir(exist_ok=True)
    out = cfg.TABLEAU_DIR / f"{NAME}.twbx"
    (cfg.TABLEAU_DIR / f"{NAME}.twb").write_text(xml, encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{NAME}.twb", xml)
        for src in s.values():
            src.write_hyper(Path(tmp))
            z.write(Path(tmp) / f"{src.key}.hyper", f"Data/Extracts/{src.key}.hyper")
    return out
