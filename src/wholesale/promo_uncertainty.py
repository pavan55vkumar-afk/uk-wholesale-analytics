"""How sure are we about each promotion's incremental profit?

Customers are resampled 1,000 times (bootstrap) and the SQL difference-in-differences sum is repeated each time.
If the 80% range spans zero, the honest answer is "about break-even".
"""
from __future__ import annotations

import sqlite3

import numpy as np
import pandas as pd

QUERY = """
SELECT s.customer_id, s.category = p.category AS on_promo, s.order_date >= p.start_date AS during,
       SUM(gross_value) AS lv, SUM(gross_profit) AS gp
FROM dim_promotion p JOIN fact_sales s ON s.order_date BETWEEN date(p.start_date, '-28 days') AND p.end_date
WHERE p.promo_code = ? AND s.quantity > 0 AND s.is_suspect = 0 GROUP BY 1, 2, 3"""
DAYS = """SELECT SUM(date >= p.start_date AND date <= p.end_date), SUM(date < p.start_date)
FROM dim_promotion p JOIN dim_date d ON d.date BETWEEN date(p.start_date, '-28 days') AND MIN(p.end_date, (SELECT as_of FROM report_date))
WHERE p.promo_code = ? AND d.is_trading_day = 1"""


def add_ranges(con: sqlite3.Connection, promos: pd.DataFrame, draws: int = 1000, seed: int = 7) -> pd.DataFrame:
    rng, out = np.random.default_rng(seed), []
    for code in promos["promo_code"]:
        t = pd.read_sql_query(QUERY, con, params=(code,)).pivot_table(
            index="customer_id", columns=["on_promo", "during"], values=["lv", "gp"], fill_value=0)
        promo_days, base_days = con.execute(DAYS, (code,)).fetchone()
        cells = t[[("gp", 1, 1), ("gp", 1, 0), ("lv", 0, 1), ("lv", 0, 0)]].to_numpy()
        w = rng.multinomial(len(t), np.full(len(t), 1 / len(t)), size=draws)
        gp_on, gp_base, other_on, other_base = (w @ cells).T
        move = (other_on / promo_days) / (other_base / base_days)
        inc = gp_on - gp_base / base_days * promo_days * move
        low, high = np.quantile(inc, [.1, .9])
        out.append((low, high, "Lost profit" if high < 0 else "Made profit" if low > 0 else "About break-even"))
    return promos.assign(**dict(zip(["incremental_gp_low", "incremental_gp_high", "verdict"], map(list, zip(*out)))))
