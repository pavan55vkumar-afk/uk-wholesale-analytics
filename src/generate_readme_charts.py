"""
Generate Static Publication-Quality PNG Figures for GitHub README & Report
============================================================================
Saves 4 crisp executive charts into reports/figures/ using matplotlib.
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_config")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC_DIR = ROOT / "data" / "processed"
RAW_DIR = ROOT / "data" / "raw"
FIG_DIR = ROOT / "reports" / "figures"

NAVY = "#0f2942"
BLUE = "#0284c7"
GREEN = "#059669"
AMBER = "#d97706"
RED = "#dc2626"
SLATE = "#64748b"


def style_ax(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#cbd5e1")
    ax.spines["bottom"].set_color("#cbd5e1")
    ax.grid(axis="y", linestyle="--", alpha=0.35, color="#94a3b8")
    ax.set_axisbelow(True)


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    sales = pd.read_csv(PROC_DIR / "fact_sales_clean.csv")
    targets = pd.read_csv(PROC_DIR / "fact_targets.csv")
    pipeline = pd.read_csv(RAW_DIR / "fact_pipeline.csv")
    fc_bt = pd.read_csv(PROC_DIR / "forecast_backtest.csv")
    fc_fwd = pd.read_csv(PROC_DIR / "forecast_forward_12w.csv")

    # ── Figure 1: Executive Monthly Revenue vs Target & GM % ──
    m = sales.groupby(["year_month", "year", "month"], as_index=False).agg(
        revenue=("line_revenue", "sum"), gp=("gross_profit", "sum")
    ).sort_values("year_month")
    tm = targets.groupby(["year", "month"], as_index=False)["target_revenue_gbp"].sum()
    m = m.merge(tm, on=["year", "month"], how="left")
    m["gm"] = m["gp"] / m["revenue"] * 100

    fig, ax1 = plt.subplots(figsize=(11, 4.6), dpi=160)
    x = np.arange(len(m))
    ax1.bar(x, m["revenue"] / 1000, color=NAVY, alpha=0.88, width=0.68, label="Actual Revenue (£k)")
    ax1.plot(x, m["target_revenue_gbp"] / 1000, color=AMBER, linestyle="--", marker="o", markersize=4, linewidth=2, label="Target (£k)")
    ax1.set_ylabel("Revenue (£k)", color=NAVY, fontweight="bold")
    ax1.set_xticks(x[::2])
    ax1.set_xticklabels(m["year_month"].iloc[::2], rotation=35, ha="right", fontsize=8.5)
    style_ax(ax1)

    ax2 = ax1.twinx()
    ax2.plot(x, m["gm"], color=GREEN, marker="s", markersize=4, linewidth=2.2, label="Gross Margin %")
    ax2.set_ylabel("Gross Margin (%)", color=GREEN, fontweight="bold")
    ax2.set_ylim(10, 22)
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter())
    ax2.spines["top"].set_visible(False)

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", frameon=False, ncol=3, fontsize=9)
    fig.suptitle("Thames & Shire Wholesale — Monthly Revenue vs Target & Gross Margin (2025–2026)", fontsize=12.5, fontweight="bold", color=NAVY)
    fig.text(0.5, 0.01, "SYNTHETIC DATA — Independent Portfolio Project | Dec 2026 partial month-to-date through 20 Dec", ha="center", fontsize=8, color=SLATE)
    fig.tight_layout(rect=[0, 0.03, 1, 0.94])
    fig.savefig(FIG_DIR / "01_executive_revenue_trend.png")
    plt.close(fig)

    # ── Figure 2: Category Margin Erosion 2025 vs 2026 ──
    cg = sales.groupby(["category", "year"], as_index=False).agg(rev=("line_revenue", "sum"), gp=("gross_profit", "sum"))
    cg["gm"] = cg["gp"] / cg["rev"] * 100
    piv = cg.pivot(index="category", columns="year", values="gm").sort_values(2026)

    fig, ax = plt.subplots(figsize=(10, 4.6), dpi=160)
    y = np.arange(len(piv))
    h = 0.36
    ax.barh(y - h / 2, piv[2025], height=h, color=SLATE, alpha=0.8, label="2025 GM %")
    ax.barh(y + h / 2, piv[2026], height=h, color=[RED if v < piv.loc[idx, 2025] - 1.5 else BLUE for idx, v in piv[2026].items()], label="2026 GM % (Red = >150bps drop)")
    ax.set_yticks(y)
    ax.set_yticklabels(piv.index, fontsize=9.5)
    ax.set_xlabel("Gross Margin (%)", fontweight="bold")
    ax.xaxis.set_major_formatter(mtick.PercentFormatter())
    for idx, (cat, row) in enumerate(piv.iterrows()):
        bps = (row[2026] - row[2025]) * 100
        ax.text(max(row[2025], row[2026]) + 0.6, idx, f"{bps:+.0f} bps", va="center", fontsize=8.5, fontweight="bold", color=RED if bps < 0 else GREEN)
    ax.set_xlim(0, 47)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    ax.legend(loc="lower right", frameon=False, fontsize=9)
    fig.suptitle("Category Gross Margin Shift: 2025 vs 2026 (Chilled & Dairy Down -558 bps)", fontsize=12, fontweight="bold", color=NAVY)
    fig.text(0.5, 0.01, "SYNTHETIC DATA — Independent Portfolio Project", ha="center", fontsize=8, color=SLATE)
    fig.tight_layout(rect=[0, 0.03, 1, 0.94])
    fig.savefig(FIG_DIR / "02_category_margin_erosion.png")
    plt.close(fig)

    # ── Figure 3: Open Sales Pipeline & Lost Reasons ──
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.4), dpi=160)
    stage_order = ["Lead / Qualified", "Discovery & Tasting", "Proposal & Pricing", "Negotiation & Contract"]
    st = pipeline[pipeline["status"] == "Open"].groupby("stage", as_index=False).agg(
        exp=("deal_value_gbp", "sum"), wtd=("weighted_value_gbp", "sum")
    )
    st["ord"] = st["stage"].map({s: i for i, s in enumerate(stage_order)})
    st = st.sort_values("ord")
    xs = np.arange(len(st))
    ax1.bar(xs - 0.18, st["exp"] / 1000, width=0.36, color=NAVY, label="Expected (£k)")
    ax1.bar(xs + 0.18, st["wtd"] / 1000, width=0.36, color=BLUE, label="Weighted (£k)")
    ax1.set_xticks(xs)
    ax1.set_xticklabels([s.replace(" & ", "\n& ") for s in st["stage"]], fontsize=8)
    ax1.set_ylabel("Pipeline Value (£k)", fontweight="bold")
    ax1.set_title("Open Pipeline by Stage", fontsize=10.5, fontweight="bold", color=NAVY)
    ax1.legend(frameon=False, fontsize=8.5)
    style_ax(ax1)

    lr = pipeline[pipeline["status"] == "Closed Lost"].groupby("lost_reason", as_index=False)["deal_value_gbp"].sum().sort_values("deal_value_gbp")
    ax2.barh(lr["lost_reason"], lr["deal_value_gbp"] / 1000, color=RED, alpha=0.85)
    ax2.set_xlabel("Lost Value (£k)", fontweight="bold")
    ax2.set_title("Closed Lost Opportunities by Reason", fontsize=10.5, fontweight="bold", color=NAVY)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.grid(axis="x", linestyle="--", alpha=0.35)
    fig.suptitle("B2B Sales Pipeline Overview — Thames & Shire Wholesale", fontsize=12.5, fontweight="bold", color=NAVY)
    fig.text(0.5, 0.01, "SYNTHETIC DATA — Independent Portfolio Project", ha="center", fontsize=8, color=SLATE)
    fig.tight_layout(rect=[0, 0.03, 1, 0.93])
    fig.savefig(FIG_DIR / "03_sales_pipeline.png")
    plt.close(fig)

    # ── Figure 4: Weekly Sales Forecast + 12w Backtest ──
    wk = sales.groupby("week_start", as_index=False).agg(rev=("line_revenue", "sum"), days=("order_date", "nunique"))
    wk = wk[wk["days"] >= 5].sort_values("week_start")
    wk["dt"] = pd.to_datetime(wk["week_start"])
    bt_dt = pd.to_datetime(fc_bt["week_start"])
    fwd_dt = pd.to_datetime(fc_fwd["week_start"])

    fig, ax = plt.subplots(figsize=(11, 4.5), dpi=160)
    ax.plot(wk["dt"], wk["rev"] / 1000, color=NAVY, linewidth=2, label="Actual Weekly Revenue")
    ax.plot(bt_dt, fc_bt["selected_model_pred"] / 1000, color=AMBER, linestyle="--", marker="o", markersize=3.5, linewidth=2, label="12w Backtest (Ridge Harmonic)")
    ax.fill_between(fwd_dt, fc_fwd["lower_95_gbp"] / 1000, fc_fwd["upper_95_gbp"] / 1000, color=BLUE, alpha=0.14, label="95% Prediction Interval")
    ax.fill_between(fwd_dt, fc_fwd["lower_80_gbp"] / 1000, fc_fwd["upper_80_gbp"] / 1000, color=BLUE, alpha=0.28, label="80% Prediction Interval")
    ax.plot(fwd_dt, fc_fwd["forecast_revenue_gbp"] / 1000, color=BLUE, marker="o", markersize=4, linewidth=2.4, label="12w Forward Forecast")
    ax.set_ylabel("Weekly Revenue (£k)", fontweight="bold")
    ax.legend(loc="upper left", frameon=False, ncol=3, fontsize=8.5)
    style_ax(ax)
    fig.suptitle("Weekly Revenue Forecast: Backtest (10.4% MAPE) & 12-Week Outlook", fontsize=12.5, fontweight="bold", color=NAVY)
    fig.text(0.5, 0.01, "SYNTHETIC DATA — Independent Portfolio Project | Selected model: Ridge Harmonic Regression", ha="center", fontsize=8, color=SLATE)
    fig.tight_layout(rect=[0, 0.03, 1, 0.94])
    fig.savefig(FIG_DIR / "04_sales_forecast.png")
    plt.close(fig)

    print(f"Generated 4 PNG figures in {FIG_DIR}:")
    for p in sorted(FIG_DIR.glob("*.png")):
        print(f"  {p.name} ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
