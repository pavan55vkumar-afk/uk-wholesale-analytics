"""
Weekly Sales Forecasting & Backtest Evaluation
==============================================
Thames & Shire Wholesale Ltd (SYNTHETIC Independent Portfolio Project)

Compares three pure-Python (NumPy/Pandas) time-series forecasting models on a
12-week held-out backtest window using MAE, RMSE, MAPE, WAPE, and Bias %:
  1. Seasonal Naive (YoY Growth-Adjusted Prior Year Same Week)
  2. Damped Trend + Multiplicative Seasonal Decomposition
  3. Ridge Regression (Linear Trend + Fourier Annual Seasonality + Festive Indicator)

Automatically selects the lowest-WAPE model, refits on all complete weeks, and
generates a 12-week forward revenue forecast with 80% and 95% prediction intervals.
Exports Tableau-ready fact_forecast.csv and metrics CSVs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC_DIR = ROOT / "data" / "processed"
TABLEAU_DIR = ROOT / "data" / "exports" / "tableau"

HORIZON = 12
SEASON_LEN = 52


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    err = y_pred - y_true
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err ** 2)))
    mape = float(np.mean(np.abs(err) / np.maximum(np.abs(y_true), 1.0)))
    wape = float(np.sum(np.abs(err)) / np.maximum(np.sum(np.abs(y_true)), 1.0))
    bias = float(np.sum(err) / np.maximum(np.sum(y_true), 1.0))
    return {
        "MAE_gbp": round(mae, 2),
        "RMSE_gbp": round(rmse, 2),
        "MAPE_pct": round(mape, 4),
        "WAPE_pct": round(wape, 4),
        "Bias_pct": round(bias, 4),
    }


def forecast_seasonal_naive(y_train: np.ndarray, horizon: int) -> np.ndarray:
    """Same week prior year scaled by trailing 12-week YoY ratio."""
    if len(y_train) >= SEASON_LEN + 12:
        recent = np.sum(y_train[-12:])
        prior = np.sum(y_train[-SEASON_LEN - 12:-SEASON_LEN])
        growth = np.clip(recent / max(prior, 1.0), 0.85, 1.45)
    else:
        growth = 1.0
    preds = []
    for h in range(horizon):
        idx = len(y_train) - SEASON_LEN + h
        base = y_train[idx] if idx >= 0 else y_train[-1]
        preds.append(base * growth)
    return np.asarray(preds, dtype=float)


def forecast_decomp_damped_trend(y_train: np.ndarray, week_dates: pd.DatetimeIndex, horizon: int) -> np.ndarray:
    """
    Smooth monthly seasonal index + OLS trend on deseasonalized weekly series
    with gentle exponential damping for forward stability.
    """
    s = pd.Series(y_train, index=week_dates)
    months = s.index.month
    # Estimate smooth trend via centered 13-week rolling mean or linear fit
    t_idx = np.arange(len(s), dtype=float)
    slope, intercept = np.polyfit(t_idx, s.values, 1)
    linear_base = np.maximum(intercept + slope * t_idx, 1.0)
    ratios = s.values / linear_base
    # Monthly seasonal index averaged across years, normalized to mean 1.0
    m_idx = pd.Series(ratios, index=months).groupby(level=0).mean()
    # Shrink slightly toward 1.0 for regularization
    m_idx = 0.88 * m_idx + 0.12 * 1.0
    m_idx = m_idx / m_idx.mean()

    deseas = s.values / np.array([m_idx.loc[m] for m in months])
    # Refit damped linear trend on deseasonalized series
    slope2, intercept2 = np.polyfit(t_idx, deseas, 1)
    last_level = 0.6 * np.mean(deseas[-6:]) + 0.4 * (intercept2 + slope2 * (len(s) - 1))
    phi = 0.90  # damping factor

    future_dates = pd.date_range(week_dates[-1] + pd.Timedelta(days=7), periods=horizon, freq="7D")
    preds = []
    cum_phi = 0.0
    for h, fdt in enumerate(future_dates, start=1):
        cum_phi += phi ** h
        level_h = last_level + slope2 * cum_phi
        seas_h = float(m_idx.loc[fdt.month])
        preds.append(max(1000.0, level_h * seas_h))
    return np.asarray(preds, dtype=float)


def _fourier_design(t: np.ndarray, dates: pd.DatetimeIndex, n_harmonics: int = 3) -> np.ndarray:
    """Build design matrix: bias, linear trend, Fourier annual harmonics, festive peak flag."""
    cols = [np.ones_like(t), t / 52.0]
    day_of_year = dates.dayofyear.to_numpy(dtype=float)
    for k in range(1, n_harmonics + 1):
        angle = 2.0 * np.pi * k * day_of_year / 365.25
        cols.append(np.sin(angle))
        cols.append(np.cos(angle))
    # Festive peak (mid-Nov through late Dec)
    festive = ((dates.month == 12) | ((dates.month == 11) & (dates.day >= 18))).astype(float)
    cols.append(np.asarray(festive))
    # January dip
    jan_dip = (dates.month == 1).astype(float)
    cols.append(np.asarray(jan_dip))
    return np.column_stack(cols)


def forecast_ridge_harmonic(
    y_train: np.ndarray,
    week_dates: pd.DatetimeIndex,
    horizon: int,
    alpha: float = 2.5,
) -> Tuple[np.ndarray, float]:
    """Closed-form Ridge Regression with annual Fourier harmonics & festive dummy."""
    t_train = np.arange(len(y_train), dtype=float)
    X_train = _fourier_design(t_train, week_dates, n_harmonics=3)
    # Do not regularize intercept
    reg = np.eye(X_train.shape[1]) * alpha
    reg[0, 0] = 0.0
    beta = np.linalg.solve(X_train.T @ X_train + reg, X_train.T @ y_train)
    train_fit = X_train @ beta
    resid_std = float(np.std(y_train - train_fit, ddof=X_train.shape[1])) if len(y_train) > X_train.shape[1] else float(np.std(y_train - train_fit))

    future_dates = pd.date_range(week_dates[-1] + pd.Timedelta(days=7), periods=horizon, freq="7D")
    t_future = np.arange(len(y_train), len(y_train) + horizon, dtype=float)
    X_future = _fourier_design(t_future, future_dates, n_harmonics=3)
    preds = np.maximum(1000.0, X_future @ beta)
    return preds, resid_std


def main() -> None:
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    TABLEAU_DIR.mkdir(parents=True, exist_ok=True)

    sales = pd.read_csv(PROC_DIR / "fact_sales_clean.csv")
    weekly = (
        sales.groupby("week_start", as_index=False)
        .agg(
            revenue_gbp=("line_revenue", "sum"),
            gp_gbp=("gross_profit", "sum"),
            orders=("order_id", "nunique"),
            days_in_week=("order_date", "nunique"),
        )
        .sort_values("week_start")
        .reset_index(drop=True)
    )
    # Keep only complete weeks (exclude truncated edge weeks with < 5 active days)
    weekly_full = weekly[weekly["days_in_week"] >= 5].copy().reset_index(drop=True)
    weekly_full["week_dt"] = pd.to_datetime(weekly_full["week_start"])
    print(f"Using {len(weekly_full)} complete weekly observations ({weekly_full['week_start'].min()} to {weekly_full['week_start'].max()}).")

    y_all = weekly_full["revenue_gbp"].to_numpy(dtype=float)
    d_all = pd.DatetimeIndex(weekly_full["week_dt"])

    # Held-out backtest: last 12 complete weeks
    y_train, y_test = y_all[:-HORIZON], y_all[-HORIZON:]
    d_train, d_test = d_all[:-HORIZON], d_all[-HORIZON:]

    pred_sn = forecast_seasonal_naive(y_train, HORIZON)
    pred_dt = forecast_decomp_damped_trend(y_train, d_train, HORIZON)
    pred_rh, _ = forecast_ridge_harmonic(y_train, d_train, HORIZON, alpha=2.0)

    models = {
        "Seasonal Naive (YoY Scaled)": pred_sn,
        "Damped Trend + Seasonal Decomp": pred_dt,
        "Ridge Harmonic Regression": pred_rh,
    }

    metrics_rows = []
    for name, preds in models.items():
        m = compute_metrics(y_test, preds)
        m["model"] = name
        m["backtest_weeks"] = HORIZON
        metrics_rows.append(m)

    metrics_df = pd.DataFrame(metrics_rows)[
        ["model", "backtest_weeks", "MAE_gbp", "RMSE_gbp", "MAPE_pct", "WAPE_pct", "Bias_pct"]
    ].sort_values("WAPE_pct")
    best_model = str(metrics_df.iloc[0]["model"])
    metrics_df["is_selected"] = metrics_df["model"] == best_model

    print("\n--- 12-WEEK BACKTEST EVALUATION ---")
    print(metrics_df.to_string(index=False))
    print(f"\nSelected best model: {best_model}")

    # Save backtest comparison frame
    bt_df = pd.DataFrame(
        {
            "week_start": d_test.strftime("%Y-%m-%d"),
            "actual_revenue_gbp": np.round(y_test, 2),
            "pred_seasonal_naive": np.round(pred_sn, 2),
            "pred_decomp_trend": np.round(pred_dt, 2),
            "pred_ridge_harmonic": np.round(pred_rh, 2),
            "selected_model_pred": np.round(models[best_model], 2),
        }
    )

    # Refit on ALL full weeks for 12-week forward forecast
    # Use test RMSE to size honest prediction intervals
    best_rmse = float(metrics_df.iloc[0]["RMSE_gbp"])
    if best_model == "Seasonal Naive (YoY Scaled)":
        fwd_preds = forecast_seasonal_naive(y_all, HORIZON)
    elif best_model == "Damped Trend + Seasonal Decomp":
        fwd_preds = forecast_decomp_damped_trend(y_all, d_all, HORIZON)
    else:
        fwd_preds, rstd = forecast_ridge_harmonic(y_all, d_all, HORIZON, alpha=2.0)
        best_rmse = max(best_rmse, rstd)

    fwd_dates = pd.date_range(d_all[-1] + pd.Timedelta(days=7), periods=HORIZON, freq="7D")
    # Gently widening uncertainty band across horizon h=1..12
    scale_h = np.sqrt(1.0 + 0.06 * np.arange(HORIZON))
    lo80 = np.maximum(0.0, fwd_preds - 1.28 * best_rmse * scale_h)
    hi80 = fwd_preds + 1.28 * best_rmse * scale_h
    lo95 = np.maximum(0.0, fwd_preds - 1.96 * best_rmse * scale_h)
    hi95 = fwd_preds + 1.96 * best_rmse * scale_h

    fwd_df = pd.DataFrame(
        {
            "week_start": fwd_dates.strftime("%Y-%m-%d"),
            "model": best_model,
            "forecast_revenue_gbp": np.round(fwd_preds, 2),
            "lower_80_gbp": np.round(lo80, 2),
            "upper_80_gbp": np.round(hi80, 2),
            "lower_95_gbp": np.round(lo95, 2),
            "upper_95_gbp": np.round(hi95, 2),
            "data_source": "SYNTHETIC_FORECAST",
        }
    )

    # Combined Tableau-friendly table (Actual + Backtest + Forward)
    hist_part = pd.DataFrame(
        {
            "week_start": weekly_full["week_start"],
            "series_type": "Actual",
            "actual_revenue_gbp": np.round(weekly_full["revenue_gbp"], 2),
            "forecast_revenue_gbp": np.nan,
            "lower_80_gbp": np.nan,
            "upper_80_gbp": np.nan,
            "lower_95_gbp": np.nan,
            "upper_95_gbp": np.nan,
            "model": best_model,
            "data_source": "SYNTHETIC",
        }
    )
    bt_part = pd.DataFrame(
        {
            "week_start": bt_df["week_start"],
            "series_type": "Backtest Prediction",
            "actual_revenue_gbp": np.nan,
            "forecast_revenue_gbp": bt_df["selected_model_pred"],
            "lower_80_gbp": np.nan,
            "upper_80_gbp": np.nan,
            "lower_95_gbp": np.nan,
            "upper_95_gbp": np.nan,
            "model": best_model,
            "data_source": "SYNTHETIC_FORECAST",
        }
    )
    fwd_part = pd.DataFrame(
        {
            "week_start": fwd_df["week_start"],
            "series_type": "Forward Forecast (12w)",
            "actual_revenue_gbp": np.nan,
            "forecast_revenue_gbp": fwd_df["forecast_revenue_gbp"],
            "lower_80_gbp": fwd_df["lower_80_gbp"],
            "upper_80_gbp": fwd_df["upper_80_gbp"],
            "lower_95_gbp": fwd_df["lower_95_gbp"],
            "upper_95_gbp": fwd_df["upper_95_gbp"],
            "model": best_model,
            "data_source": "SYNTHETIC_FORECAST",
        }
    )
    combined = pd.concat([hist_part, bt_part, fwd_part], ignore_index=True)

    metrics_df.to_csv(PROC_DIR / "forecast_metrics.csv", index=False)
    bt_df.to_csv(PROC_DIR / "forecast_backtest.csv", index=False)
    fwd_df.to_csv(PROC_DIR / "forecast_forward_12w.csv", index=False)
    combined.to_csv(TABLEAU_DIR / "fact_forecast.csv", index=False)

    # Save brief JSON summary
    meta = {
        "best_model": best_model,
        "backtest_weeks": HORIZON,
        "best_wape_pct": float(metrics_df.iloc[0]["WAPE_pct"]),
        "best_mape_pct": float(metrics_df.iloc[0]["MAPE_pct"]),
        "best_rmse_gbp": float(metrics_df.iloc[0]["RMSE_gbp"]),
        "best_bias_pct": float(metrics_df.iloc[0]["Bias_pct"]),
        "forward_12w_total_gbp": round(float(fwd_preds.sum()), 2),
        "forward_start": fwd_df["week_start"].iloc[0],
        "forward_end": fwd_df["week_start"].iloc[-1],
    }
    (PROC_DIR / "forecast_summary.json").write_text(json.dumps(meta, indent=2))
    print(f"\n12-week forward forecast total ({meta['forward_start']} to {meta['forward_end']}): £{meta['forward_12w_total_gbp']:,.0f}")


if __name__ == "__main__":
    main()
