"""Extracts for the Tableau workbook: one tidy table per subject, taken from the SQL marts."""
from __future__ import annotations

import sqlite3

import numpy as np
import pandas as pd

from .config import COMPANY
from .forecast import Forecast
from .story import recovery_plan

# Actuals, prior year, prior month and targets are stacked as rows of one table. Every measure then answers to the
# same Year, Region and Category filters, and growth is a plain ratio of two sums instead of a fragile table calculation.
SALES_SQL = """
WITH a AS (
    SELECT order_date, region, category, sale_order_id AS order_id,
           line_revenue AS rev, gross_profit AS gp FROM v_sales
), r AS (SELECT as_of FROM report_date)
SELECT 'Actual' AS row_type, strftime('%Y-%m-01', order_date) AS month, region, category, order_id,
       SUM(rev) AS revenue, SUM(gp) AS gross_profit, NULL AS revenue_py, NULL AS gross_profit_py, NULL AS revenue_pm, NULL AS target
FROM a GROUP BY 2, 3, 4, 5
UNION ALL
SELECT 'Prior year', strftime('%Y-%m-01', order_date, '+1 year'), region, category, NULL, NULL, NULL, SUM(rev), SUM(gp), NULL, NULL
FROM a, r WHERE date(order_date, '+1 year') <= as_of GROUP BY 2, 3, 4
UNION ALL
SELECT 'Prior month', date(order_date, 'start of month', '+1 month'), region, category, NULL, NULL, NULL, NULL, NULL, SUM(rev), NULL
FROM a, r WHERE date(order_date, 'start of month', '+1 month') < date(as_of, 'start of month')
   OR (date(order_date, 'start of month', '+1 month') = date(as_of, 'start of month') AND strftime('%d', order_date) <= strftime('%d', as_of))
GROUP BY 2, 3, 4
UNION ALL
SELECT 'Target', month_start, region, category, NULL, NULL, NULL, NULL, NULL, NULL, target_to_date_gbp
FROM mart_target, r WHERE month_start <= as_of
"""

LABELS = {"volume_effect": "Volume", "mix_effect": "Product mix", "list_price_effect": "List price rises",
          "discount_effect": "Deeper discounts", "supplier_cost_effect": "Supplier cost rises"}


