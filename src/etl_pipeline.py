"""
Weekly Sales ETL, Validation & Excel Reporting Automation
=========================================================
Thames & Shire Wholesale Ltd (SYNTHETIC Independent Portfolio Project)

Automates:
  1. Importing all weekly sales CSV batch files from data/raw/weekly_batches/
  2. Standardizing whitespace, casing, data types & date fields
  3. Removing exact and invoice_line_id duplicate records (audited)
  4. Identifying & imputing missing values from authoritative master tables (audited)
  5. Validating line_revenue == round(quantity * unit_price * (1 - discount_pct), 2)
  6. Calculating list_revenue, discount_amount, COGS, gross profit & gross margin %
  7. Flagging unusual transactions (credit notes, extreme discounts, low/negative margin,
     category IQR quantity outliers, and high-value statistical spikes)
  8. Calibrating realistic monthly targets & saving clean Tableau-ready CSV exports
  9. Generating a formatted multi-tab Weekly Executive Excel Report (.xlsx)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from xlsx_writer import (
    STYLE_BADGE_AMBER,
    STYLE_BADGE_GREEN,
    STYLE_BADGE_RED,
    STYLE_KPI_GBP,
    STYLE_KPI_INT,
    STYLE_KPI_LABEL,
    STYLE_KPI_PCT,
    STYLE_SECTION,
    WorkbookBuilder,
    col_letter,
)

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
BATCH_DIR = RAW_DIR / "weekly_batches"
PROC_DIR = ROOT / "data" / "processed"
TABLEAU_DIR = ROOT / "data" / "exports" / "tableau"
EXCEL_DIR = ROOT / "data" / "exports" / "excel"


def load_weekly_batches(latest_n: int | None = None) -> Tuple[pd.DataFrame, List[str]]:
    files = sorted(BATCH_DIR.glob("sales_*.csv"))
    if not files:
        raise FileNotFoundError(f"No weekly sales CSV files found in {BATCH_DIR}")
    if latest_n is not None and latest_n > 0:
        files = files[-latest_n:]
    frames = []
    for f in files:
        df = pd.read_csv(f, dtype={"promo_code": str})
        df["source_file"] = f.name
        frames.append(df)
    combined = pd.concat(frames, ignore_index=True)
    return combined, [f.name for f in files]


def standardize_text(df: pd.DataFrame) -> Tuple[pd.DataFrame, int]:
    """Normalize casing & strip whitespace on key categorical fields."""
    changed = 0
    region_canonical = {
        "london & south east": "London & South East",
        "midlands": "Midlands",
        "north west": "North West",
        "north east & yorkshire": "North East & Yorkshire",
        "scotland & wales": "Scotland & Wales",
        "south west": "South West",
    }
    seg_canonical = {
        "restaurants": "Restaurants",
        "hotels": "Hotels",
        "pubs & bars": "Pubs & Bars",
        "retail stores": "Retail Stores",
    }

    df = df.copy()
    reg_notna = df["region"].notna()
    cleaned_reg = df.loc[reg_notna, "region"].astype(str).str.strip().str.lower().map(region_canonical)
    raw_reg = df.loc[reg_notna, "region"].astype(str)
    valid_map = cleaned_reg.notna()
    changed += int((raw_reg[valid_map] != cleaned_reg[valid_map]).sum())
    df.loc[reg_notna & cleaned_reg.reindex(df.index).notna(), "region"] = cleaned_reg.dropna()

    seg_notna = df["customer_segment"].notna()
    cleaned_seg = df.loc[seg_notna, "customer_segment"].astype(str).str.strip().str.lower().map(seg_canonical)
    raw_seg = df.loc[seg_notna, "customer_segment"].astype(str)
    valid_seg = cleaned_seg.notna()
    changed += int((raw_seg[valid_seg] != cleaned_seg[valid_seg]).sum())
    df.loc[seg_notna & cleaned_seg.reindex(df.index).notna(), "customer_segment"] = cleaned_seg.dropna()

    df["promo_code"] = df["promo_code"].fillna("").astype(str).str.strip()
    return df, changed


def clean_and_validate(
    raw_df: pd.DataFrame,
    customers: pd.DataFrame,
    price_history: pd.DataFrame,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Execute full ETL cleaning, validation, profit calculation & anomaly flagging.
    Returns: (clean_sales, dq_audit_df, flagged_transactions_df)
    """
    audit_rows: List[Dict[str, object]] = []
    initial_rows = len(raw_df)
    audit_rows.append({"step": "1. Raw Ingestion", "metric": "Total rows imported", "count": initial_rows, "notes": f"From {raw_df['source_file'].nunique()} weekly CSV batches"})

    # Standardize text
    df, casing_fixed = standardize_text(raw_df)
    audit_rows.append({"step": "2. Standardization", "metric": "Casing/whitespace values normalised", "count": casing_fixed, "notes": "Normalized region & customer_segment"})

    # Remove duplicates
    exact_dups = int(df.duplicated(subset=[c for c in df.columns if c != "source_file"]).sum())
    df = df.drop_duplicates(subset=[c for c in df.columns if c != "source_file"], keep="first").copy()
    id_dups = int(df.duplicated(subset=["invoice_line_id"]).sum())
    if id_dups > 0:
        df = df.drop_duplicates(subset=["invoice_line_id"], keep="first").copy()
    total_dups = exact_dups + id_dups
    audit_rows.append({"step": "3. Deduplication", "metric": "Duplicate invoice lines removed", "count": total_dups, "notes": f"Exact={exact_dups}, invoice_line_id={id_dups}"})

    # Identify missing values BEFORE imputation
    check_cols = ["order_date", "customer_id", "region", "sales_rep_id", "sku", "quantity", "unit_price", "unit_cost", "discount_pct", "line_revenue"]
    missing_before = {col: int(df[col].isna().sum()) for col in check_cols if col in df.columns}
    total_missing = sum(missing_before.values())
    audit_rows.append({
        "step": "4. Missing Values",
        "metric": "Missing cells detected (pre-imputation)",
        "count": total_missing,
        "notes": ", ".join(f"{k}={v}" for k, v in missing_before.items() if v > 0) or "None",
    })

    # Impute missing values cleanly from authoritative master data
    cust_reg_map = customers.set_index("customer_id")["region"].to_dict()
    cust_rep_map = customers.set_index("customer_id")["sales_rep_id"].to_dict()

    df["order_date"] = pd.to_datetime(df["order_date"])
    if df["region"].isna().any():
        df["region"] = df["region"].fillna(df["customer_id"].map(cust_reg_map))
    if df["sales_rep_id"].isna().any():
        df["sales_rep_id"] = df["sales_rep_id"].fillna(df["customer_id"].map(cust_rep_map))
    if df["discount_pct"].isna().any():
        df["discount_pct"] = df["discount_pct"].fillna(0.0)

    # Impute missing unit_cost from effective price_history lookup
    if df["unit_cost"].isna().any():
        ph = price_history.copy()
        ph["effective_date"] = pd.to_datetime(ph["effective_date"])
        ph = ph.sort_values("effective_date")
        miss_idx = df[df["unit_cost"].isna()].index
        for idx in miss_idx:
            sku = df.at[idx, "sku"]
            odt = df.at[idx, "order_date"]
            hist = ph[(ph["sku"] == sku) & (ph["effective_date"] <= odt)]
            if not hist.empty:
                df.at[idx, "unit_cost"] = float(hist.iloc[-1]["unit_cost"])

    remaining_missing = int(df[check_cols].isna().sum().sum())
    audit_rows.append({"step": "4b. Imputation", "metric": "Missing cells remaining post-fix", "count": remaining_missing, "notes": "Backfilled from dim_customers & fact_price_history; null discount -> 0.0"})

    # Revenue validation & correction
    df["raw_line_revenue"] = df["line_revenue"].astype(float)
    df["expected_line_revenue"] = (df["quantity"] * df["unit_price"] * (1.0 - df["discount_pct"])).round(2)
    df["revenue_variance_gbp"] = (df["raw_line_revenue"] - df["expected_line_revenue"]).round(2)
    rev_mismatch_mask = df["revenue_variance_gbp"].abs() > 0.02
    n_rev_mismatch = int(rev_mismatch_mask.sum())
    df["revenue_validation_flag"] = rev_mismatch_mask
    df["line_revenue"] = df["expected_line_revenue"]
    audit_rows.append({
        "step": "5. Revenue Validation",
        "metric": "Line revenue mismatches corrected",
        "count": n_rev_mismatch,
        "notes": f"Total raw over/understatement corrected: £{df.loc[rev_mismatch_mask, 'revenue_variance_gbp'].abs().sum():,.2f}",
    })

    # Financial metrics calculation
    df["list_revenue"] = (df["quantity"] * df["list_price"]).round(2)
    df["gross_before_discount"] = (df["quantity"] * df["unit_price"]).round(2)
    df["discount_amount"] = (df["gross_before_discount"] - df["line_revenue"]).round(2)
    df["price_vs_list_variance"] = (df["gross_before_discount"] - df["list_revenue"]).round(2)
    df["cogs"] = (df["quantity"] * df["unit_cost"]).round(2)
    df["gross_profit"] = (df["line_revenue"] - df["cogs"]).round(2)
    df["gross_margin_pct"] = np.where(
        df["line_revenue"].abs() > 0.001,
        (df["gross_profit"] / df["line_revenue"]).round(4),
        0.0,
    )
    df["is_promo"] = df["promo_code"] != ""

    # Date enrichment
    df["year"] = df["order_date"].dt.year
    df["quarter"] = "Q" + df["order_date"].dt.quarter.astype(str)
    df["year_quarter"] = df["year"].astype(str) + "-" + df["quarter"]
    df["month"] = df["order_date"].dt.month
    df["year_month"] = df["order_date"].dt.strftime("%Y-%m")
    df["month_start"] = df["order_date"].dt.to_period("M").dt.to_timestamp().dt.strftime("%Y-%m-%d")
    iso = df["order_date"].dt.isocalendar()
    df["iso_year"] = iso.year.astype(int)
    df["iso_week"] = iso.week.astype(int)
    df["year_week"] = df["iso_year"].astype(str) + "-W" + df["iso_week"].astype(str).str.zfill(2)
    df["week_start"] = (df["order_date"] - pd.to_timedelta(df["order_date"].dt.dayofweek, unit="D")).dt.strftime("%Y-%m-%d")

    # Anomaly detection (multi-rule)
    cat_q3 = df[df["quantity"] > 0].groupby("category")["quantity"].quantile(0.75)
    cat_q1 = df[df["quantity"] > 0].groupby("category")["quantity"].quantile(0.25)
    cat_iqr_upper = (cat_q3 + 3.5 * (cat_q3 - cat_q1)).to_dict()
    upper_bound_series = df["category"].map(cat_iqr_upper)
    p995_rev = float(df["line_revenue"].abs().quantile(0.995))

    flag_credit = df["quantity"] < 0
    flag_disc = df["discount_pct"] > 0.25
    flag_margin = (df["quantity"] > 0) & (df["gross_margin_pct"] < 0.02)
    flag_qty_outlier = (df["quantity"] > 0) & (df["quantity"] > upper_bound_series)
    flag_high_val = df["line_revenue"].abs() > p995_rev

    reasons = []
    for c, d, m, q, h, rm in zip(
        flag_credit, flag_disc, flag_margin, flag_qty_outlier, flag_high_val, rev_mismatch_mask
    ):
        tags = []
        if c:
            tags.append("CREDIT_NOTE_RETURN")
        if d:
            tags.append("EXTREME_DISCOUNT")
        if m:
            tags.append("LOW_OR_NEG_MARGIN")
        if q:
            tags.append("QTY_IQR_OUTLIER")
        if h:
            tags.append("HIGH_VALUE_SPIKE")
        if rm:
            tags.append("REVENUE_CALC_MISMATCH")
        reasons.append("; ".join(tags))

    df["anomaly_reasons"] = reasons
    df["is_unusual_transaction"] = (
        flag_credit | flag_disc | flag_margin | flag_qty_outlier | flag_high_val | rev_mismatch_mask
    )

    # Counts for audit
    audit_rows.append({"step": "6. Anomaly Detection", "metric": "Credit notes / negative qty", "count": int(flag_credit.sum()), "notes": "quantity < 0"})
    audit_rows.append({"step": "6. Anomaly Detection", "metric": "Extreme discount (>25%)", "count": int(flag_disc.sum()), "notes": "Unapproved discount override review"})
    audit_rows.append({"step": "6. Anomaly Detection", "metric": "Low/negative margin (<2%)", "count": int(flag_margin.sum()), "notes": "Positive qty sales below 2% GM"})
    audit_rows.append({"step": "6. Anomaly Detection", "metric": "Quantity IQR outliers", "count": int(flag_qty_outlier.sum()), "notes": "qty > Q3 + 3.5*IQR within category"})
    audit_rows.append({"step": "6. Anomaly Detection", "metric": "High-value spikes (>99.5th pct)", "count": int(flag_high_val.sum()), "notes": f"|line_revenue| > £{p995_rev:,.2f}"})
    audit_rows.append({"step": "7. Clean Output", "metric": "Final validated invoice lines", "count": len(df), "notes": f"Unique orders: {df['order_id'].nunique():,}"})

    # Format dates back to ISO strings for clean CSV/SQL export
    df["order_date"] = df["order_date"].dt.strftime("%Y-%m-%d")

    dq_audit_df = pd.DataFrame(audit_rows)
    dq_audit_df["data_source"] = "SYNTHETIC_ETL_AUDIT"

    flagged_df = df[df["is_unusual_transaction"]].sort_values("line_revenue", key=lambda s: s.abs(), ascending=False).copy()

    return df, dq_audit_df, flagged_df


