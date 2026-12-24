"""Load the clean data into a SQLite star schema and build the marts defined in sql/."""
from __future__ import annotations

import sqlite3

import pandas as pd

from . import config as cfg
from .pipeline import Result, load_master


def build_calendar() -> pd.DataFrame:
    d = pd.DataFrame({"date": pd.date_range("2024-01-01", "2026-12-31")})
    holiday = d.date.dt.strftime("%m-%d").isin(["01-01", "12-25", "12-26"])
    d["month_start"] = d.date.dt.strftime("%Y-%m-01")
    d["week_start"] = (d.date - pd.to_timedelta(d.date.dt.dayofweek, unit="D")).dt.strftime("%Y-%m-%d")
    d["year"] = d.date.dt.year
    d["is_trading_day"] = ((d.date.dt.dayofweek < 6) & ~holiday).astype(int)
    d["date"] = d.date.dt.strftime("%Y-%m-%d")
    return d


def build(res: Result, as_of: pd.Timestamp = cfg.LAST_DAY) -> sqlite3.Connection:
    cfg.PROCESSED.mkdir(parents=True, exist_ok=True)
    cfg.DB_PATH.unlink(missing_ok=True)
    con = sqlite3.connect(cfg.DB_PATH)
    con.executescript((cfg.SQL_DIR / "01_schema.sql").read_text())
    sales = res.sales.copy()
    sales["order_date"] = sales["order_date"].dt.strftime("%Y-%m-%d")
    for c in ("revenue_corrected", "is_flagged", "is_suspect"):
        sales[c] = sales[c].astype(int)
    names = {"products": "dim_product", "sales_reps": "dim_sales_rep", "customers": "dim_customer", "promotions": "dim_promotion",
             "price_history": "fact_price_history", "targets": "fact_target", "opportunities": "fact_opportunity",
             "opportunity_stages": "fact_opportunity_stage"}
    for file, table in names.items():
        df = load_master()[file]
        columns = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
        df[columns].to_sql(table, con, if_exists="append", index=False)
    build_calendar().to_sql("dim_date", con, if_exists="append", index=False)
    sales.drop(columns=["source_file", "invoiced_revenue"]).to_sql("fact_sales", con, if_exists="append", index=False, chunksize=20000)
    con.execute("INSERT INTO report_date VALUES (?)", (as_of.strftime("%Y-%m-%d"),))
    broken = con.execute("PRAGMA foreign_key_check").fetchall()
    if broken:
        raise RuntimeError(f"{len(broken)} foreign key errors, first: {broken[0]}")
    for script in sorted(cfg.SQL_DIR.glob("[1-9]0_*.sql")):
        con.executescript(script.read_text())
    con.commit()
    return con


def marts(con: sqlite3.Connection) -> dict[str, pd.DataFrame]:
    names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'mart_%' ORDER BY name")]
    return {n: pd.read_sql_query(f"SELECT * FROM {n}", con) for n in names}


def export_marts(tables: dict[str, pd.DataFrame]) -> None:
    cfg.MARTS.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.round(6).to_csv(cfg.MARTS / f"{name}.csv", index=False)
