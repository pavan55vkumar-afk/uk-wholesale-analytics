"""Run the project.

    python run.py                      clean the data, rebuild the database, Tableau workbook and reports
    python run.py --week 2026-12-07    make the Excel report for an earlier week, using only files up to that week
    python run.py --generate           recreate the synthetic data first
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent / "src"))
from wholesale import (config as cfg, excel_report, executive_report, figures, forecast, generate, pipeline,  # noqa: E402
                       promo_uncertainty, tableau_data, tableau_workbook, warehouse)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--week", type=pd.Timestamp, help="Monday of the week to report on (default: the latest)")
    ap.add_argument("--generate", action="store_true", help="recreate the synthetic data first")
    args = ap.parse_args()
    started = time.time()

    def step(message):
        print(f"[{time.time() - started:5.1f}s] {message}", flush=True)

    if args.generate:
        generate.main()
    latest = cfg.LAST_DAY - pd.Timedelta(days=6)
    week = args.week or latest
    if week.dayofweek != 0 or not (cfg.RAW_WEEKLY / f"sales_week_{week:%Y-%m-%d}.csv").exists():
        ap.error(f"no sales file for a week starting {week:%Y-%m-%d} (weeks start on a Monday)")
    if week < pd.Timestamp("2026-06-29"):
        ap.error("the weekly report needs 78 weeks of history, so the earliest week is 2026-06-29")

    result = pipeline.run(up_to=week)
    step(f"Cleaned {len(result.sales):,} lines, {len(result.exceptions):,} flagged, {len(result.quarantine)} quarantined")
    con = warehouse.build(result, as_of=week + pd.Timedelta(days=6))
    marts = warehouse.marts(con)
    step(f"Built the database and {len(marts)} result tables")
    step(f"Excel report: {excel_report.write(con, result, marts, week).relative_to(cfg.ROOT)}")
    if week != latest:
        print("Earlier week chosen, so the Tableau workbook and executive report were left alone. "
              "Run again without --week to reset the database to the latest week.")
        return

    marts["mart_promotion"] = promo_uncertainty.add_ranges(con, marts["mart_promotion"])
    warehouse.export_marts(marts)
    result.sales.to_csv(cfg.PROCESSED / "clean_sales.csv", index=False)
    result.exceptions.to_csv(cfg.PROCESSED / "exceptions.csv", index=False)
    result.quarantine.to_csv(cfg.PROCESSED / "quarantine.csv", index=False)
    result.audit.to_csv(cfg.PROCESSED / "data_quality_audit.csv", index=False)
    score = pipeline.score_against_truth(result)
    score.to_csv(cfg.PROCESSED / "fault_detection_score.csv", index=False)
    pd.DataFrame({"measure": ["invoice_lines", "revenue_gbp", "gross_profit_gbp"], "python_total": [
        len(result.sales), round(result.sales.line_revenue.sum(), 2), round(result.sales.gross_profit.sum(), 2)]}
    ).to_csv(cfg.PROCESSED / "control_totals.csv", index=False)
    fc = forecast.run(forecast.weekly_series(result.sales))
    fc.scores.to_csv(cfg.PROCESSED / "forecast_scores.csv", index=False)
    fc.future.to_csv(cfg.PROCESSED / "forecast_next_12_weeks.csv", index=False)
    step(f"Forecast: {fc.chosen}")
    out = tableau_workbook.build(tableau_data.build(con, marts, fc), fc.scores)
    step(f"Tableau workbook: {out.relative_to(cfg.ROOT)}")
    figures.build(marts, fc)
    executive_report.write(marts, fc, result, score)
    step("Executive report and charts")


if __name__ == "__main__":
    main()
