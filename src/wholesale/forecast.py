"""12-week weekly revenue forecast with an honest test.

1. Choose the model on 10 rolling-origin tests that all finish before the holdout starts.
2. Score the chosen model once on the last 12 weeks, which played no part in the choice.
3. Refit on all data and forecast the next 12 weeks. Ranges come from the rolling-test errors.

A simple benchmark (same week last year) must be beaten or the model is not worth having.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

HORIZON = 12
FIRST_ORIGIN, STEP = 104, 3  # two full years are needed before the first test
BENCHMARK = "Same week last year"


def seasonal_naive(y: pd.Series, h: int) -> np.ndarray:
    return y.to_numpy()[-52:][:h]


def seasonal_naive_growth(y: pd.Series, h: int) -> np.ndarray:
    v = y.to_numpy()
    return v[-52:][:h] * (v[-26:].sum() / v[-78:-52].sum())


def holt_winters(y: pd.Series, h: int) -> np.ndarray:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(y.to_numpy(), trend="add", damped_trend=True, seasonal="mul", seasonal_periods=52,
                                   initialization_method="heuristic").fit()
    return fit.forecast(h)


def _features(dates: pd.DatetimeIndex, start: pd.Timestamp) -> np.ndarray:
    t = (dates - start).days.to_numpy() / 364
    angle = 2 * np.pi * (dates + pd.Timedelta(days=3)).dayofyear.to_numpy() / 365.25
    waves = [f(k * angle) for k in (1, 2, 3) for f in (np.sin, np.cos)]
    # Weeks that lose trading days to Christmas and New Year, and the run-up before them
    end = dates + pd.Timedelta(days=6)
    shutdown = ((dates.month == 12) & (dates.day >= 20)) | ((dates.month == 12) & (end.month == 1)) | ((dates.month == 1) & (dates.day == 1))
    run_up = (dates.month == 12) & (dates.day < 20)
    return np.column_stack([np.ones(len(dates)), t, *waves, shutdown, run_up]).astype(float)


def calendar_regression(y: pd.Series, h: int) -> np.ndarray:
    """Ridge regression on log revenue: trend, yearly waves and Christmas effects."""
    future = pd.date_range(y.index[-1] + pd.Timedelta(days=7), periods=h, freq="7D")
    x = _features(y.index, y.index[0])
    penalty = np.eye(x.shape[1]) * .3
    penalty[0, 0] = penalty[1, 1] = 0
    beta = np.linalg.solve(x.T @ x + penalty, x.T @ np.log(y.to_numpy()))
    return np.exp(_features(future, y.index[0]) @ beta)


def blend(y: pd.Series, h: int) -> np.ndarray:
    return (seasonal_naive_growth(y, h) + calendar_regression(y, h)) / 2


MODELS = {BENCHMARK: seasonal_naive, "Same week last year + growth": seasonal_naive_growth, "Holt-Winters": holt_winters,
          "Calendar regression": calendar_regression, "Blend (growth + regression)": blend}


def wape(actual, predicted) -> float:
    return float(np.abs(np.asarray(actual) - predicted).sum() / np.sum(actual))


def bias(actual, predicted) -> float:
    return float((np.asarray(predicted) - actual).sum() / np.sum(actual))


@dataclass
class Forecast:
    chosen: str
    scores: pd.DataFrame  # one row per model
    backtest: pd.DataFrame  # every rolling-test prediction
    holdout: pd.DataFrame  # chosen model on the untouched 12 weeks
    future: pd.DataFrame  # next 12 weeks with an 80% range


def run(weekly: pd.Series) -> Forecast:
    n = len(weekly)
    train_end = n - HORIZON
    rows = []
    for origin in range(FIRST_ORIGIN, train_end - HORIZON + 1, STEP):
        actual = weekly.iloc[origin:origin + HORIZON]
        for name, model in MODELS.items():
            for step, (week, a, p) in enumerate(zip(actual.index, actual, model(weekly.iloc[:origin], HORIZON)), 1):
                rows.append((name, origin, week, step, a, p))
    bt = pd.DataFrame(rows, columns=["model", "origin", "week_start", "step", "actual", "predicted"])
    select = bt.groupby("model").apply(lambda g: pd.Series({"backtest_wape": wape(g.actual, g.predicted),
                                                            "backtest_bias": bias(g.actual, g.predicted)}))
    chosen = str(select["backtest_wape"].idxmin())
    actual = weekly.iloc[train_end:]
    predictions = {m: f(weekly.iloc[:train_end], HORIZON) for m, f in MODELS.items()}
    select["holdout_wape"] = {m: wape(actual, p) for m, p in predictions.items()}
    select["holdout_bias"] = {m: bias(actual, p) for m, p in predictions.items()}
    select["chosen"] = select.index == chosen
    err = bt[bt.model == chosen]
    lo, hi = np.quantile(err.actual / err.predicted, [.10, .90])
    p = predictions[chosen]
    holdout = pd.DataFrame({"week_start": actual.index, "actual": actual.to_numpy(), "predicted": p, "low": p * lo, "high": p * hi})
    f = MODELS[chosen](weekly, HORIZON)
    weeks = pd.date_range(weekly.index[-1] + pd.Timedelta(days=7), periods=HORIZON, freq="7D")
    future = pd.DataFrame({"week_start": weeks, "predicted": f, "low": f * lo, "high": f * hi})
    return Forecast(chosen, select.sort_values("backtest_wape").reset_index(), bt, holdout, future)


def weekly_series(sales: pd.DataFrame) -> pd.Series:
    week = sales["order_date"] - pd.to_timedelta(sales["order_date"].dt.dayofweek, unit="D")
    return sales.groupby(week)["line_revenue"].sum().sort_index()
