"""Static charts for the README and the executive report."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter

from .config import REPORTS
from .forecast import Forecast
from .tableau_data import bridge_steps
from .tableau_xml import CLARET, GREEN, GRID, INK, MUSTARD, MUTED, SLATE, STONE

OUT = REPORTS / "figures"
gbp_k = FuncFormatter(lambda v, _: f"£{v / 1000:,.0f}k")


def canvas(title: str, subtitle: str, size=(10, 4.6), left=.09):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": MUTED,
                         "xtick.color": MUTED, "ytick.color": MUTED, "svg.hashsalt": "wholesale"})
    fig, ax = plt.subplots(figsize=size, dpi=150)
    fig.subplots_adjust(top=.83, bottom=.11, left=left, right=.97)
    fig.text(.02, .945, title, fontsize=13, fontweight="bold")
    fig.text(.02, .89, subtitle, fontsize=9.5, color=MUTED)
    ax.spines[["top", "right", "left", "bottom"]].set_visible(False)
    ax.tick_params(length=0)
    ax.set_axisbelow(True)
    return fig, ax


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png", metadata={"Software": None})
    plt.close(fig)


def build(m: dict[str, pd.DataFrame], fc: Forecast) -> None:
    d = m["mart_monthly"].dropna(subset=["target"]).copy()
    x = pd.to_datetime(d["month_start"]).dt.strftime("%b\n%Y").where(pd.to_datetime(d["month_start"]).dt.month.isin([1]),
                                                                     pd.to_datetime(d["month_start"]).dt.strftime("%b"))
    fig, ax = canvas("Revenue against target by month", "December 2026 covers 1 to 20 December, with the target scaled to match. Synthetic data.")
    ax.bar(range(len(d)), d["revenue"], color=SLATE, width=.7, label="Revenue")
    ax.plot(range(len(d)), d["target"], color=MUSTARD, lw=2.2, marker="o", ms=5, mec="white", label="Target")
    ax.set_xticks(range(len(d)), x)
    ax.yaxis.set_major_formatter(gbp_k); ax.grid(axis="y", color=GRID)
    ax.legend(frameon=False, ncol=2, loc="upper left", bbox_to_anchor=(0, 1.07))
    save(fig, "1_revenue_against_target")

    b = bridge_steps(m)
    fig, ax = canvas("Why gross profit grew far less than revenue", "Gross profit, 1 January to 20 December: 2025 to 2026. The five effects add up exactly. Axis starts at £1.5m. Synthetic data.")
    ax.bar(b["step"].str.replace("Supplier cost", "Supplier\ncost"), b["bar_size"], bottom=b["bar_start"], width=.62, color=b["direction"].map({"Total": SLATE, "Increase": GREEN, "Decrease": CLARET}))
    for i, r in b.iterrows():
        label = f"£{r.bar_size / 1e6:.2f}m" if r.direction == "Total" else f"{'+' if r.bar_size > 0 else '-'}£{abs(r.bar_size) / 1000:,.0f}k"
        ax.text(i, max(r.bar_start, r.bar_start + r.bar_size) + 15000, label, ha="center", fontweight="bold")
    level = (b["bar_start"] + b["bar_size"]).tolist()
    for i in range(len(b) - 1):
        ax.plot([i + .31, i + .69], [level[i]] * 2, color=STONE, lw=1)
    ax.set_ylim(1.5e6, 2.25e6); ax.set_yticks([])
    save(fig, "2_gross_profit_bridge")

    p = m["mart_promotion"].iloc[::-1].reset_index(drop=True)
    fig, ax = canvas("Most promotions lost money, and drinks deals lost the most",
                     "Gross profit against what we would have earned anyway. Lines show the 80% range. Synthetic data.", (10, 5.6), .27)
    ax.barh(p.index, p["incremental_gp"], color=p["verdict"].map({"Made profit": GREEN, "About break-even": STONE, "Lost profit": CLARET}), height=.62)
    ax.hlines(p.index, p["incremental_gp_low"], p["incremental_gp_high"], color=INK, lw=1.2)
    ax.set_yticks(p.index, p["promo_name"] + " " + p["start_date"].str[:4], color=INK)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{'-' if v < 0 else ''}£{abs(v) / 1000:,.0f}k")); ax.grid(axis="x", color=GRID); ax.axvline(0, color=MUTED, lw=1)
    save(fig, "3_promotion_results")

    e = m["mart_price_event"].groupby("category")[["cost_change", "price_change"]].agg(lambda s: (1 + s).prod() - 1).sort_values("cost_change")
    fig, ax = canvas("Dairy and meat costs have outrun our prices", "Average change per product since January 2024. Synthetic data.", (10, 5), .22)
    for off, col, colour, name in ((.19, "cost_change", CLARET, "Supplier cost"), (-.19, "price_change", SLATE, "Our list price")):
        ax.barh([i + off for i in range(len(e))], e[col], height=.34, color=colour, label=name)
        for i, v in enumerate(e[col]):
            ax.text(v + .002, i + off, f"{v:.1%}", va="center", fontsize=9)
    ax.set_yticks(range(len(e)), e.index, color=INK); ax.set_xticks([])
    ax.legend(frameon=False, loc="lower right")
    save(fig, "4_price_against_cost")

    s = fc.scores.set_index("model")
    fig, ax = canvas("Weekly sales forecast", f"Average error on 12 weeks the model had not seen: {s.loc[fc.chosen, 'holdout_wape']:.1%}. "
                     f"Repeating last year: {s.loc['Same week last year', 'holdout_wape']:.1%}. Synthetic data.")
    hist = fc.backtest.drop_duplicates("week_start").set_index("week_start")["actual"]
    hist = pd.concat([hist, fc.holdout.set_index("week_start")["actual"]]).sort_index()
    hist = hist[~hist.index.duplicated()]
    ax.plot(hist.index, hist, color=SLATE, lw=2, label="Actual")
    for t, label in ((fc.holdout, "Forecast"), (fc.future, None)):
        ax.fill_between(t["week_start"], t["low"], t["high"], color=MUSTARD, alpha=.22, lw=0, label="80% range" if label else None)
        ax.plot(t["week_start"], t["predicted"], color=MUSTARD, lw=2, label=label)
    for t, name in ((fc.holdout, "Unseen test"), (fc.future, "Next 12 weeks")):
        ax.text(t["week_start"].iloc[5], 285000, name, ha="center", color=MUTED, fontsize=9)
    ax.axvline(fc.future["week_start"].iloc[0] - pd.Timedelta(days=3), color=STONE, lw=1, ls="--")
    ax.set_ylim(0, 300000); ax.yaxis.set_major_formatter(gbp_k); ax.grid(axis="y", color=GRID); ax.legend(frameon=False, loc="lower left", ncol=3)
    save(fig, "5_forecast")