def calibrate_targets(clean_sales: pd.DataFrame, target_template: pd.DataFrame) -> pd.DataFrame:
    """
    Calibrate synthetic monthly sales targets around actuals with realistic commercial
    attainment dispersion (some regions beat budget ~104-108%, some lag ~91-97%).
    """
    rng = np.random.default_rng(202607)
    actuals = (
        clean_sales.groupby(["month_start", "region", "customer_segment"], as_index=False)["line_revenue"]
        .sum()
        .rename(columns={"line_revenue": "actual_rev"})
    )
    t = target_template.merge(actuals, on=["month_start", "region", "customer_segment"], how="left")
    t["actual_rev"] = t["actual_rev"].fillna(0.0)

    # Regional budget ambition factor (creates genuine variance story!)
    reg_mult = {
        "London & South East": 0.96,   # Strong outperformer (~104% attainment)
        "Midlands": 0.99,              # Slight beat (~101%)
        "North West": 1.03,            # Slightly behind target (~97%)
        "North East & Yorkshire": 1.06,# Needs commercial focus (~94%)
        "Scotland & Wales": 0.98,      # Slightly ahead (~102%)
        "South West": 1.01,            # On track (~99%)
    }
    factors = t["region"].map(reg_mult).fillna(1.0) * rng.normal(1.0, 0.045, size=len(t))
    t["target_revenue_gbp"] = (t["actual_rev"] * factors).clip(lower=1000.0).round(-1)
    # 2026 margin target realistic for UK foodservice wholesale (17.8% -> 18.2%)
    t["target_gross_margin_pct"] = np.where(t["year"] == 2025, 0.178, 0.182)
    return t.drop(columns=["actual_rev"])


