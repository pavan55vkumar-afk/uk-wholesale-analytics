"""Does the cleaning recover the truth? The generator logs every fault it plants, so this can be checked exactly."""
import pandas as pd
import pytest

from wholesale import config as cfg
from wholesale import pipeline


def frame(**changes):
    row = dict(invoice_line_id="A-1", order_id="A", order_date="2026-01-05", customer_id="C1", region="x", sales_rep_id="R1", sku="S1",
               quantity="2", list_price="£1,000.50", unit_cost="5", discount_pct="0.1", promo_code=None, line_revenue="1800.90",
               file_week=pd.Timestamp("2026-01-05"), source_file="f")
    return pd.DataFrame([row | changes])


def test_reads_uk_and_iso_dates_and_pound_signs():
    out = pipeline.parse_types(pd.concat([frame(), frame(order_date="05/01/2026", sku=" s1 ")], ignore_index=True))
    assert (out.order_date == pd.Timestamp("2026-01-05")).all()
    assert (out.list_price == 1000.50).all() and (out.sku == "S1").all()


def test_latest_file_wins():
    df = pipeline.parse_types(pd.concat([frame(quantity="3", file_week=pd.Timestamp("2026-01-12")), frame()], ignore_index=True))
    out, counts = pipeline.remove_duplicates(df)
    assert out.quantity.tolist() == [3] and counts["replaced by a corrected version"] == 1


def test_wrong_revenue_is_recalculated():
    out = pipeline.validate_revenue(pipeline.parse_types(frame(line_revenue="99")))
    assert out.line_revenue.iloc[0] == 1800.90 and out.revenue_corrected.iloc[0]


def test_every_imported_row_is_accounted_for(result):
    a = result.audit
    removed = a[a.step == "De-duplicate"].rows.sum() + len(result.quarantine)
    assert a.set_index("check").rows["Rows imported"] == len(result.sales) + removed


def test_planted_faults_are_caught(result):
    score = pipeline.score_against_truth(result).set_index("planted_fault")
    assert score.loc["quantity_keyed_x10", "recall"] >= .80  # some small orders times ten still look normal
    assert (score.drop("quantity_keyed_x10").recall == 1).all()


def test_profit_adds_up(result):
    s = result.sales
    assert ((s.line_revenue - s.cost_value - s.gross_profit).abs() < .011).all()
    assert s.invoice_line_id.is_unique and s.unit_cost.notna().all()


def test_same_input_gives_same_output(result):
    pd.testing.assert_frame_equal(pipeline.run().sales, result.sales)


def test_earlier_week_ignores_later_files():
    early = pipeline.run(up_to=pd.Timestamp("2024-03-25"))
    assert early.sales.order_date.max() <= pd.Timestamp("2024-03-31")


def test_missing_column_stops_the_run(tmp_path, monkeypatch):
    (tmp_path / "sales_week_2026-01-05.csv").write_text("invoice_line_id,order_id\n1,2\n")
    monkeypatch.setattr(cfg, "RAW_WEEKLY", tmp_path)
    with pytest.raises(ValueError, match="missing columns"):
        pipeline.read_weekly_files()