def bridge_steps(m: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Waterfall rows: where each bar starts and how tall it is."""
    b = m["mart_gp_bridge"].drop(columns="category").sum()
    rows, level = [("Last year", 0.0, b.gp_py, "Total")], b.gp_py
    for col, label in LABELS.items():
        rows.append((label, level, b[col], "Increase" if b[col] >= 0 else "Decrease"))
        level += b[col]
    rows.append(("This year", 0.0, b.gp_cy, "Total"))
    out = pd.DataFrame(rows, columns=["step", "bar_start", "bar_size", "direction"])
    out.insert(0, "step_order", range(1, len(out) + 1))
    return out


def build(con: sqlite3.Connection, m: dict[str, pd.DataFrame], fc: Forecast) -> dict[str, pd.DataFrame]:
    sales = pd.read_sql_query(SALES_SQL, con)
    sales["month"] = pd.to_datetime(sales["month"])
    sales["year"] = sales["month"].dt.year
    sales["month_label"], sales["month_no"] = sales["month"].dt.strftime("%b"), sales["month"].dt.month
    as_of = pd.Timestamp(con.execute("SELECT as_of FROM report_date").fetchone()[0])
    sales["is_last_full_month"] = np.where(sales["month"] == as_of.replace(day=1) - pd.offsets.MonthBegin(1), "Yes", "No")

    reps = m["mart_rep"]
    c = m["mart_customer"].merge(reps[["sales_rep_id", "sales_rep_name"]], on="sales_rep_id")
    c["gap_rank"] = c["margin_gap_gbp"].rank(method="first")
    risk = c["last_52w_revenue"].where(c["status"].isin(["At risk", "Inactive"]))
    c["risk_rank"] = risk.rank(method="first", ascending=False)
    c["revenue_rank"] = c["revenue"].rank(method="first", ascending=False)
    c["profit_rank"] = c["gross_profit"].rank(method="first", ascending=False)
    c["order_frequency"] = pd.cut(c["orders"].where(c["orders"] > 0) / 50.4, [0, .25, .5, 1, 2, 99],  # orders a week, year to date
                                  labels=["1 Monthly or less", "2 Every 2-4 weeks", "3 Every 1-2 weeks", "4 Weekly", "5 Twice weekly +"]
                                  ).astype(object)
    c = c[["customer_id", "customer_name", "segment", "region", "account_tier", "sales_rep_name", "status", "order_frequency",
           "last_order", "days_since_order", "orders", "revenue", "gross_profit", "expected_gp", "margin_gap_gbp", "discount_rate",
           "last_52w_revenue", "categories_bought", "revenue_rank", "profit_rank", "gap_rank", "risk_rank"]].copy()
    c["terms"] = np.where(c["gap_rank"] <= 10, "Ten lowest payers", "Everyone else")
    c["last_order"] = pd.to_datetime(c["last_order"])

    opp = pd.read_sql_query("""
        SELECT o.opportunity_id, o.prospect_name, o.segment, o.region, r.sales_rep_name, o.lead_source, s.stage_order || ' ' || o.stage AS stage,
               o.status, substr(COALESCE(closed_date, created_date), 3, 2) || ' Q' || ((strftime('%m', COALESCE(closed_date, created_date)) + 2) / 3) AS quarter,
               o.annual_value_gbp AS value, COALESCE(o.lost_reason, '') AS lost_reason, o.expected_close_date,
               CASE WHEN o.status = 'Open' THEN o.annual_value_gbp * s.historic_win_rate END AS weighted_value,
               CASE WHEN o.status = 'Won' THEN 1 WHEN o.status = 'Lost' THEN 0 END AS won_flag, 1 AS deals
        FROM fact_opportunity o JOIN dim_sales_rep r USING (sales_rep_id) JOIN mart_stage s USING (stage)""", con)
    opp["expected_close_date"] = pd.to_datetime(opp["expected_close_date"])

    ret = m["mart_retention"].query("dimension != 'Region'").copy()
    ret["member"] = np.where(ret["dimension"] == "Total", "All customers", ret["member"])

    price = m["mart_price_event"].groupby("category", as_index=False).agg(
        cost_change=("cost_change", lambda s: (1 + s).prod() - 1), price_change=("price_change", lambda s: (1 + s).prod() - 1))
    price["gap"] = price["cost_change"] - price["price_change"]
    price["direction"] = np.where(price["gap"] > 0, "Loss", "Gain")

    band = m["mart_discount_band"].copy()
    band["band_no"] = range(1, len(band) + 1)
    sku = m["mart_sku"][["sku", "product_name", "category", "revenue", "gross_profit", "gross_margin", "gross_margin_py",
                         "margin_change_bps", "cost_inflation", "price_increase", "recommended_increase", "break_even_volume_loss",
                         "gp_impact_base", "gp_impact_cautious", "recommendation"]].copy()
    sku["action_rank"] = sku["gp_impact_base"].rank(method="first", ascending=False)
    sku["fall_rank"] = sku["margin_change_bps"].rank(method="first")
    promo = m["mart_promotion"].copy()
    promo["promotion"] = promo["promo_name"] + " " + promo["start_date"].str[:4]

    promo["promo_year"] = promo["start_date"].str[:4]
    reps = reps.copy()
    reps["standout"] = np.where(reps["discretionary_discount"] == reps["discretionary_discount"].max(), "Discounts most",
                                np.where(reps["conversion_rate"] == reps["conversion_rate"].min(), "Wins least", "Rest of the team"))
    named = (reps["standout"] != "Rest of the team") | (reps["conversion_rate"] == reps["conversion_rate"].max())
    reps["name_shown"] = np.where(named, reps["sales_rep_name"], "")

    ranges = pd.concat([fc.holdout[["week_start", "predicted", "low", "high"]].assign(series="Test forecast (holdout)"),
                        fc.future.assign(series="Next 12 weeks")])
    weekly = pd.read_sql_query("""SELECT week_start, SUM(line_revenue) AS actual FROM v_sales
                                  WHERE week_start >= '2025-06-30' GROUP BY 1""", con, parse_dates=["week_start"])
    line = pd.concat([weekly.assign(series="Actual"), ranges], ignore_index=True)
    line["weekly_revenue"] = line.actual.fillna(line.predicted)

    out = {"sales": sales, "customers": c, "retention": ret, "cross_sell": m["mart_cross_sell"].drop(columns="penetration"),
           "opportunities": opp, "sales_reps": reps, "products": sku, "promotions": promo, "price_v_cost": price,
           "discount_bands": band.drop(columns="sort_key"), "profit_bridge": bridge_steps(m), "forecast": line}
    out["plan"] = recovery_plan(out)
    return {k: v.assign(data_note=f"Synthetic data - {COMPANY} is fictional") if k == "sales" else v for k, v in out.items()}
