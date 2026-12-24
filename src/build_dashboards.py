"""
Build Interactive Multi-Tab Executive HTML Dashboard Suite (Offline Plotly)
=========================================================================
Thames & Shire Wholesale Ltd (SYNTHETIC Independent Portfolio Project)

Generates dashboards/index.html containing all 4 requested commercial dashboards
plus Forecasting and ETL Data Quality Audit, pre-computed directly from the
validated data warehouse so every chart, KPI, and table is 100% reproducible.
Copies plotly.min.js locally into dashboards/assets/ for full offline use.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
import plotly

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROC_DIR = ROOT / "data" / "processed"
DASH_DIR = ROOT / "dashboards"
ASSETS_DIR = DASH_DIR / "assets"


def ensure_plotly_js() -> str:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    pkg_dir = Path(plotly.__file__).resolve().parent
    src = pkg_dir / "package_data" / "plotly.min.js"
    dst = ASSETS_DIR / "plotly.min.js"
    if src.exists():
        shutil.copy2(src, dst)
        return "assets/plotly.min.js"
    return "https://cdn.plot.ly/plotly-2.35.2.min.js"


def build_payload() -> Dict[str, Any]:
    sales = pd.read_csv(PROC_DIR / "fact_sales_clean.csv")
    targets = pd.read_csv(PROC_DIR / "fact_targets.csv")
    customers = pd.read_csv(RAW_DIR / "dim_customers.csv")
    products = pd.read_csv(RAW_DIR / "dim_products.csv")
    reps = pd.read_csv(RAW_DIR / "dim_sales_reps.csv")
    pipeline = pd.read_csv(RAW_DIR / "fact_pipeline.csv")
    price_hist = pd.read_csv(RAW_DIR / "fact_price_history.csv")
    pricing_rec = pd.read_csv(PROC_DIR / "fact_pricing_recommendations.csv")
    dq_audit = pd.read_csv(PROC_DIR / "data_quality_audit.csv")
    flagged = pd.read_csv(PROC_DIR / "flagged_transactions.csv")
    fc_metrics = pd.read_csv(PROC_DIR / "forecast_metrics.csv")
    fc_bt = pd.read_csv(PROC_DIR / "forecast_backtest.csv")
    fc_fwd = pd.read_csv(PROC_DIR / "forecast_forward_12w.csv")

    sales["order_dt"] = pd.to_datetime(sales["order_date"])
    max_dt = sales["order_dt"].max()

    # ── DASHBOARD 1: Executive Sales Performance ──
    monthly = sales.groupby(["year_month", "year", "month"], as_index=False).agg(
        revenue=("line_revenue", "sum"),
        gp=("gross_profit", "sum"),
        orders=("order_id", "nunique"),
        disc_amt=("discount_amount", "sum"),
    ).sort_values("year_month")
    t_m = targets.groupby(["year", "month"], as_index=False)["target_revenue_gbp"].sum()
    monthly = monthly.merge(t_m, on=["year", "month"], how="left")
    monthly["gm_pct"] = monthly["gp"] / monthly["revenue"]
    monthly["aov"] = monthly["revenue"] / monthly["orders"]
    monthly["mom_growth"] = monthly["revenue"].pct_change()
    monthly["yoy_growth"] = monthly["revenue"].pct_change(12)

    # Pre-aggregated breakdowns by year for instant interactive switching
    def exec_summary_for_year(yr: str) -> Dict[str, Any]:
        sub = sales if yr == "ALL" else sales[sales["year"] == int(yr)]
        tsub = targets if yr == "ALL" else targets[targets["year"] == int(yr)]
        rev = float(sub["line_revenue"].sum())
        gp = float(sub["gross_profit"].sum())
        tgt = float(tsub["target_revenue_gbp"].sum())
        orders = int(sub["order_id"].nunique())
        if yr == "2026":
            r25 = float(sales[sales["year"] == 2025]["line_revenue"].sum())
            yoy = rev / r25 - 1.0
        elif yr == "ALL":
            r25 = float(sales[sales["year"] == 2025]["line_revenue"].sum())
            r26 = float(sales[sales["year"] == 2026]["line_revenue"].sum())
            yoy = r26 / r25 - 1.0
        else:
            yoy = None

        # Latest MoM growth (excl partial Dec if comparing Nov->Dec? Show latest completed month Nov 2026 -> 2026-11)
        m_sub = monthly if yr == "ALL" else monthly[monthly["year"] == int(yr)]
        if len(m_sub) >= 2:
            # Prefer full month (Nov 2026) when Dec 2026 is partial through Dec 20
            row_idx = -2 if m_sub.iloc[-1]["year_month"] == "2026-12" and len(m_sub) >= 3 else -1
            latest_mom = float(m_sub.iloc[row_idx]["mom_growth"]) if pd.notna(m_sub.iloc[row_idx]["mom_growth"]) else 0.0
            latest_mom_lbl = str(m_sub.iloc[row_idx]["year_month"])
        else:
            latest_mom, latest_mom_lbl = 0.0, ""

        cat_agg = sub.groupby("category", as_index=False).agg(
            revenue=("line_revenue", "sum"), gp=("gross_profit", "sum"), orders=("order_id", "nunique")
        ).sort_values("revenue", ascending=True)
        cat_agg["gm_pct"] = cat_agg["gp"] / cat_agg["revenue"]

        reg_a = sub.groupby("region", as_index=False).agg(
            revenue=("line_revenue", "sum"), gp=("gross_profit", "sum"), orders=("order_id", "nunique")
        )
        reg_t = tsub.groupby("region", as_index=False)["target_revenue_gbp"].sum()
        reg_agg = reg_a.merge(reg_t, on="region", how="left").sort_values("revenue", ascending=False)
        reg_agg["attainment"] = reg_agg["revenue"] / reg_agg["target_revenue_gbp"]
        reg_agg["gm_pct"] = reg_agg["gp"] / reg_agg["revenue"]

        seg_agg = sub.groupby("customer_segment", as_index=False).agg(
            revenue=("line_revenue", "sum"), gp=("gross_profit", "sum"), orders=("order_id", "nunique")
        ).sort_values("revenue", ascending=False)
        seg_agg["gm_pct"] = seg_agg["gp"] / seg_agg["revenue"]

        return {
            "kpis": {
                "revenue": round(rev, 2),
                "gp": round(gp, 2),
                "gm_pct": round(gp / rev, 4) if rev else 0.0,
                "target": round(tgt, 2),
                "attainment": round(rev / tgt, 4) if tgt else 0.0,
                "yoy_growth": round(yoy, 4) if yoy is not None else None,
                "latest_mom": round(latest_mom, 4),
                "latest_mom_month": latest_mom_lbl,
                "orders": orders,
                "aov": round(rev / orders, 2) if orders else 0.0,
            },
            "categories": cat_agg.round(4).to_dict("records"),
            "regions": reg_agg.round(4).to_dict("records"),
            "segments": seg_agg.round(4).to_dict("records"),
            "monthly": m_sub.replace({np.nan: None}).round(4).to_dict("records"),
        }

    dash1 = {
        "ALL": exec_summary_for_year("ALL"),
        "2026": exec_summary_for_year("2026"),
        "2025": exec_summary_for_year("2025"),
    }

    # ── DASHBOARD 2: Customer Profitability ──
    cust_agg = sales.groupby("customer_id", as_index=False).agg(
        revenue=("line_revenue", "sum"),
        gp=("gross_profit", "sum"),
        orders=("order_id", "nunique"),
        avg_disc=("discount_pct", "mean"),
        first_order=("order_dt", "min"),
        last_order=("order_dt", "max"),
        n_cats=("category", "nunique"),
    )
    cust_agg = cust_agg.merge(
        customers[["customer_id", "customer_name", "customer_segment", "sub_segment", "account_tier", "region"]],
        on="customer_id",
        how="left",
    )
    cust_agg["gm_pct"] = cust_agg["gp"] / cust_agg["revenue"]
    cust_agg["days_inactive"] = (max_dt - cust_agg["last_order"]).dt.days
    span_months = np.maximum(1.0, ((cust_agg["last_order"] - cust_agg["first_order"]).dt.days + 1) / 30.44)
    cust_agg["orders_per_month"] = (cust_agg["orders"] / span_months).round(2)
    cust_agg["last_order_str"] = cust_agg["last_order"].dt.strftime("%Y-%m-%d")

    # Annual retention 2025 -> 2026
    c25 = set(sales[sales["year"] == 2025]["customer_id"].unique())
    c26 = set(sales[sales["year"] == 2026]["customer_id"].unique())
    retained = len(c25 & c26)
    annual_ret_rate = retained / len(c25) if c25 else 0.0

    # Quarterly cohort retention heatmap
    sales["cohort_q"] = sales.groupby("customer_id")["order_dt"].transform("min").dt.to_period("Q").astype(str)
    sales["order_q"] = sales["order_dt"].dt.to_period("Q").astype(str)
    all_qs = sorted(sales["order_q"].unique())
    cohort_rows = []
    cohort_z = []
    cohort_y = []
    cohort_sizes = []
    for cq in all_qs:
        cq_custs = set(sales[sales["cohort_q"] == cq]["customer_id"].unique())
        if len(cq_custs) < 3:
            continue
        cohort_y.append(f"{cq} (n={len(cq_custs)})")
        cohort_sizes.append(len(cq_custs))
        z_row = []
        for oq in all_qs:
            if oq < cq:
                z_row.append(None)
            else:
                active_n = sales[(sales["cohort_q"] == cq) & (sales["order_q"] == oq)]["customer_id"].nunique()
                z_row.append(round(active_n / len(cq_custs) * 100, 1))
        cohort_z.append(z_row)

    # Cross-sell penetration matrix (Segment x Category % of 2026 active customers buying)
    s26_cust_cat = sales[sales["year"] == 2026].groupby(["customer_id", "customer_segment", "category"])["line_revenue"].sum().reset_index()
    segs = sorted(customers["customer_segment"].unique())
    cats = sorted(products["category"].unique())
    seg_totals = sales[sales["year"] == 2026].groupby("customer_segment")["customer_id"].nunique().to_dict()
    cs_z = []
    for seg in segs:
        row_pcts = []
        denom = seg_totals.get(seg, 1)
        for cat in cats:
            buyers = s26_cust_cat[(s26_cust_cat["customer_segment"] == seg) & (s26_cust_cat["category"] == cat)]["customer_id"].nunique()
            row_pcts.append(round(buyers / denom * 100, 1))
        cs_z.append(row_pcts)

    # Cross-sell £ opportunity estimate (2026 active customers missing Catering Supplies or Frozen Foods)
    s26_all_cust = sales[sales["year"] == 2026].groupby("customer_id")["category"].apply(set)
    cat_avg_spend = sales[sales["year"] == 2026].groupby(["category", "customer_id"])["line_revenue"].sum().groupby("category").median().to_dict()
    missing_catering = int(sum("Catering Supplies" not in s for s in s26_all_cust))
    est_cross_sell_uplift = round(missing_catering * float(cat_avg_spend.get("Catering Supplies", 2200)) * 0.35, 0)
    # 35% realistic conversion on Catering Supplies median spend

    inactive_df = cust_agg[cust_agg["days_inactive"] >= 60].sort_values("revenue", ascending=False)
    low_margin_df = cust_agg[(cust_agg["revenue"] >= 50000) & (cust_agg["gm_pct"] < 0.145)].sort_values("revenue", ascending=False)

    # Purchase frequency histogram bins
    freq_vals = cust_agg["orders_per_month"].round(2).tolist()

    dash2 = {
        "kpis": {
            "active_customers_2026": int(len(c26)),
            "annual_retention_rate": round(annual_ret_rate, 4),
            "retained_from_2025": retained,
            "total_2025": len(c25),
            "low_margin_accounts": int(len(low_margin_df)),
            "inactive_60d_accounts": int(len(inactive_df)),
            "inactive_rev_at_risk": round(float(inactive_df["revenue"].sum()), 2),
            "missing_catering_count": missing_catering,
            "est_cross_sell_gp_note": est_cross_sell_uplift,
        },
        "scatter": cust_agg[
            ["customer_id", "customer_name", "customer_segment", "region", "account_tier",
             "revenue", "gp", "gm_pct", "orders", "avg_disc", "days_inactive"]
        ].round(4).to_dict("records"),
        "top_rev": cust_agg.sort_values("revenue", ascending=False).head(12)[
            ["customer_name", "customer_segment", "revenue", "gp", "gm_pct"]
        ].round(4).to_dict("records"),
        "top_gp": cust_agg.sort_values("gp", ascending=False).head(12)[
            ["customer_name", "customer_segment", "revenue", "gp", "gm_pct"]
        ].round(4).to_dict("records"),
        "low_margin_table": low_margin_df.head(15)[
            ["customer_id", "customer_name", "customer_segment", "account_tier", "revenue", "gp", "gm_pct", "avg_disc"]
        ].round(4).to_dict("records"),
        "inactive_table": inactive_df.head(15)[
            ["customer_id", "customer_name", "customer_segment", "region", "revenue", "last_order_str", "days_inactive"]
        ].round(2).to_dict("records"),
        "cohort": {"x": all_qs, "y": cohort_y, "z": cohort_z},
        "cross_sell": {"x": cats, "y": segs, "z": cs_z},
        "freq_values": freq_vals,
    }

    # ── DASHBOARD 3: Sales Pipeline ──
    open_p = pipeline[pipeline["status"] == "Open"]
    won_p = pipeline[pipeline["status"] == "Closed Won"]
    lost_p = pipeline[pipeline["status"] == "Closed Lost"]
    closed_n = len(won_p) + len(lost_p)
    stage_order = ["Lead / Qualified", "Discovery & Tasting", "Proposal & Pricing", "Negotiation & Contract"]
    st_agg = open_p.groupby("stage", as_index=False).agg(
        count=("opportunity_id", "count"),
        expected=("deal_value_gbp", "sum"),
        weighted=("weighted_value_gbp", "sum"),
        prob=("probability", "mean"),
    )
    st_agg["ord"] = st_agg["stage"].map({s: i for i, s in enumerate(stage_order)})
    st_agg = st_agg.sort_values("ord")

    seg_p = pipeline.groupby("customer_segment", as_index=False).agg(
        total=("opportunity_id", "count"),
        won=("status", lambda s: int((s == "Closed Won").sum())),
        lost=("status", lambda s: int((s == "Closed Lost").sum())),
        open_val=("deal_value_gbp", lambda s: float(s[pipeline.loc[s.index, "status"] == "Open"].sum())),
        weighted=("weighted_value_gbp", lambda s: float(s[pipeline.loc[s.index, "status"] == "Open"].sum())),
        won_val=("deal_value_gbp", lambda s: float(s[pipeline.loc[s.index, "status"] == "Closed Won"].sum())),
    )
    seg_p["win_rate"] = np.where((seg_p["won"] + seg_p["lost"]) > 0, seg_p["won"] / (seg_p["won"] + seg_p["lost"]), 0.0)

    lost_agg = lost_p.groupby("lost_reason", as_index=False).agg(
        count=("opportunity_id", "count"),
        value=("deal_value_gbp", "sum"),
    ).sort_values("value", ascending=True)

    rep_agg = pipeline.groupby(["sales_rep_name", "region"], as_index=False).agg(
        total=("opportunity_id", "count"),
        won=("status", lambda s: int((s == "Closed Won").sum())),
        lost=("status", lambda s: int((s == "Closed Lost").sum())),
        won_val=("deal_value_gbp", lambda s: float(s[pipeline.loc[s.index, "status"] == "Closed Won"].sum())),
        open_val=("deal_value_gbp", lambda s: float(s[pipeline.loc[s.index, "status"] == "Open"].sum())),
        weighted_open=("weighted_value_gbp", lambda s: float(s[pipeline.loc[s.index, "status"] == "Open"].sum())),
        avg_cycle=("sales_cycle_days", "mean"),
    )
    rep_agg = rep_agg.merge(reps[["sales_rep_name", "role", "annual_quota_gbp"]], on="sales_rep_name", how="left")
    rep_agg["win_rate"] = np.where((rep_agg["won"] + rep_agg["lost"]) > 0, rep_agg["won"] / (rep_agg["won"] + rep_agg["lost"]), 0.0)
    rep_agg = rep_agg.sort_values("won_val", ascending=False)

    dash3 = {
        "kpis": {
            "open_count": int(len(open_p)),
            "expected_rev": round(float(open_p["deal_value_gbp"].sum()), 2),
            "weighted_pipeline": round(float(open_p["weighted_value_gbp"].sum()), 2),
            "conversion_rate": round(len(won_p) / closed_n, 4) if closed_n else 0.0,
            "won_value": round(float(won_p["deal_value_gbp"].sum()), 2),
            "won_count": int(len(won_p)),
            "lost_value": round(float(lost_p["deal_value_gbp"].sum()), 2),
            "lost_count": int(len(lost_p)),
            "avg_deal_size": round(float(pipeline["deal_value_gbp"].mean()), 2),
        },
        "stages": st_agg.round(4).to_dict("records"),
        "by_segment": seg_p.round(4).to_dict("records"),
        "lost_reasons": lost_agg.round(2).to_dict("records"),
        "reps": rep_agg.round(4).to_dict("records"),
    }

    # ── DASHBOARD 4: Pricing & Margin Analysis ──
    s25 = sales[(sales["year"] == 2025) & (sales["quantity"] > 0)]
    s26 = sales[(sales["year"] == 2026) & (sales["quantity"] > 0)]
    gm25 = float(s25["gross_profit"].sum() / s25["line_revenue"].sum())
    gm26 = float(s26["gross_profit"].sum() / s26["line_revenue"].sum())

    # Honest Margin Erosion Bridge (2025 GM% -> 2026 GM% in bps via exact Shapley/sequential decomposition)
    # List-price-to-cost margin change vs discount change vs category mix change
    list_gm_25 = float((s25["list_revenue"].sum() - s25["cogs"].sum()) / s25["list_revenue"].sum())
    list_gm_26 = float((s26["list_revenue"].sum() - s26["cogs"].sum()) / s26["list_revenue"].sum())
    # Mix effect (holding 2025 category list GM constant, shifting weights to 2026 mix)
    cat25_gm = s25.groupby("category").apply(lambda d: (d["list_revenue"].sum() - d["cogs"].sum()) / d["list_revenue"].sum(), include_groups=False)
    w25 = s25.groupby("category")["list_revenue"].sum() / s25["list_revenue"].sum()
    w26 = s26.groupby("category")["list_revenue"].sum() / s26["list_revenue"].sum()
    mix_effect_bps = float(((w26 - w25) * cat25_gm).sum() * 10000)
    # Price/Cost inflation gap on list margin (excluding mix)
    cost_price_gap_bps = float((list_gm_26 - list_gm_25) * 10000 - mix_effect_bps)
    # Realised discount & price negotiation drag
    drag25 = (gm25 - list_gm_25) * 10000
    drag26 = (gm26 - list_gm_26) * 10000
    disc_drag_bps = float(drag26 - drag25)

    # Discount bucket impact
    pos_sales = sales[sales["quantity"] > 0].copy()
    bins = [-0.001, 0.0001, 0.05, 0.10, 0.15, 0.25, 1.0]
    labels = ["0%", "0.1-5%", "5.1-10%", "10.1-15%", "15.1-25%", ">25% (Exc.)"]
    pos_sales["disc_band"] = pd.cut(pos_sales["discount_pct"], bins=bins, labels=labels)
    disc_agg = pos_sales.groupby("disc_band", observed=False, as_index=False).agg(
        revenue=("line_revenue", "sum"),
        gp=("gross_profit", "sum"),
        disc_cost=("discount_amount", "sum"),
        lines=("invoice_line_id", "count"),
    )
    disc_agg["gm_pct"] = np.where(disc_agg["revenue"] > 0, disc_agg["gp"] / disc_agg["revenue"], 0.0)

    # Price increases vs cost inflation by event date (average across SKUs)
    ph_ev = price_hist[price_hist["effective_date"] > "2025-01-01"].groupby(
        ["effective_date", "event_name"], as_index=False
    ).agg(
        avg_cost_chg=("cost_change_pct", "mean"),
        avg_price_chg=("price_change_pct", "mean"),
    ).sort_values("effective_date")

    # Promo vs Baseline by category
    promo_agg = pos_sales.groupby(["category", "is_promo"], as_index=False).agg(
        revenue=("line_revenue", "sum"),
        gp=("gross_profit", "sum"),
        avg_disc=("discount_pct", "mean"),
    )
    promo_agg["gm_pct"] = promo_agg["gp"] / promo_agg["revenue"]
    promo_agg["label"] = np.where(promo_agg["is_promo"], "Promotional", "Baseline")

    dash4 = {
        "kpis": {
            "gm_2025": round(gm25, 4),
            "gm_2026": round(gm26, 4),
            "erosion_bps": round((gm26 - gm25) * 10000, 0),
            "avg_disc_2026": round(float(s26["discount_pct"].mean()), 4),
            "promo_share_2026": round(float(s26[s26["is_promo"]]["line_revenue"].sum() / s26["line_revenue"].sum()), 4),
            "total_gp_uplift_est": round(float(pricing_rec["est_annual_gp_uplift_gbp"].sum()), 0),
            "actionable_skus": int((pricing_rec["recommendation"] != "Hold / Monitor").sum()),
        },
        "waterfall": {
            "labels": ["2025 GM %", "Cost Inflation\nvs Price Pass-Through", "Category Mix\nShift", "Discount &\nNegotiation Drag", "2026 GM %"],
            "values": [
                round(gm25 * 100, 2),
                round(cost_price_gap_bps / 100, 2),
                round(mix_effect_bps / 100, 2),
                round(disc_drag_bps / 100, 2),
                round(gm26 * 100, 2),
            ],
            "measures": ["absolute", "relative", "relative", "relative", "total"],
        },
        "sku_scatter": pricing_rec[
            ["sku", "product_name", "category", "rev_26", "gm_25", "gm_26", "gm_bps_change",
             "cum_cost_inflation_pct", "cum_price_increase_pct", "recommendation", "est_annual_gp_uplift_gbp"]
        ].round(4).to_dict("records"),
        "discount_bands": disc_agg.round(4).to_dict("records"),
        "price_events": ph_ev.round(4).to_dict("records"),
        "promo_vs_base": promo_agg.round(4).to_dict("records"),
        "recommendations_top": pricing_rec[pricing_rec["recommendation"] != "Hold / Monitor"].head(16)[
            ["sku", "product_name", "category", "rev_26", "gm_25", "gm_26", "gm_bps_change",
             "cum_cost_inflation_pct", "cum_price_increase_pct", "recommendation", "est_annual_gp_uplift_gbp"]
        ].round(4).to_dict("records"),
    }

    # ── TAB 5: Forecasting ──
    weekly_hist = sales.groupby("week_start", as_index=False).agg(
        revenue=("line_revenue", "sum"),
        days=("order_date", "nunique"),
    )
    weekly_hist = weekly_hist[weekly_hist["days"] >= 5].sort_values("week_start")
    dash5 = {
        "metrics": fc_metrics.to_dict("records"),
        "hist": weekly_hist[["week_start", "revenue"]].round(2).to_dict("records"),
        "backtest": fc_bt.round(2).to_dict("records"),
        "forward": fc_fwd.round(2).to_dict("records"),
    }

    # ── TAB 6: Data Quality & ETL Audit ──
    anom_counts = []
    for _, rw in dq_audit[dq_audit["step"] == "6. Anomaly Detection"].iterrows():
        anom_counts.append({"metric": rw["metric"], "count": int(rw["count"])})
    dash6 = {
        "audit_rows": dq_audit.to_dict("records"),
        "anomaly_counts": anom_counts,
        "flagged_sample": flagged.head(20)[
            ["invoice_line_id", "order_date", "customer_id", "region", "sku",
             "quantity", "discount_pct", "line_revenue", "gross_margin_pct", "anomaly_reasons"]
        ].round(4).to_dict("records"),
    }

    return {
        "meta": {
            "company": "Thames & Shire Wholesale Ltd",
            "date_min": sales["order_date"].min(),
            "date_max": sales["order_date"].max(),
            "rows_clean": len(sales),
            "skus": len(products),
            "customers": len(customers),
        },
        "d1": dash1,
        "d2": dash2,
        "d3": dash3,
        "d4": dash4,
        "d5": dash5,
        "d6": dash6,
    }


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Thames &amp; Shire Wholesale — Commercial Analytics Suite</title>
<script src="__PLOTLY_SRC__"></script>
<style>
  :root {
    --navy: #0f2942;
    --navy-light: #1e4976;
    --accent: #0284c7;
    --emerald: #059669;
    --amber: #d97706;
    --red: #dc2626;
    --bg: #f1f5f9;
    --card: #ffffff;
    --border: #e2e8f0;
    --text: #0f172a;
    --muted: #64748b;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
  }
  header {
    background: linear-gradient(135deg, #0f2942 0%, #1b436b 100%);
    color: #fff;
    padding: 18px 28px 0;
    box-shadow: 0 2px 10px rgba(15,41,66,0.2);
  }
  .header-top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-bottom: 14px;
  }
  .brand h1 { margin: 0; font-size: 20px; font-weight: 700; letter-spacing: -0.01em; }
  .brand p { margin: 3px 0 0; font-size: 12.5px; color: #cbd5e1; }
  .badge-synth {
    background: #fef3c7;
    color: #92400e;
    border: 1px solid #f59e0b;
    padding: 5px 11px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.02em;
    white-space: nowrap;
  }
  nav.tabs {
    display: flex;
    gap: 4px;
    overflow-x: auto;
    padding-bottom: 0;
  }
  nav.tabs button {
    background: transparent;
    color: #cbd5e1;
    border: none;
    border-bottom: 3px solid transparent;
    padding: 10px 16px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
    transition: all 0.15s ease;
  }
  nav.tabs button:hover { color: #fff; background: rgba(255,255,255,0.06); }
  nav.tabs button.active {
    color: #fff;
    border-bottom-color: #38bdf8;
    background: rgba(255,255,255,0.10);
    border-radius: 6px 6px 0 0;
  }
  main { max-width: 1440px; margin: 0 auto; padding: 20px 24px 40px; }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }
  .toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 16px;
  }
  .toolbar h2 { margin: 0; font-size: 17px; color: var(--navy); }
  .filter-group { display: flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--muted); }
  .pill-btn {
    border: 1px solid var(--border);
    background: #fff;
    color: var(--text);
    padding: 5px 12px;
    border-radius: 6px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }
  .pill-btn.active { background: var(--navy); color: #fff; border-color: var(--navy); }
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    gap: 12px;
    margin-bottom: 16px;
  }
  .kpi-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-left: 4px solid var(--accent);
    border-radius: 8px;
    padding: 13px 15px;
    box-shadow: 0 1px 2px rgba(0,0,0,0.03);
  }
  .kpi-card.green { border-left-color: var(--emerald); }
  .kpi-card.amber { border-left-color: var(--amber); }
  .kpi-card.red { border-left-color: var(--red); }
  .kpi-label { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }
  .kpi-val { font-size: 22px; font-weight: 700; color: var(--navy); margin-top: 4px; }
  .kpi-sub { font-size: 11.5px; color: var(--muted); margin-top: 3px; }
  .grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-bottom: 16px; }
  .grid-3 { display: grid; grid-template-columns: 1.4fr 1fr; gap: 16px; margin-bottom: 16px; }
  .card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    margin-bottom: 16px;
  }
  .grid-2 .card, .grid-3 .card { margin-bottom: 0; }
  .card h3 { margin: 0 0 8px; font-size: 14px; font-weight: 700; color: var(--navy); }
  .card p.desc { margin: -4px 0 10px; font-size: 11.5px; color: var(--muted); }
  .plot-box { width: 100%; height: 320px; }
  .plot-box.tall { height: 360px; }
  .table-wrap { overflow-x: auto; max-height: 360px; overflow-y: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  thead th {
    position: sticky; top: 0; background: #0f2942; color: #fff;
    padding: 8px 10px; text-align: left; font-weight: 600; white-space: nowrap;
  }
  thead th.num, tbody td.num { text-align: right; }
  tbody td { padding: 7px 10px; border-bottom: 1px solid #e2e8f0; white-space: nowrap; }
  tbody tr:nth-child(even) { background: #f8fafc; }
  .tag {
    display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 10.5px; font-weight: 700;
  }
  .tag-red { background: #fee2e2; color: #991b1b; }
  .tag-amber { background: #fef3c7; color: #92400e; }
  .tag-green { background: #dcfce7; color: #166534; }
  .tag-blue { background: #e0f2fe; color: #075985; }
  footer {
    text-align: center; font-size: 11.5px; color: var(--muted);
    padding: 16px; border-top: 1px solid var(--border); background: #fff;
  }
  @media (max-width: 980px) {
    .grid-2, .grid-3 { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>
<header>
  <div class="header-top">
    <div class="brand">
      <h1>Thames &amp; Shire Wholesale Ltd — Commercial Performance Analytics</h1>
      <p>Independent Portfolio Project · Booker-Style UK Food &amp; Drinks Wholesale · 2025-01-01 to 2026-12-20 (31,960 validated lines)</p>
    </div>
    <span class="badge-synth">⚠ SYNTHETIC DATA — PORTFOLIO PROJECT</span>
  </div>
  <nav class="tabs">
    <button class="active" data-tab="tab1">1. Executive Sales</button>
    <button data-tab="tab2">2. Customer Profitability</button>
    <button data-tab="tab3">3. Sales Pipeline</button>
    <button data-tab="tab4">4. Pricing &amp; Margin</button>
    <button data-tab="tab5">5. Forecasting</button>
    <button data-tab="tab6">6. Data Quality &amp; ETL</button>
  </nav>
</header>

<main>
  <!-- TAB 1 -->
  <section id="tab1" class="tab-panel active">
    <div class="toolbar">
      <h2>Dashboard 1 — Executive Sales Performance</h2>
      <div class="filter-group">
        <span>Period:</span>
        <button class="pill-btn active" data-yr="2026">2026 YTD</button>
        <button class="pill-btn" data-yr="2025">2025 FY</button>
        <button class="pill-btn" data-yr="ALL">2025–2026 All</button>
      </div>
    </div>
    <div id="d1-kpis" class="kpi-grid"></div>
    <div class="grid-3">
      <div class="card">
        <h3>Monthly Revenue vs Target &amp; Gross Margin %</h3>
        <p class="desc">Note: Dec 2026 reflects partial month-to-date through 20 Dec 2026.</p>
        <div id="d1-monthly" class="plot-box tall"></div>
      </div>
      <div class="card">
        <h3>Regional Sales vs Target</h3>
        <p class="desc">Labels show target attainment % by UK depot region.</p>
        <div id="d1-region" class="plot-box tall"></div>
      </div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h3>Top-Performing Categories (Revenue &amp; GM %)</h3>
        <div id="d1-cat" class="plot-box"></div>
      </div>
      <div class="card">
        <h3>Customer Segment Mix</h3>
        <div id="d1-seg" class="plot-box"></div>
      </div>
    </div>
    <div class="card">
      <h3>Month-on-Month &amp; Year-on-Year Growth (%)</h3>
      <div id="d1-growth" class="plot-box"></div>
    </div>
  </section>

  <!-- TAB 2 -->
  <section id="tab2" class="tab-panel">
    <div class="toolbar"><h2>Dashboard 2 — Customer Profitability, Retention &amp; Cross-Sell</h2></div>
    <div id="d2-kpis" class="kpi-grid"></div>
    <div class="grid-2">
      <div class="card">
        <h3>Revenue vs Gross Margin % (Account Portfolio)</h3>
        <p class="desc">Bottom-right quadrant flags high-revenue, low-margin accounts ("margin drainers").</p>
        <div id="d2-scatter" class="plot-box tall"></div>
      </div>
      <div class="card">
        <h3>Top 12 Customers by Gross Profit (£)</h3>
        <div id="d2-top-gp" class="plot-box tall"></div>
      </div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h3>Quarterly Cohort Retention Heatmap (%)</h3>
        <p class="desc">% of cohort customers still placing orders in subsequent quarters.</p>
        <div id="d2-cohort" class="plot-box"></div>
      </div>
      <div class="card">
        <h3>Cross-Sell Penetration Matrix (Segment × Category %)</h3>
        <p class="desc">% of 2026 active accounts buying each category — highlights Catering Supplies whitespace.</p>
        <div id="d2-crosssell" class="plot-box"></div>
      </div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h3>Purchase Frequency Distribution (Orders / Month)</h3>
        <div id="d2-freq" class="plot-box"></div>
      </div>
      <div class="card">
        <h3>Top 12 Highest Revenue Customers</h3>
        <div id="d2-top-rev" class="plot-box"></div>
      </div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h3>Low-Margin High-Revenue Watchlist (&lt;14.5% GM, ≥£50k Rev)</h3>
        <div class="table-wrap"><table id="d2-low-tbl"></table></div>
      </div>
      <div class="card">
        <h3>Inactive / At-Risk Customers (60+ Days Since Last Order)</h3>
        <div class="table-wrap"><table id="d2-inact-tbl"></table></div>
      </div>
    </div>
  </section>

  <!-- TAB 3 -->
  <section id="tab3" class="tab-panel">
    <div class="toolbar"><h2>Dashboard 3 — B2B Sales Pipeline &amp; Rep Performance</h2></div>
    <div id="d3-kpis" class="kpi-grid"></div>
    <div class="grid-2">
      <div class="card">
        <h3>Open Pipeline by Stage (Expected vs Weighted £)</h3>
        <div id="d3-stage" class="plot-box"></div>
      </div>
      <div class="card">
        <h3>Lost Opportunities by Reason (£ Value)</h3>
        <div id="d3-lost" class="plot-box"></div>
      </div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h3>Conversion Rate &amp; Won Value by Customer Segment</h3>
        <div id="d3-seg" class="plot-box"></div>
      </div>
      <div class="card">
        <h3>Sales Rep: Closed Won vs Weighted Open Pipeline</h3>
        <div id="d3-rep-chart" class="plot-box"></div>
      </div>
    </div>
    <div class="card">
      <h3>Sales Representative Performance Leaderboard</h3>
      <div class="table-wrap"><table id="d3-rep-tbl"></table></div>
    </div>
  </section>

  <!-- TAB 4 -->
  <section id="tab4" class="tab-panel">
    <div class="toolbar"><h2>Dashboard 4 — Pricing, Promotions &amp; Margin Erosion</h2></div>
    <div id="d4-kpis" class="kpi-grid"></div>
    <div class="grid-2">
      <div class="card">
        <h3>YoY Gross Margin Erosion Bridge (2025 → 2026)</h3>
        <p class="desc">Decomposes -182 bps margin shift into Cost/Price pass-through, Mix, and Discount drag.</p>
        <div id="d4-waterfall" class="plot-box tall"></div>
      </div>
      <div class="card">
        <h3>Product-Level Margin Map (2026 Revenue vs GM %)</h3>
        <div id="d4-sku-scatter" class="plot-box tall"></div>
      </div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h3>Discount Band Impact on Gross Margin %</h3>
        <div id="d4-disc" class="plot-box"></div>
      </div>
      <div class="card">
        <h3>Supplier Cost Inflation vs List Price Increases</h3>
        <div id="d4-events" class="plot-box"></div>
      </div>
    </div>
    <div class="card">
      <h3>Promotional vs Baseline Gross Margin by Category</h3>
      <div id="d4-promo" class="plot-box"></div>
    </div>
    <div class="card">
      <h3>Top Priority Pricing Recommendations (Ranked by Est. Annual GP Uplift)</h3>
      <div class="table-wrap"><table id="d4-rec-tbl"></table></div>
    </div>
  </section>

  <!-- TAB 5 -->
  <section id="tab5" class="tab-panel">
    <div class="toolbar"><h2>Bonus — Weekly Sales Forecasting &amp; Backtest Evaluation</h2></div>
    <div id="d5-kpis" class="kpi-grid"></div>
    <div class="card">
      <h3>Weekly Revenue: Actuals, 12-Week Backtest &amp; 12-Week Forward Forecast</h3>
      <p class="desc">Shaded bands display 80% and 95% prediction intervals based on empirical residual/RMSE variance.</p>
      <div id="d5-forecast" class="plot-box tall"></div>
    </div>
    <div class="card">
      <h3>Model Evaluation Comparison (Held-Out 12-Week Backtest)</h3>
      <div class="table-wrap"><table id="d5-metrics-tbl"></table></div>
    </div>
  </section>

  <!-- TAB 6 -->
  <section id="tab6" class="tab-panel">
    <div class="toolbar"><h2>Automated Python ETL — Data Quality Audit &amp; Anomaly Detection</h2></div>
    <div id="d6-kpis" class="kpi-grid"></div>
    <div class="grid-2">
      <div class="card">
        <h3>Flagged Transaction Types (Multi-Rule Anomaly Detection)</h3>
        <div id="d6-anom" class="plot-box"></div>
      </div>
      <div class="card">
        <h3>ETL Pipeline Audit Trail</h3>
        <div class="table-wrap"><table id="d6-audit-tbl"></table></div>
      </div>
    </div>
    <div class="card">
      <h3>Sample Flagged Unusual Transactions (Top 20 by |Revenue|)</h3>
      <div class="table-wrap"><table id="d6-flag-tbl"></table></div>
    </div>
  </section>
</main>

<footer>
  Thames &amp; Shire Wholesale Ltd — Independent Portfolio Project · Python, Pandas, SQL, Tableau, Excel &amp; Power Query ·
  All sales, costs, margins, targets, pricing history, and pipeline figures are <strong>100% SYNTHETIC</strong>.
</footer>

<script>
const DATA = __PAYLOAD_JSON__;
const C = { navy:"#0f2942", blue:"#0284c7", sky:"#38bdf8", green:"#059669", amber:"#d97706", red:"#dc2626", purple:"#7c3aed", slate:"#64748b" };
const BASE_LAYOUT = {
  font: { family: "-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif", size: 11.5, color: "#1e293b" },
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(0,0,0,0)",
  margin: { t: 24, r: 24, b: 44, l: 56 },
  hovermode: "closest",
};
const CFG = { responsive: true, displayModeBar: false };

const fmtGBP = v => "£" + Math.round(v).toLocaleString("en-GB");
const fmtGBPK = v => Math.abs(v) >= 1e6 ? "£" + (v/1e6).toFixed(2) + "M" : "£" + (v/1e3).toFixed(0) + "k";
const fmtPct = v => (v == null ? "—" : (v * 100).toFixed(1) + "%");

function kpiCard(label, val, sub, tone="") {
  return `<div class="kpi-card ${tone}"><div class="kpi-label">${label}</div><div class="kpi-val">${val}</div><div class="kpi-sub">${sub}</div></div>`;
}

// ── Tab switching ──
document.querySelectorAll("nav.tabs button").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("nav.tabs button").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    const target = document.getElementById(btn.dataset.tab);
    target.classList.add("active");
    setTimeout(() => {
      target.querySelectorAll(".plot-box").forEach(el => {
        if (el.data) Plotly.Plots.resize(el);
      });
    }, 50);
  });
});

// ── DASHBOARD 1 ──
function renderD1(yr) {
  const d = DATA.d1[yr];
  const k = d.kpis;
  const attTone = k.attainment >= 1 ? "green" : (k.attainment >= 0.96 ? "amber" : "red");
  document.getElementById("d1-kpis").innerHTML = [
    kpiCard("Total Revenue", fmtGBPK(k.revenue), fmtGBP(k.revenue)),
    kpiCard("Gross Profit", fmtGBPK(k.gp), fmtGBP(k.gp), "green"),
    kpiCard("Gross Margin %", fmtPct(k.gm_pct), yr === "2026" ? "Target: 18.2%" : (yr === "2025" ? "Target: 17.8%" : "Blended 2-yr GM"), k.gm_pct >= 0.17 ? "green" : "amber"),
    kpiCard("Target Attainment", fmtPct(k.attainment), `vs ${fmtGBPK(k.target)} target`, attTone),
    kpiCard("YoY Growth", k.yoy_growth == null ? "N/A" : ((k.yoy_growth>=0?"+":"") + fmtPct(k.yoy_growth)), yr === "2025" ? "Base year" : "2026 vs 2025", k.yoy_growth != null ? "green" : ""),
    kpiCard("Latest MoM Growth", (k.latest_mom>=0?"+":"") + fmtPct(k.latest_mom), k.latest_mom_month),
    kpiCard("Avg Order Value", fmtGBP(k.aov), `${k.orders.toLocaleString("en-GB")} unique orders`),
  ].join("");

  const ms = d.monthly;
  Plotly.newPlot("d1-monthly", [
    { x: ms.map(r=>r.year_month), y: ms.map(r=>r.revenue), name: "Actual Revenue", type: "bar", marker: { color: C.navy } },
    { x: ms.map(r=>r.year_month), y: ms.map(r=>r.target_revenue_gbp), name: "Target", type: "scatter", mode: "lines+markers", line: { color: C.amber, width: 2.5, dash: "dash" } },
    { x: ms.map(r=>r.year_month), y: ms.map(r=>r.gm_pct*100), name: "Gross Margin %", type: "scatter", mode: "lines+markers", yaxis: "y2", line: { color: C.green, width: 2.5 } },
  ], {
    ...BASE_LAYOUT,
    legend: { orientation: "h", y: 1.12 },
    yaxis: { title: "Revenue (£)", tickprefix: "£" },
    yaxis2: { title: "GM %", overlaying: "y", side: "right", ticksuffix: "%", range: [8, 24] },
    margin: { t: 36, r: 54, b: 48, l: 64 },
  }, CFG);

  const regs = d.regions;
  Plotly.newPlot("d1-region", [
    { x: regs.map(r=>r.region.replace("North East & Yorkshire","NE & Yorks").replace("London & South East","London & SE").replace("Scotland & Wales","Scot & Wales")), y: regs.map(r=>r.revenue), name: "Actual", type: "bar", marker: { color: regs.map(r=> r.attainment>=1 ? C.green : (r.attainment>=0.96 ? C.blue : C.red)) }, text: regs.map(r=>fmtPct(r.attainment)), textposition: "outside" },
    { x: regs.map(r=>r.region.replace("North East & Yorkshire","NE & Yorks").replace("London & South East","London & SE").replace("Scotland & Wales","Scot & Wales")), y: regs.map(r=>r.target_revenue_gbp), name: "Target", type: "scatter", mode: "markers", marker: { color: C.navy, size: 10, symbol: "line-ew-open", line: { width: 3, color: C.navy } } },
  ], {
    ...BASE_LAYOUT,
    legend: { orientation: "h", y: 1.12 },
    yaxis: { title: "Revenue (£)", tickprefix: "£" },
    margin: { t: 36, r: 20, b: 56, l: 64 },
  }, CFG);

  const cats = d.categories;
  Plotly.newPlot("d1-cat", [
    { y: cats.map(r=>r.category), x: cats.map(r=>r.revenue), type: "bar", orientation: "h", name: "Revenue", marker: { color: C.blue }, text: cats.map(r=>`${fmtGBPK(r.revenue)} | GM ${fmtPct(r.gm_pct)}`), textposition: "outside" }
  ], {
    ...BASE_LAYOUT,
    margin: { t: 18, r: 118, b: 40, l: 160 },
    xaxis: { tickprefix: "£", title: "Revenue (£)" },
  }, CFG);

  const segs = d.segments;
  Plotly.newPlot("d1-seg", [{
    labels: segs.map(r=>r.customer_segment), values: segs.map(r=>r.revenue), type: "pie", hole: 0.48,
    marker: { colors: [C.navy, C.blue, C.green, C.amber] },
    textinfo: "label+percent", hovertemplate: "%{label}<br>£%{value:,.0f} (%{percent})<extra></extra>",
  }], { ...BASE_LAYOUT, margin: { t: 16, r: 16, b: 16, l: 16 }, showlegend: false }, CFG);

  const allMs = DATA.d1["ALL"].monthly;
  Plotly.newPlot("d1-growth", [
    { x: allMs.map(r=>r.year_month), y: allMs.map(r=>r.mom_growth==null?null:+(r.mom_growth*100).toFixed(1)), name: "MoM Growth %", type: "bar", marker: { color: C.sky } },
    { x: allMs.map(r=>r.year_month), y: allMs.map(r=>r.yoy_growth==null?null:+(r.yoy_growth*100).toFixed(1)), name: "YoY Growth %", type: "scatter", mode: "lines+markers", line: { color: C.navy, width: 2.5 } },
  ], {
    ...BASE_LAYOUT,
    legend: { orientation: "h", y: 1.12 },
    yaxis: { title: "Growth %", ticksuffix: "%" },
    margin: { t: 32, r: 24, b: 46, l: 56 },
  }, CFG);
}

document.querySelectorAll("[data-yr]").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-yr]").forEach(b=>b.classList.remove("active"));
    btn.classList.add("active");
    renderD1(btn.dataset.yr);
  });
});
renderD1("2026");

// ── DASHBOARD 2 ──
(function() {
  const d = DATA.d2, k = d.kpis;
  document.getElementById("d2-kpis").innerHTML = [
    kpiCard("Active Accounts (2026)", k.active_customers_2026, "180 total synthetic accounts"),
    kpiCard("Annual Retention", fmtPct(k.annual_retention_rate), `${k.retained_from_2025} of ${k.total_2025} retained YoY`, "green"),
    kpiCard("Low-Margin Watchlist", k.low_margin_accounts, "≥£50k rev & <14.5% GM", "amber"),
    kpiCard("Inactive 60d+ Accounts", k.inactive_60d_accounts, `${fmtGBPK(k.inactive_rev_at_risk)} historical rev`, "red"),
    kpiCard("No Catering Supplies", k.missing_catering_count, "Active 2026 whitespace opps", "green"),
    kpiCard("Cross-Sell Uplift Est.", fmtGBPK(k.est_cross_sell_gp_note), "35% Catering conversion", "green"),
  ].join("");

  const segColors = { "Restaurants": C.blue, "Hotels": C.purple, "Pubs & Bars": C.amber, "Retail Stores": C.green };
  const traces = Object.keys(segColors).map(seg => {
    const pts = d.scatter.filter(r => r.customer_segment === seg);
    return {
      x: pts.map(r=>r.revenue), y: pts.map(r=>r.gm_pct*100),
      text: pts.map(r=>`${r.customer_name}<br>Rev: ${fmtGBP(r.revenue)} | GM: ${fmtPct(r.gm_pct)}<br>Disc: ${fmtPct(r.avg_disc)} | Orders: ${r.orders}`),
      hoverinfo: "text", name: seg, mode: "markers", type: "scatter",
      marker: { size: pts.map(r=>Math.max(7, Math.min(20, r.orders*0.18))), color: segColors[seg], opacity: 0.78, line: { width: 1, color: "#fff" } },
    };
  });
  Plotly.newPlot("d2-scatter", traces, {
    ...BASE_LAYOUT,
    legend: { orientation: "h", y: 1.1 },
    xaxis: { title: "Total Revenue (£)", tickprefix: "£" },
    yaxis: { title: "Gross Margin %", ticksuffix: "%" },
    shapes: [{ type: "line", x0: 0, x1: 1, xref: "paper", y0: 14.5, y1: 14.5, line: { color: C.red, width: 1.5, dash: "dash" } }],
    margin: { t: 32, r: 20, b: 46, l: 56 },
  }, CFG);

  const tg = [...d.top_gp].reverse();
  Plotly.newPlot("d2-top-gp", [{
    y: tg.map(r=>r.customer_name.slice(0,26)), x: tg.map(r=>r.gp), type: "bar", orientation: "h",
    marker: { color: C.green }, text: tg.map(r=>`${fmtGBPK(r.gp)} (${fmtPct(r.gm_pct)})`), textposition: "outside",
  }], { ...BASE_LAYOUT, margin: { t: 16, r: 95, b: 40, l: 175 }, xaxis: { tickprefix: "£", title: "Gross Profit (£)" } }, CFG);

  const tr = [...d.top_rev].reverse();
  Plotly.newPlot("d2-top-rev", [{
    y: tr.map(r=>r.customer_name.slice(0,26)), x: tr.map(r=>r.revenue), type: "bar", orientation: "h",
    marker: { color: C.navy }, text: tr.map(r=>`${fmtGBPK(r.revenue)} (${fmtPct(r.gm_pct)})`), textposition: "outside",
  }], { ...BASE_LAYOUT, margin: { t: 16, r: 95, b: 40, l: 175 }, xaxis: { tickprefix: "£", title: "Total Revenue (£)" } }, CFG);

  Plotly.newPlot("d2-cohort", [{
    z: d.cohort.z, x: d.cohort.x, y: d.cohort.y, type: "heatmap",
    colorscale: [[0,"#fee2e2"],[0.5,"#fef3c7"],[0.8,"#bbf7d0"],[1,"#059669"]],
    text: d.cohort.z.map(row=>row.map(v=>v==null?"":v+"%")), texttemplate: "%{text}",
    showscale: true, zmin: 0, zmax: 100,
  }], { ...BASE_LAYOUT, margin: { t: 18, r: 16, b: 46, l: 105 }, yaxis: { autorange: "reversed" } }, CFG);

  Plotly.newPlot("d2-crosssell", [{
    z: d.cross_sell.z, x: d.cross_sell.x.map(s=>s.replace("Beers, Wines & Spirits","BWS").replace("Soft Drinks & Mixers","Soft Drinks").replace("Fresh Meat & Poultry","Meat & Poultry").replace("Ambient & Dry Goods","Ambient")),
    y: d.cross_sell.y, type: "heatmap",
    colorscale: [[0,"#fef2f2"],[0.5,"#fde68a"],[1,"#0284c7"]],
    text: d.cross_sell.z.map(row=>row.map(v=>v+"%")), texttemplate: "%{text}",
    showscale: true, zmin: 0, zmax: 100,
  }], { ...BASE_LAYOUT, margin: { t: 18, r: 16, b: 60, l: 100 } }, CFG);

  Plotly.newPlot("d2-freq", [{
    x: d.freq_values, type: "histogram", nbinsx: 20, marker: { color: C.blue, line: { color: "#fff", width: 1 } }
  }], { ...BASE_LAYOUT, xaxis: { title: "Avg Orders / Month" }, yaxis: { title: "Customers" } }, CFG);

  document.getElementById("d2-low-tbl").innerHTML =
    `<thead><tr><th>Customer</th><th>Segment</th><th class="num">Revenue</th><th class="num">GP</th><th class="num">GM %</th><th class="num">Avg Disc</th></tr></thead><tbody>` +
    d.low_margin_table.map(r=>`<tr><td>${r.customer_name}</td><td>${r.customer_segment}</td><td class="num">${fmtGBP(r.revenue)}</td><td class="num">${fmtGBP(r.gp)}</td><td class="num"><span class="tag tag-red">${fmtPct(r.gm_pct)}</span></td><td class="num">${fmtPct(r.avg_disc)}</td></tr>`).join("") +
    `</tbody>`;

  document.getElementById("d2-inact-tbl").innerHTML =
    `<thead><tr><th>Customer</th><th>Segment</th><th>Region</th><th class="num">Hist. Rev</th><th>Last Order</th><th class="num">Days Idle</th></tr></thead><tbody>` +
    d.inactive_table.map(r=>`<tr><td>${r.customer_name}</td><td>${r.customer_segment}</td><td>${r.region}</td><td class="num">${fmtGBP(r.revenue)}</td><td>${r.last_order_str}</td><td class="num"><span class="tag ${r.days_inactive>=90?'tag-red':'tag-amber'}">${r.days_inactive}d</span></td></tr>`).join("") +
    `</tbody>`;
})();

// ── DASHBOARD 3 ──
(function() {
  const d = DATA.d3, k = d.kpis;
  document.getElementById("d3-kpis").innerHTML = [
    kpiCard("Open Opportunities", k.open_count, "Active new business deals"),
    kpiCard("Expected Pipeline", fmtGBPK(k.expected_rev), "Unweighted open value"),
    kpiCard("Weighted Pipeline", fmtGBPK(k.weighted_pipeline), "Probability-adjusted", "green"),
    kpiCard("Win Conversion Rate", fmtPct(k.conversion_rate), `${k.won_count} won vs ${k.lost_count} lost`, "green"),
    kpiCard("Closed Won Value", fmtGBPK(k.won_value), `Avg deal: ${fmtGBPK(k.avg_deal_size)}`),
    kpiCard("Closed Lost Value", fmtGBPK(k.lost_value), `${k.lost_count} lost deals`, "red"),
  ].join("");

  Plotly.newPlot("d3-stage", [
    { x: d.stages.map(r=>r.stage), y: d.stages.map(r=>r.expected), name: "Expected Value (£)", type: "bar", marker: { color: C.navy } },
    { x: d.stages.map(r=>r.stage), y: d.stages.map(r=>r.weighted), name: "Weighted Value (£)", type: "bar", marker: { color: C.sky } },
  ], { ...BASE_LAYOUT, barmode: "group", legend: { orientation: "h", y: 1.12 }, yaxis: { tickprefix: "£" } }, CFG);

  Plotly.newPlot("d3-lost", [{
    y: d.lost_reasons.map(r=>r.lost_reason), x: d.lost_reasons.map(r=>r.value), type: "bar", orientation: "h",
    marker: { color: C.red }, text: d.lost_reasons.map(r=>`${fmtGBPK(r.value)} (${r.count})`), textposition: "outside",
  }], { ...BASE_LAYOUT, margin: { t: 18, r: 95, b: 40, l: 195 }, xaxis: { tickprefix: "£" } }, CFG);

  Plotly.newPlot("d3-seg", [
    { x: d.by_segment.map(r=>r.customer_segment), y: d.by_segment.map(r=>r.won_val), name: "Won Value", type: "bar", marker: { color: C.green } },
    { x: d.by_segment.map(r=>r.customer_segment), y: d.by_segment.map(r=>r.win_rate*100), name: "Win Rate %", type: "scatter", mode: "lines+markers", yaxis: "y2", line: { color: C.navy, width: 2.5 } },
  ], { ...BASE_LAYOUT, legend: { orientation: "h", y: 1.12 }, yaxis: { tickprefix: "£" }, yaxis2: { overlaying: "y", side: "right", ticksuffix: "%", range: [0, 80] }, margin: { t: 32, r: 48, b: 42, l: 64 } }, CFG);

  Plotly.newPlot("d3-rep-chart", [
    { x: d.reps.map(r=>r.sales_rep_name.split(" ")[0]), y: d.reps.map(r=>r.won_val), name: "Closed Won", type: "bar", marker: { color: C.navy } },
    { x: d.reps.map(r=>r.sales_rep_name.split(" ")[0]), y: d.reps.map(r=>r.weighted_open), name: "Weighted Open", type: "bar", marker: { color: C.blue } },
  ], { ...BASE_LAYOUT, barmode: "stack", legend: { orientation: "h", y: 1.12 }, yaxis: { tickprefix: "£" } }, CFG);

  document.getElementById("d3-rep-tbl").innerHTML =
    `<thead><tr><th>Sales Rep</th><th>Region</th><th>Role</th><th class="num">Opps</th><th class="num">Won</th><th class="num">Lost</th><th class="num">Win Rate</th><th class="num">Won Value</th><th class="num">Weighted Open</th><th class="num">Avg Cycle</th></tr></thead><tbody>` +
    d.reps.map(r=>`<tr><td><strong>${r.sales_rep_name}</strong></td><td>${r.region}</td><td>${r.role}</td><td class="num">${r.total}</td><td class="num">${r.won}</td><td class="num">${r.lost}</td><td class="num"><span class="tag ${r.win_rate>=0.45?'tag-green':(r.win_rate>=0.35?'tag-amber':'tag-red')}">${fmtPct(r.win_rate)}</span></td><td class="num">${fmtGBP(r.won_val)}</td><td class="num">${fmtGBP(r.weighted_open)}</td><td class="num">${r.avg_cycle.toFixed(0)}d</td></tr>`).join("") +
    `</tbody>`;
})();

// ── DASHBOARD 4 ──
(function() {
  const d = DATA.d4, k = d.kpis;
  document.getElementById("d4-kpis").innerHTML = [
    kpiCard("2025 Gross Margin", fmtPct(k.gm_2025), "Baseline period"),
    kpiCard("2026 Gross Margin", fmtPct(k.gm_2026), `${k.erosion_bps} bps YoY shift`, "red"),
    kpiCard("Avg Discount (2026)", fmtPct(k.avg_disc_2026), "Contract + promo combined", "amber"),
    kpiCard("Promo Revenue Share", fmtPct(k.promo_share_2026), "2026 net sales on promo"),
    kpiCard("Actionable SKUs", k.actionable_skus, "Out of 80 active SKUs", "amber"),
    kpiCard("Est. Annual GP Uplift", fmtGBPK(k.total_gp_uplift_est), "If recs executed", "green"),
  ].join("");

  Plotly.newPlot("d4-waterfall", [{
    type: "waterfall", orientation: "v",
    measure: d.waterfall.measures,
    x: d.waterfall.labels,
    y: d.waterfall.values,
    text: d.waterfall.values.map((v,i)=> i===0||i===4 ? v.toFixed(2)+"%" : (v>=0?"+":"")+v.toFixed(2)+" pp"),
    textposition: "outside",
    connector: { line: { color: "#94a3b8" } },
    increasing: { marker: { color: C.green } },
    decreasing: { marker: { color: C.red } },
    totals: { marker: { color: C.navy } },
  }], { ...BASE_LAYOUT, yaxis: { title: "Gross Margin %", ticksuffix: "%", range: [12, 20.5] }, margin: { t: 28, r: 20, b: 64, l: 56 } }, CFG);

  const catCol = { "Ambient & Dry Goods": C.blue, "Chilled & Dairy": C.red, "Fresh Meat & Poultry": C.amber, "Beers, Wines & Spirits": C.navy, "Soft Drinks & Mixers": C.sky, "Frozen Foods": C.purple, "Catering Supplies": C.green };
  const sTraces = Object.keys(catCol).map(cat => {
    const pts = d.sku_scatter.filter(r=>r.category===cat);
    return {
      x: pts.map(r=>r.rev_26), y: pts.map(r=>r.gm_26*100), name: cat, mode: "markers", type: "scatter",
      text: pts.map(r=>`${r.sku} — ${r.product_name}<br>Rev: ${fmtGBP(r.rev_26)} | 2026 GM: ${fmtPct(r.gm_26)}<br>Δ YoY: ${r.gm_bps_change} bps | ${r.recommendation}`),
      hoverinfo: "text",
      marker: { size: 10, color: catCol[cat], opacity: 0.85, line: { color: "#fff", width: 1 } },
    };
  });
  Plotly.newPlot("d4-sku-scatter", sTraces, { ...BASE_LAYOUT, legend: { orientation: "h", y: 1.16, font: { size: 10 } }, xaxis: { title: "2026 Revenue (£)", tickprefix: "£" }, yaxis: { title: "2026 GM %", ticksuffix: "%" }, margin: { t: 48, r: 20, b: 46, l: 56 } }, CFG);

  Plotly.newPlot("d4-disc", [
    { x: d.discount_bands.map(r=>r.disc_band), y: d.discount_bands.map(r=>r.revenue), name: "Net Revenue", type: "bar", marker: { color: C.blue } },
    { x: d.discount_bands.map(r=>r.disc_band), y: d.discount_bands.map(r=>r.gm_pct*100), name: "Gross Margin %", type: "scatter", mode: "lines+markers", yaxis: "y2", line: { color: C.red, width: 2.5 } },
  ], { ...BASE_LAYOUT, legend: { orientation: "h", y: 1.12 }, yaxis: { tickprefix: "£" }, yaxis2: { overlaying: "y", side: "right", ticksuffix: "%" }, margin: { t: 32, r: 48, b: 46, l: 64 } }, CFG);

  Plotly.newPlot("d4-events", [
    { x: d.price_events.map(r=>r.effective_date), y: d.price_events.map(r=>+(r.avg_cost_chg*100).toFixed(2)), name: "Avg Cost Inflation %", type: "bar", marker: { color: C.red } },
    { x: d.price_events.map(r=>r.effective_date), y: d.price_events.map(r=>+(r.avg_price_chg*100).toFixed(2)), name: "Avg List Price Increase %", type: "bar", marker: { color: C.green } },
  ], { ...BASE_LAYOUT, barmode: "group", legend: { orientation: "h", y: 1.12 }, yaxis: { ticksuffix: "%" } }, CFG);

  const pBase = d.promo_vs_base.filter(r=>r.label==="Baseline");
  const pPromo = d.promo_vs_base.filter(r=>r.label==="Promotional");
  Plotly.newPlot("d4-promo", [
    { x: pBase.map(r=>r.category), y: pBase.map(r=>+(r.gm_pct*100).toFixed(1)), name: "Baseline GM %", type: "bar", marker: { color: C.navy } },
    { x: pPromo.map(r=>r.category), y: pPromo.map(r=>+(r.gm_pct*100).toFixed(1)), name: "Promotional GM %", type: "bar", marker: { color: C.amber } },
  ], { ...BASE_LAYOUT, barmode: "group", legend: { orientation: "h", y: 1.12 }, yaxis: { ticksuffix: "%", title: "Gross Margin %" }, margin: { t: 32, r: 24, b: 56, l: 56 } }, CFG);

  document.getElementById("d4-rec-tbl").innerHTML =
    `<thead><tr><th>SKU</th><th>Product</th><th>Category</th><th class="num">2026 Rev</th><th class="num">2025 GM</th><th class="num">2026 GM</th><th class="num">Δ bps</th><th class="num">Cost Infl.</th><th class="num">Price Inc.</th><th>Recommendation</th><th class="num">Est. Uplift</th></tr></thead><tbody>` +
    d.recommendations_top.map(r=>{
      const cls = r.recommendation.includes("Raise")||r.recommendation.includes("Renegotiate") ? "tag-red" : (r.recommendation.includes("Cap")||r.recommendation.includes("Review") ? "tag-amber" : "tag-green");
      return `<tr><td>${r.sku}</td><td>${r.product_name}</td><td>${r.category}</td><td class="num">${fmtGBP(r.rev_26)}</td><td class="num">${fmtPct(r.gm_25)}</td><td class="num">${fmtPct(r.gm_26)}</td><td class="num">${r.gm_bps_change}</td><td class="num">${fmtPct(r.cum_cost_inflation_pct)}</td><td class="num">${fmtPct(r.cum_price_increase_pct)}</td><td><span class="tag ${cls}">${r.recommendation}</span></td><td class="num">${fmtGBP(r.est_annual_gp_uplift_gbp)}</td></tr>`;
    }).join("") + `</tbody>`;
})();

// ── TAB 5: FORECASTING ──
(function() {
  const d = DATA.d5;
  const best = d.metrics.find(m=>m.is_selected) || d.metrics[0];
  const fwdTotal = d.forward.reduce((s,r)=>s+r.forecast_revenue_gbp, 0);
  document.getElementById("d5-kpis").innerHTML = [
    kpiCard("Selected Model", best.model.split(" ")[0]+" "+best.model.split(" ")[1], "Lowest WAPE on 12w holdout", "green"),
    kpiCard("Backtest WAPE", fmtPct(best.WAPE_pct), "Weighted abs % error", "green"),
    kpiCard("Backtest MAPE", fmtPct(best.MAPE_pct), `MAE: ${fmtGBP(best.MAE_gbp)}`),
    kpiCard("Backtest RMSE", fmtGBP(best.RMSE_gbp), `Bias: ${(best.Bias_pct>=0?"+":"")+fmtPct(best.Bias_pct)}`),
    kpiCard("12-Wk Forward Forecast", fmtGBPK(fwdTotal), `${d.forward[0].week_start} → ${d.forward[d.forward.length-1].week_start}`, "green"),
  ].join("");

  Plotly.newPlot("d5-forecast", [
    { x: d.hist.map(r=>r.week_start), y: d.hist.map(r=>r.revenue), name: "Actual Weekly Revenue", type: "scatter", mode: "lines", line: { color: C.navy, width: 2.2 } },
    { x: d.backtest.map(r=>r.week_start), y: d.backtest.map(r=>r.selected_model_pred), name: "12w Backtest Pred", type: "scatter", mode: "lines+markers", line: { color: C.amber, width: 2.2, dash: "dash" } },
    { x: d.forward.map(r=>r.week_start), y: d.forward.map(r=>r.upper_95_gbp), name: "95% Upper", type: "scatter", mode: "lines", line: { width: 0 }, showlegend: false, hoverinfo: "skip" },
    { x: d.forward.map(r=>r.week_start), y: d.forward.map(r=>r.lower_95_gbp), name: "95% PI", type: "scatter", mode: "lines", fill: "tonexty", fillcolor: "rgba(2,132,199,0.12)", line: { width: 0 } },
    { x: d.forward.map(r=>r.week_start), y: d.forward.map(r=>r.upper_80_gbp), name: "80% Upper", type: "scatter", mode: "lines", line: { width: 0 }, showlegend: false, hoverinfo: "skip" },
    { x: d.forward.map(r=>r.week_start), y: d.forward.map(r=>r.lower_80_gbp), name: "80% PI", type: "scatter", mode: "lines", fill: "tonexty", fillcolor: "rgba(2,132,199,0.24)", line: { width: 0 } },
    { x: d.forward.map(r=>r.week_start), y: d.forward.map(r=>r.forecast_revenue_gbp), name: "12w Forward Forecast", type: "scatter", mode: "lines+markers", line: { color: C.blue, width: 2.8 } },
  ], { ...BASE_LAYOUT, legend: { orientation: "h", y: 1.1 }, yaxis: { title: "Weekly Revenue (£)", tickprefix: "£" }, margin: { t: 36, r: 24, b: 48, l: 64 } }, CFG);

  document.getElementById("d5-metrics-tbl").innerHTML =
    `<thead><tr><th>Model</th><th class="num">Backtest Wks</th><th class="num">MAE (£)</th><th class="num">RMSE (£)</th><th class="num">MAPE</th><th class="num">WAPE</th><th class="num">Bias</th><th>Status</th></tr></thead><tbody>` +
    d.metrics.map(m=>`<tr><td><strong>${m.model}</strong></td><td class="num">${m.backtest_weeks}</td><td class="num">${fmtGBP(m.MAE_gbp)}</td><td class="num">${fmtGBP(m.RMSE_gbp)}</td><td class="num">${fmtPct(m.MAPE_pct)}</td><td class="num">${fmtPct(m.WAPE_pct)}</td><td class="num">${(m.Bias_pct>=0?"+":"")+fmtPct(m.Bias_pct)}</td><td>${m.is_selected?'<span class="tag tag-green">Selected</span>':'<span class="tag tag-blue">Benchmark</span>'}</td></tr>`).join("") +
    `</tbody>`;
})();

// ── TAB 6: DATA QUALITY ──
(function() {
  const d = DATA.d6;
  const findCount = m => (d.audit_rows.find(r=>r.metric.includes(m))||{}).count || 0;
  document.getElementById("d6-kpis").innerHTML = [
    kpiCard("Raw Rows Ingested", findCount("Total rows").toLocaleString("en-GB"), "103 weekly CSV batches"),
    kpiCard("Duplicates Removed", findCount("Duplicate").toLocaleString("en-GB"), "Exact + line ID keys", "amber"),
    kpiCard("Missing Fixed", findCount("pre-imputation").toLocaleString("en-GB"), "0 remaining post-ETL", "green"),
    kpiCard("Rev Calc Corrected", findCount("mismatches").toLocaleString("en-GB"), "Formula validated", "amber"),
    kpiCard("Clean Output Lines", findCount("Final validated").toLocaleString("en-GB"), "Exported to Tableau & SQL", "green"),
  ].join("");

  Plotly.newPlot("d6-anom", [{
    y: d.anomaly_counts.map(r=>r.metric), x: d.anomaly_counts.map(r=>r.count), type: "bar", orientation: "h",
    marker: { color: [C.red, C.amber, "#ef4444", C.blue, C.navy] }, text: d.anomaly_counts.map(r=>r.count.toLocaleString("en-GB")), textposition: "outside",
  }], { ...BASE_LAYOUT, margin: { t: 18, r: 58, b: 40, l: 210 }, xaxis: { title: "Flagged Line Items" } }, CFG);

  document.getElementById("d6-audit-tbl").innerHTML =
    `<thead><tr><th>Stage</th><th>Metric</th><th class="num">Count</th><th>Notes</th></tr></thead><tbody>` +
    d.audit_rows.map(r=>`<tr><td>${r.step}</td><td>${r.metric}</td><td class="num">${Number(r.count).toLocaleString("en-GB")}</td><td>${r.notes}</td></tr>`).join("") +
    `</tbody>`;

  document.getElementById("d6-flag-tbl").innerHTML =
    `<thead><tr><th>Line ID</th><th>Date</th><th>Customer</th><th>Region</th><th>SKU</th><th class="num">Qty</th><th class="num">Disc</th><th class="num">Revenue</th><th class="num">GM %</th><th>Flag(s)</th></tr></thead><tbody>` +
    d.flagged_sample.map(r=>`<tr><td>${r.invoice_line_id}</td><td>${r.order_date}</td><td>${r.customer_id}</td><td>${r.region}</td><td>${r.sku}</td><td class="num">${r.quantity}</td><td class="num">${fmtPct(r.discount_pct)}</td><td class="num">${fmtGBP(r.line_revenue)}</td><td class="num">${fmtPct(r.gross_margin_pct)}</td><td><span class="tag tag-amber">${r.anomaly_reasons}</span></td></tr>`).join("") +
    `</tbody>`;
})();
</script>
</body>
</html>
"""


def main() -> None:
    DASH_DIR.mkdir(parents=True, exist_ok=True)
    plotly_src = ensure_plotly_js()
    payload = build_payload()
    html = HTML_TEMPLATE.replace("__PLOTLY_SRC__", plotly_src).replace(
        "__PAYLOAD_JSON__", json.dumps(payload)
    )
    out_file = DASH_DIR / "index.html"
    out_file.write_text(html, encoding="utf-8")
    print(f"Interactive dashboard suite written: {out_file} ({out_file.stat().st_size / 1024:.1f} KB)")
    print(f"Plotly JS reference: {plotly_src}")


if __name__ == "__main__":
    main()