def build_pricing_recommendations(clean_sales: pd.DataFrame, products: pd.DataFrame, price_history: pd.DataFrame) -> pd.DataFrame:
    """
    Generate SKU-level pricing & margin analysis with concrete commercial recommendations.
    """
    s25 = clean_sales[clean_sales["year"] == 2025].groupby("sku").agg(
        rev_25=("line_revenue", "sum"),
        gp_25=("gross_profit", "sum"),
        qty_25=("quantity", "sum"),
        disc_25=("discount_pct", "mean"),
    )
    s26 = clean_sales[clean_sales["year"] == 2026].groupby("sku").agg(
        rev_26=("line_revenue", "sum"),
        gp_26=("gross_profit", "sum"),
        qty_26=("quantity", "sum"),
        disc_26=("discount_pct", "mean"),
        promo_share_26=("is_promo", "mean"),
        avg_price_26=("unit_price", "mean"),
        avg_cost_26=("unit_cost", "mean"),
    )
    df = products[["sku", "product_name", "category", "sub_category", "base_unit_cost", "base_list_price", "base_margin_pct"]].merge(
        s25, on="sku", how="left"
    ).merge(s26, on="sku", how="left").fillna(0.0)

    df["gm_25"] = np.where(df["rev_25"] > 0, df["gp_25"] / df["rev_25"], 0.0).round(4)
    df["gm_26"] = np.where(df["rev_26"] > 0, df["gp_26"] / df["rev_26"], 0.0).round(4)
    df["gm_bps_change"] = ((df["gm_26"] - df["gm_25"]) * 10000).round(0)
    df["total_rev"] = (df["rev_25"] + df["rev_26"]).round(2)
    df["total_gp"] = (df["gp_25"] + df["gp_26"]).round(2)
    df["total_gm_pct"] = np.where(df["total_rev"] > 0, df["total_gp"] / df["total_rev"], 0.0).round(4)

    # Latest vs baseline cost/price from price_history
    ph = price_history.copy()
    ph["effective_date"] = pd.to_datetime(ph["effective_date"])
    first_ph = ph.sort_values("effective_date").groupby("sku").first()[["unit_cost", "list_price"]].rename(
        columns={"unit_cost": "start_cost", "list_price": "start_list_price"}
    )
    last_ph = ph.sort_values("effective_date").groupby("sku").last()[["unit_cost", "list_price"]].rename(
        columns={"unit_cost": "latest_cost", "list_price": "latest_list_price"}
    )
    df = df.merge(first_ph, on="sku", how="left").merge(last_ph, on="sku", how="left")
    df["cum_cost_inflation_pct"] = ((df["latest_cost"] / df["start_cost"]) - 1.0).round(4)
    df["cum_price_increase_pct"] = ((df["latest_list_price"] / df["start_list_price"]) - 1.0).round(4)
    df["passthrough_gap_pct"] = (df["cum_price_increase_pct"] - df["cum_cost_inflation_pct"]).round(4)

    recs = []
    pot_uplift = []
    for _, r in df.iterrows():
        gm_drop = r["gm_bps_change"]
        disc = r["disc_26"]
        gm26 = r["gm_26"]
        gap = r["passthrough_gap_pct"]
        if gm_drop <= -250 and gap < -0.025:
            recs.append("Raise List Price (+3-5%)")
            pot_uplift.append(round(r["rev_26"] * 0.032, 0))
        elif disc >= 0.115 and gm26 < 0.20:
            recs.append("Cap Tier Discount")
            pot_uplift.append(round(r["rev_26"] * 0.024, 0))
        elif gm26 < 0.14:
            recs.append("Renegotiate Supplier Cost")
            pot_uplift.append(round(r["rev_26"] * 0.020, 0))
        elif gm26 >= 0.30 and r["rev_26"] < df["rev_26"].median():
            recs.append("Cross-Sell / Bundle Push")
            pot_uplift.append(round(r["rev_26"] * 0.080, 0))
        elif gm_drop <= -100:
            recs.append("Review Promo Depth")
            pot_uplift.append(round(r["rev_26"] * 0.015, 0))
        else:
            recs.append("Hold / Monitor")
            pot_uplift.append(0.0)

    df["recommendation"] = recs
    df["est_annual_gp_uplift_gbp"] = pot_uplift
    df["data_source"] = "SYNTHETIC"
    return df.sort_values("est_annual_gp_uplift_gbp", ascending=False).reset_index(drop=True)


