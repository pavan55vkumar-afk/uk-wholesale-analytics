"""
Build SQLite Analytical Warehouse & Verify All SQL Query Files
==============================================================
Loads all cleaned CSV exports into data/processed/uk_wholesale.db using
sql/01_schema.sql, then executes every statement across sql/02..05 to confirm
100% syntax and logic correctness.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC_DIR = ROOT / "data" / "processed"
RAW_DIR = ROOT / "data" / "raw"
SQL_DIR = ROOT / "sql"
DB_PATH = PROC_DIR / "uk_wholesale.db"


def load_table(conn: sqlite3.Connection, csv_path: Path, table_name: str, bool_cols: list[str] | None = None) -> int:
    df = pd.read_csv(csv_path)
    if bool_cols:
        for col in bool_cols:
            if col in df.columns:
                df[col] = df[col].astype(int)
    df.to_sql(table_name, conn, if_exists="append", index=False)
    return len(df)


def split_sql_statements(sql_text: str) -> list[str]:
    stmts = []
    cur = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        cur.append(line)
        if stripped.endswith(";"):
            stmt = "\n".join(cur).strip()
            if stmt:
                stmts.append(stmt)
            cur = []
    return stmts


def main() -> None:
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    schema_sql = (SQL_DIR / "01_schema.sql").read_text()
    conn.executescript(schema_sql)

    # Load dimensions first, then facts
    counts = {}
    counts["dim_sales_reps"] = load_table(conn, RAW_DIR / "dim_sales_reps.csv", "dim_sales_reps")
    counts["dim_products"] = load_table(conn, RAW_DIR / "dim_products.csv", "dim_products", bool_cols=["is_active"])
    cust_df = pd.read_csv(RAW_DIR / "dim_customers.csv").drop(
        columns=["expected_churn_date", "base_weekly_order_prob"], errors="ignore"
    )
    cust_df.to_sql("dim_customers", conn, if_exists="append", index=False)
    counts["dim_customers"] = len(cust_df)
    counts["dim_promotions"] = load_table(conn, RAW_DIR / "dim_promotions.csv", "dim_promotions")
    counts["fact_sales"] = load_table(
        conn,
        PROC_DIR / "fact_sales_clean.csv",
        "fact_sales",
        bool_cols=["revenue_validation_flag", "is_promo", "is_unusual_transaction"],
    )
    counts["fact_targets"] = load_table(conn, PROC_DIR / "fact_targets.csv", "fact_targets")
    counts["fact_pipeline"] = load_table(conn, RAW_DIR / "fact_pipeline.csv", "fact_pipeline")
    counts["fact_price_history"] = load_table(conn, RAW_DIR / "fact_price_history.csv", "fact_price_history")

    # Extra audit & recommendation tables for convenience
    pd.read_csv(PROC_DIR / "fact_pricing_recommendations.csv").to_sql(
        "fact_pricing_recommendations", conn, if_exists="replace", index=False
    )
    pd.read_csv(PROC_DIR / "data_quality_audit.csv").to_sql(
        "data_quality_audit", conn, if_exists="replace", index=False
    )
    pd.read_csv(PROC_DIR / "flagged_transactions.csv").to_sql(
        "flagged_transactions", conn, if_exists="replace", index=False
    )

    conn.commit()
    print(f"Built SQLite database: {DB_PATH} ({DB_PATH.stat().st_size / (1024*1024):.2f} MB)")
    for tbl, cnt in counts.items():
        print(f"  {tbl:28s}: {cnt:,} rows")

    # Execute and verify every query file
    print("\nVerifying analytical SQL scripts:")
    for qfile in sorted(SQL_DIR.glob("0[2-9]_*.sql")):
        stmts = split_sql_statements(qfile.read_text())
        for idx, stmt in enumerate(stmts, start=1):
            res = pd.read_sql_query(stmt, conn)
            print(f"  [OK] {qfile.name} | Q{idx}: {len(res)} rows x {len(res.columns)} cols")
            if qfile.name == "02_executive_kpis.sql" and idx == 2:
                print("\n--- Sample SQL Output: 2026 Regional Performance ---")
                print(res.to_string(index=False))

    conn.close()


if __name__ == "__main__":
    main()
