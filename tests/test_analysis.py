"""Do the SQL results tie back to the invoice lines, and are the comparisons fair?"""
import numpy as np
import pandas as pd
import pytest

from wholesale import config as cfg


def test_headline_matches_pandas(result, marts):
    s, k = result.sales, marts["mart_kpi"].iloc[0]
    this = s[s.order_date.between("2026-01-01", "2026-12-20")]
    last = s[s.order_date.between("2025-01-01", "2025-12-20")]  # same dates, not the full year
    assert k.revenue == pytest.approx(this.line_revenue.sum())
    assert k.revenue_py == pytest.approx(last.line_revenue.sum())
    assert k.gross_profit == pytest.approx(this.gross_profit.sum())
    assert k.orders == this.loc[this.quantity > 0, "order_id"].nunique()


def test_every_view_gives_the_same_total(marts):
    k = marts["mart_kpi"].iloc[0]
    for table in ("mart_region", "mart_category"):
        assert marts[table].revenue.sum() == pytest.approx(k.revenue)
        assert marts[table].gross_profit.sum() == pytest.approx(k.gross_profit)


def test_profit_bridge_adds_up_exactly(marts):
    k, b = marts["mart_kpi"].iloc[0], marts["mart_gp_bridge"].drop(columns="category").sum()
    effects = b[[c for c in b.index if c.endswith("_effect")]].sum()
    assert effects == pytest.approx(k.gross_profit - k.gross_profit_py, abs=1)


def test_targets_were_not_built_from_the_result(result):
    """A target that is just actual sales times a factor would make 'against target' meaningless."""
    t = pd.read_csv(cfg.MASTER / "targets.csv")
    t["month"] = pd.to_datetime(t.month_start).dt.to_period("M")
    actual = result.sales.assign(month=result.sales.order_date.dt.to_period("M")).groupby(["month", "region", "category"]).line_revenue.sum()
    t = t.join(actual, on=["month", "region", "category"])
    t = t[(t.month >= "2026-01") & (t.month < "2026-12")]
    ratio = t.line_revenue / t.target_revenue_gbp
    assert ratio.std() > .08


def test_won_deals_became_customers(con):
    # Deals won in the last few weeks have not placed a first order yet
    waiting = con.execute("""SELECT COUNT(*) FROM fact_opportunity, report_date
        WHERE status = 'Won' AND customer_id IS NULL AND closed_date < date(as_of, '-42 days')""").fetchone()[0]
    assert waiting == 0
    assert con.execute("PRAGMA foreign_key_check").fetchall() == []


def test_rates_are_possible(marts):
    r = marts["mart_retention"]
    assert r.customer_retention.between(0, 1).all() and r.gross_revenue_retention.between(0, 1).all()
    assert (r.net_revenue_retention >= r.gross_revenue_retention - 1e-9).all()


def test_promotion_profit_matches_a_separate_calculation(result, marts):
    """Repeat one promotion in pandas: four weeks before, promotion period, and other categories as the control."""
    p = marts["mart_promotion"].query("promo_name == 'Summer Football Drinks'").iloc[0]
    start, end = pd.Timestamp(p.start_date), pd.Timestamp(p.end_date)
    s = result.sales[(result.sales.quantity > 0) & ~result.sales.is_suspect]
    during, before = s[s.order_date.between(start, end)], s[s.order_date.between(start - pd.Timedelta(days=28), start - pd.Timedelta(days=1))]
    days = lambda d: d.order_date.nunique()
    own = lambda d: d[d.category == p.category]
    market = (during[during.category != p.category].gross_value.sum() / days(during)) / (before[before.category != p.category].gross_value.sum() / days(before))
    expected = own(before).gross_profit.sum() / days(before) * days(during) * market
    assert p.incremental_gp == pytest.approx(own(during).gross_profit.sum() - expected, rel=.02)


def test_forecast_beats_repeating_last_year(fc):
    s = fc.scores.set_index("model")
    assert s.loc[fc.chosen, "holdout_wape"] < s.loc["Same week last year", "holdout_wape"]


def test_holdout_played_no_part_in_choosing_the_model(fc):
    assert fc.backtest.week_start.max() < fc.holdout.week_start.min()
    assert (fc.future.low < fc.future.predicted).all() and np.isfinite(fc.future.predicted).all()