def generate_weekly_excel_report(
    clean_sales: pd.DataFrame,
    targets: pd.DataFrame,
    customers: pd.DataFrame,
    pipeline: pd.DataFrame,
    pricing_df: pd.DataFrame,
    dq_audit: pd.DataFrame,
    flagged_df: pd.DataFrame,
    out_path: Path,
) -> None:
    wb = WorkbookBuilder()
    notice = (
        "DATA NOTICE: All sales, costs, margins, targets, pricing history, and pipeline figures "
        "in this workbook are SYNTHETIC data created for an independent UK wholesale analytics portfolio project."
    )

    s25 = clean_sales[clean_sales["year"] == 2025]
    s26 = clean_sales[clean_sales["year"] == 2026]
    t26 = targets[targets["year"] == 2026]

    rev25 = float(s25["line_revenue"].sum())
    rev26 = float(s26["line_revenue"].sum())
    gp26 = float(s26["gross_profit"].sum())
    gm26 = gp26 / rev26 if rev26 else 0.0
    tgt26 = float(t26["target_revenue_gbp"].sum())
    yoy = (rev26 / rev25 - 1.0) if rev25 else 0.0
    orders26 = int(s26["order_id"].nunique())
    aov26 = rev26 / orders26 if orders26 else 0.0
    open_pipe = float(pipeline[pipeline["status"] == "Open"]["deal_value_gbp"].sum())
    wtd_pipe = float(pipeline[pipeline["status"] == "Open"]["weighted_value_gbp"].sum())

    # ── Sheet 1: Executive Summary ──
    ws = wb.add_sheet("Executive Summary")
    ws.show_gridlines = False
    r = ws.add_banner(
        "THAMES & SHIRE WHOLESALE LTD — WEEKLY EXECUTIVE SALES REPORT",
        f"Automated Python ETL Output | Reporting Period: 2025-01-01 to {clean_sales['order_date'].max()} | Generated: {dt.date.today().isoformat()}",
        n_cols=8,
        notice=notice,
    )

    # KPI Cards (2 rows x 4 cards across cols 1..8)
    kpis_row1 = [
        ("2026 YTD Revenue", rev26, STYLE_KPI_GBP),
        ("2026 Gross Profit", gp26, STYLE_KPI_GBP),
        ("2026 Gross Margin", gm26, STYLE_KPI_PCT),
        ("YoY Revenue Growth", yoy, STYLE_KPI_PCT),
    ]
    kpis_row2 = [
        ("2026 Target Attainment", rev26 / tgt26 if tgt26 else 0.0, STYLE_KPI_PCT),
        ("Avg Order Value (2026)", aov26, STYLE_KPI_GBP),
        ("2026 Orders Fulfilled", orders26, STYLE_KPI_INT),
        ("Weighted Open Pipeline", wtd_pipe, STYLE_KPI_GBP),
    ]
    for block_idx, kpis in enumerate([kpis_row1, kpis_row2]):
        lbl_r = r + block_idx * 3
        val_r = lbl_r + 1
        ws.set_row_height(lbl_r, 18)
        ws.set_row_height(val_r, 27)
        for i, (lbl, val, style) in enumerate(kpis):
            c1 = 1 + i * 2
            c2 = c1 + 1
            ws.set_cell(lbl_r, c1, lbl, STYLE_KPI_LABEL)
            ws.set_cell(lbl_r, c2, "", STYLE_KPI_LABEL)
            ws.merge(lbl_r, c1, lbl_r, c2)
            ws.set_cell(val_r, c1, val, style)
            ws.set_cell(val_r, c2, "", style)
            ws.merge(val_r, c1, val_r, c2)

    r += 7
    ws.set_cell(r, 1, "2026 REGIONAL SALES PERFORMANCE VS TARGET", STYLE_SECTION)
    for c in range(2, 9):
        ws.set_cell(r, c, "", STYLE_SECTION)
    ws.merge(r, 1, r, 8)
    ws.set_row_height(r, 20)
    r += 1

    reg_s = s26.groupby("region", as_index=False).agg(
        revenue=("line_revenue", "sum"),
        gp=("gross_profit", "sum"),
        orders=("order_id", "nunique"),
    )
    reg_25 = s25.groupby("region", as_index=False)["line_revenue"].sum().rename(columns={"line_revenue": "rev_25"})
    reg_t = t26.groupby("region", as_index=False)["target_revenue_gbp"].sum()
    reg_df = reg_s.merge(reg_25, on="region", how="left").merge(reg_t, on="region", how="left").sort_values("revenue", ascending=False)

    reg_rows = []
    for _, row in reg_df.iterrows():
        rev = round(float(row["revenue"]), 2)
        tgt = round(float(row["target_revenue_gbp"]), 2)
        gp = round(float(row["gp"]), 2)
        r25 = round(float(row["rev_25"]), 2)
        att = rev / tgt if tgt else 0.0
        status = "On Track" if att >= 1.0 else ("Watch" if att >= 0.96 else "Below Target")
        reg_rows.append([
            row["region"], rev, tgt, rev - tgt, att, gp / rev if rev else 0.0, (rev / r25 - 1.0) if r25 else 0.0, status
        ])
    first_reg_r = r + 1
    last_reg_r = r + len(reg_rows)
    r = ws.add_table(
        r,
        ["Region", "2026 Revenue", "2026 Target", "Variance (£)", "Attainment", "Gross Margin", "YoY Growth", "Status"],
        reg_rows,
        col_formats=["text", "gbp", "gbp", "gbp", "pct", "pct", "pct", "text"],
        total_row=[
            ("TOTAL", False),
            (f"SUM(B{first_reg_r}:B{last_reg_r})", True),
            (f"SUM(C{first_reg_r}:C{last_reg_r})", True),
            (f"B{last_reg_r+1}-C{last_reg_r+1}", True),
            (f"B{last_reg_r+1}/C{last_reg_r+1}", True),
            (gm26, False),
            (yoy, False),
            ("", False),
        ],
        status_col_indices={7: {"on track": STYLE_BADGE_GREEN, "watch": STYLE_BADGE_AMBER, "below": STYLE_BADGE_RED}},
    )

    r += 1
    ws.set_cell(r, 1, "2026 CATEGORY PERFORMANCE OVERVIEW", STYLE_SECTION)
    for c in range(2, 9):
        ws.set_cell(r, c, "", STYLE_SECTION)
    ws.merge(r, 1, r, 8)
    ws.set_row_height(r, 20)
    r += 1

    cat_26 = s26.groupby("category", as_index=False).agg(
        rev=("line_revenue", "sum"),
        gp=("gross_profit", "sum"),
        disc=("discount_pct", "mean"),
        qty=("quantity", "sum"),
    )
    cat_25 = s25.groupby("category", as_index=False).agg(rev25=("line_revenue", "sum"), gp25=("gross_profit", "sum"))
    cat_df = cat_26.merge(cat_25, on="category", how="left").sort_values("rev", ascending=False)
    cat_rows = []
    for _, row in cat_df.iterrows():
        rev = round(float(row["rev"]), 2)
        gp = round(float(row["gp"]), 2)
        gm = gp / rev if rev else 0.0
        gm25_c = row["gp25"] / row["rev25"] if row["rev25"] else 0.0
        cat_rows.append([
            row["category"], rev, rev / rev26, gp, gm, (gm - gm25_c) * 10000, float(row["disc"]), int(row["qty"])
        ])
    first_c = r + 1
    last_c = r + len(cat_rows)
    ws.add_table(
        r,
        ["Category", "2026 Revenue", "Rev Share", "Gross Profit", "Gross Margin", "GM YoY (bps)", "Avg Discount", "Units Sold"],
        cat_rows,
        col_formats=["text", "gbp", "pct", "gbp", "pct", "int", "pct", "int"],
        total_row=[
            ("TOTAL", False),
            (f"SUM(B{first_c}:B{last_c})", True),
            (f"SUM(C{first_c}:C{last_c})", True),
            (f"SUM(D{first_c}:D{last_c})", True),
            (f"D{last_c+1}/B{last_c+1}", True),
            (0, False),
            (float(s26["discount_pct"].mean()), False),
            (f"SUM(H{first_c}:H{last_c})", True),
        ],
    )

    # ── Sheet 2: Weekly Trend ──
    ws2 = wb.add_sheet("Weekly Trend")
    r2 = ws2.add_banner(
        "WEEKLY SALES & MARGIN TREND (LAST 20 WEEKS)",
        "Cleaned validated invoice lines aggregated by ISO week",
        n_cols=8,
    )
    wk = clean_sales.groupby(["year_week", "week_start"], as_index=False).agg(
        revenue=("line_revenue", "sum"),
        gp=("gross_profit", "sum"),
        orders=("order_id", "nunique"),
        disc=("discount_pct", "mean"),
        anomalies=("is_unusual_transaction", "sum"),
    ).sort_values("week_start").tail(20)
    wk_rows = []
    prev_rev = None
    for _, row in wk.iterrows():
        rev = float(row["revenue"])
        gp = float(row["gp"])
        ords = int(row["orders"])
        wow = (rev / prev_rev - 1.0) if prev_rev else 0.0
        prev_rev = rev
        wk_rows.append([
            row["year_week"], row["week_start"], round(rev, 2), wow, round(gp, 2),
            gp / rev if rev else 0.0, ords, round(rev / ords, 2) if ords else 0.0,
        ])
    ws2.add_table(
        r2,
        ["ISO Week", "Week Start", "Revenue (£)", "WoW Growth", "Gross Profit (£)", "Gross Margin", "Orders", "AOV (£)"],
        wk_rows,
        col_formats=["text", "text", "gbp", "pct", "gbp", "pct", "int", "gbp_dec"],
        enable_filter=True,
        freeze_header=True,
    )

    # ── Sheet 3: Customer Profitability ──
    ws3 = wb.add_sheet("Customer Profitability")
    r3 = ws3.add_banner(
        "CUSTOMER PROFITABILITY & RISK WATCHLIST",
        "All 180 synthetic wholesale accounts ranked by revenue with margin & inactivity flags",
        n_cols=9,
    )
    max_dt = pd.to_datetime(clean_sales["order_date"]).max()
    cs = clean_sales.copy()
    cs["dt"] = pd.to_datetime(cs["order_date"])
    cust_agg = cs.groupby("customer_id", as_index=False).agg(
        revenue=("line_revenue", "sum"),
        gp=("gross_profit", "sum"),
        orders=("order_id", "nunique"),
        avg_disc=("discount_pct", "mean"),
        last_order=("dt", "max"),
        n_cats=("category", "nunique"),
    )
    cust_agg = cust_agg.merge(
        customers[["customer_id", "customer_name", "customer_segment", "region", "account_tier"]],
        on="customer_id",
        how="left",
    )
    cust_agg["gm_pct"] = np.where(cust_agg["revenue"] > 0, cust_agg["gp"] / cust_agg["revenue"], 0.0)
    cust_agg["days_inactive"] = (max_dt - cust_agg["last_order"]).dt.days
    cust_agg["status"] = np.where(
        cust_agg["days_inactive"] >= 60,
        "Inactive Risk",
        np.where(cust_agg["gm_pct"] < 0.145, "Low Margin", "Healthy"),
    )
    cust_agg = cust_agg.sort_values("revenue", ascending=False).head(60)
    c_rows = [
        [
            rw["customer_id"], rw["customer_name"], rw["customer_segment"], rw["region"],
            round(float(rw["revenue"]), 2), round(float(rw["gp"]), 2), float(rw["gm_pct"]),
            int(rw["orders"]), int(rw["days_inactive"]), rw["status"],
        ]
        for _, rw in cust_agg.iterrows()
    ]
    ws3.add_table(
        r3,
        ["Cust ID", "Customer Name", "Segment", "Region", "Total Revenue", "Gross Profit", "Gross Margin", "Orders", "Days Since Order", "Status"],
        c_rows,
        col_formats=["text", "text", "text", "text", "gbp", "gbp", "pct", "int", "int", "text"],
        status_col_indices={9: {"healthy": STYLE_BADGE_GREEN, "low margin": STYLE_BADGE_AMBER, "inactive": STYLE_BADGE_RED}},
        enable_filter=True,
        freeze_header=True,
    )

    # ── Sheet 4: Pricing & Margin ──
    ws4 = wb.add_sheet("Pricing & Margin")
    r4 = ws4.add_banner(
        "SKU-LEVEL PRICING, EROSION & MARGIN RECOMMENDATIONS",
        "Cost pass-through gaps and commercial pricing actions ranked by estimated annual GP uplift",
        n_cols=9,
    )
    p_rows = [
        [
            rw["sku"], rw["product_name"], rw["category"], round(float(rw["rev_26"]), 2),
            float(rw["gm_25"]), float(rw["gm_26"]), int(rw["gm_bps_change"]),
            float(rw["cum_cost_inflation_pct"]), float(rw["cum_price_increase_pct"]),
            rw["recommendation"], round(float(rw["est_annual_gp_uplift_gbp"]), 0),
        ]
        for _, rw in pricing_df.iterrows()
    ]
    ws4.add_table(
        r4,
        ["SKU", "Product", "Category", "2026 Rev", "2025 GM", "2026 GM", "GM Δ (bps)", "Cost Infl.", "Price Inc.", "Recommendation", "Est. GP Uplift"],
        p_rows,
        col_formats=["text", "text", "text", "gbp", "pct", "pct", "int", "pct", "pct", "text", "gbp"],
        status_col_indices={9: {"raise": STYLE_BADGE_RED, "cap": STYLE_BADGE_AMBER, "renegotiate": STYLE_BADGE_RED, "hold": STYLE_BADGE_GREEN}},
        enable_filter=True,
        freeze_header=True,
    )

    # ── Sheet 5: Sales Pipeline ──
    ws5 = wb.add_sheet("Sales Pipeline")
    r5 = ws5.add_banner(
        "B2B SALES PIPELINE & REP PERFORMANCE (SYNTHETIC)",
        f"Total Open Pipeline: £{open_pipe:,.0f} | Weighted Value: £{wtd_pipe:,.0f}",
        n_cols=8,
    )
    rep_p = pipeline.groupby(["sales_rep_name", "region"], as_index=False).agg(
        total_opps=("opportunity_id", "count"),
        won=("status", lambda s: int((s == "Closed Won").sum())),
        lost=("status", lambda s: int((s == "Closed Lost").sum())),
        won_val=("deal_value_gbp", lambda s: float(s[pipeline.loc[s.index, "status"] == "Closed Won"].sum())),
        open_val=("deal_value_gbp", lambda s: float(s[pipeline.loc[s.index, "status"] == "Open"].sum())),
        weighted_open=("weighted_value_gbp", lambda s: float(s[pipeline.loc[s.index, "status"] == "Open"].sum())),
    )
    rep_p["win_rate"] = np.where((rep_p["won"] + rep_p["lost"]) > 0, rep_p["won"] / (rep_p["won"] + rep_p["lost"]), 0.0)
    rep_p = rep_p.sort_values("weighted_open", ascending=False)
    rep_rows = [
        [
            rw["sales_rep_name"], rw["region"], int(rw["total_opps"]), int(rw["won"]),
            int(rw["lost"]), float(rw["win_rate"]), round(float(rw["won_val"]), 0),
            round(float(rw["weighted_open"]), 0),
        ]
        for _, rw in rep_p.iterrows()
    ]
    ws5.add_table(
        r5,
        ["Sales Rep", "Region", "Total Opps", "Closed Won", "Closed Lost", "Win Rate", "Won Value (£)", "Weighted Open (£)"],
        rep_rows,
        col_formats=["text", "text", "int", "int", "int", "pct", "gbp", "gbp"],
        enable_filter=True,
        freeze_header=True,
    )

    # ── Sheet 6: Flagged Transactions ──
    ws6 = wb.add_sheet("Flagged Transactions")
    r6 = ws6.add_banner(
        "UNUSUAL TRANSACTIONS & EXCEPTION LOG",
        f"Top {min(200, len(flagged_df))} of {len(flagged_df):,} flagged invoice lines by absolute value for commercial finance audit",
        n_cols=9,
    )
    fl_top = flagged_df.head(200)
    fl_rows = [
        [
            rw["invoice_line_id"], rw["order_date"], rw["customer_id"], rw["region"],
            rw["sku"], int(rw["quantity"]), float(rw["discount_pct"]),
            round(float(rw["line_revenue"]), 2), float(rw["gross_margin_pct"]),
            rw["anomaly_reasons"],
        ]
        for _, rw in fl_top.iterrows()
    ]
    ws6.add_table(
        r6,
        ["Line ID", "Order Date", "Customer", "Region", "SKU", "Qty", "Discount", "Validated Rev", "GM %", "Anomaly Flag(s)"],
        fl_rows,
        col_formats=["text", "text", "text", "text", "text", "int", "pct", "gbp_dec", "pct", "text"],
        enable_filter=True,
        freeze_header=True,
    )

    # ── Sheet 7: Data Quality Audit ──
    ws7 = wb.add_sheet("Data Quality Audit")
    r7 = ws7.add_banner(
        "ETL DATA QUALITY & VALIDATION AUDIT TRAIL",
        "Automated weekly ingestion checks performed by src/etl_pipeline.py",
        n_cols=4,
    )
    dq_rows = [[rw["step"], rw["metric"], int(rw["count"]), rw["notes"]] for _, rw in dq_audit.iterrows()]
    ws7.add_table(
        r7,
        ["Pipeline Stage", "Audit Metric", "Record / Cell Count", "Resolution Notes"],
        dq_rows,
        col_formats=["text", "text", "int", "text"],
        enable_filter=False,
        freeze_header=True,
    )

    wb.save(out_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Thames & Shire Wholesale ETL & Reporting Pipeline")
    parser.add_argument("--latest-weeks", type=int, default=None, help="Optionally process only the latest N weekly CSV files")
    args = parser.parse_args()

    PROC_DIR.mkdir(parents=True, exist_ok=True)
    TABLEAU_DIR.mkdir(parents=True, exist_ok=True)
    EXCEL_DIR.mkdir(parents=True, exist_ok=True)

    print("1/6 Loading raw weekly sales batches & master dimensions...")
    raw_sales, file_list = load_weekly_batches(args.latest_weeks)
    customers = pd.read_csv(RAW_DIR / "dim_customers.csv")
    products = pd.read_csv(RAW_DIR / "dim_products.csv")
    reps = pd.read_csv(RAW_DIR / "dim_sales_reps.csv")
    promotions = pd.read_csv(RAW_DIR / "dim_promotions.csv")
    price_history = pd.read_csv(RAW_DIR / "fact_price_history.csv")
    target_template = pd.read_csv(RAW_DIR / "fact_targets_template.csv")
    pipeline = pd.read_csv(RAW_DIR / "fact_pipeline.csv")

    print(f"    Loaded {len(raw_sales):,} raw rows across {len(file_list)} weekly CSV files.")
    print("2/6 Cleaning, deduplicating, imputing missing values, validating revenue & flagging anomalies...")
    clean_sales, dq_audit, flagged_df = clean_and_validate(raw_sales, customers, price_history)

    print("3/6 Calibrating monthly targets & computing SKU pricing recommendations...")
    targets = calibrate_targets(clean_sales, target_template)
    pricing_df = build_pricing_recommendations(clean_sales, products, price_history)

    print("4/6 Exporting cleaned datasets for Tableau & downstream SQL/forecasting...")
    clean_sales.to_csv(PROC_DIR / "fact_sales_clean.csv", index=False)
    targets.to_csv(PROC_DIR / "fact_targets.csv", index=False)
    pricing_df.to_csv(PROC_DIR / "fact_pricing_recommendations.csv", index=False)
    dq_audit.to_csv(PROC_DIR / "data_quality_audit.csv", index=False)
    flagged_df.to_csv(PROC_DIR / "flagged_transactions.csv", index=False)

    # Tableau-ready star schema exports
    clean_sales.to_csv(TABLEAU_DIR / "fact_sales.csv", index=False)
    customers.drop(columns=["expected_churn_date", "base_weekly_order_prob"], errors="ignore").to_csv(
        TABLEAU_DIR / "dim_customers.csv", index=False
    )
    products.to_csv(TABLEAU_DIR / "dim_products.csv", index=False)
    reps.to_csv(TABLEAU_DIR / "dim_sales_reps.csv", index=False)
    promotions.to_csv(TABLEAU_DIR / "dim_promotions.csv", index=False)
    price_history.to_csv(TABLEAU_DIR / "fact_price_history.csv", index=False)
    targets.to_csv(TABLEAU_DIR / "fact_targets.csv", index=False)
    pipeline.to_csv(TABLEAU_DIR / "fact_pipeline.csv", index=False)
    pricing_df.to_csv(TABLEAU_DIR / "fact_pricing_recommendations.csv", index=False)
    dq_audit.to_csv(TABLEAU_DIR / "data_quality_audit.csv", index=False)
    flagged_df.to_csv(TABLEAU_DIR / "flagged_transactions.csv", index=False)

    # Save JSON summary metadata for downstream scripts
    summary = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "files_processed": len(file_list),
        "raw_rows": len(raw_sales),
        "clean_rows": len(clean_sales),
        "unique_orders": int(clean_sales["order_id"].nunique()),
        "flagged_rows": len(flagged_df),
        "date_min": clean_sales["order_date"].min(),
        "date_max": clean_sales["order_date"].max(),
        "total_revenue_gbp": round(float(clean_sales["line_revenue"].sum()), 2),
        "total_gp_gbp": round(float(clean_sales["gross_profit"].sum()), 2),
        "overall_gm_pct": round(float(clean_sales["gross_profit"].sum() / clean_sales["line_revenue"].sum()), 4),
    }
    (PROC_DIR / "etl_run_summary.json").write_text(json.dumps(summary, indent=2))

    print("5/6 Generating formatted multi-tab Weekly Excel Report (.xlsx)...")
    excel_path = EXCEL_DIR / "Thames_Shire_Weekly_Sales_Report.xlsx"
    generate_weekly_excel_report(clean_sales, targets, customers, pipeline, pricing_df, dq_audit, flagged_df, excel_path)

    print("6/6 Done!")
    print("\n--- DATA QUALITY AUDIT ---")
    print(dq_audit[["step", "metric", "count", "notes"]].to_string(index=False))
    print(f"\nExcel report written: {excel_path} ({excel_path.stat().st_size / 1024:.1f} KB)")
    print(f"Tableau CSVs written: {len(list(TABLEAU_DIR.glob('*.csv')))} files in {TABLEAU_DIR}")


if __name__ == "__main__":
    main()
