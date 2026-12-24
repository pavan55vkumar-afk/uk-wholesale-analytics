"""Paths, reporting dates and business rules shared by every step."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "data" / "reference"
RAW_WEEKLY = ROOT / "data" / "raw" / "weekly_sales"
MASTER = ROOT / "data" / "raw" / "master"
PROCESSED = ROOT / "data" / "processed"
MARTS = PROCESSED / "marts"
DB_PATH = PROCESSED / "wholesale.db"
SQL_DIR = ROOT / "sql"
TABLEAU_DIR = ROOT / "tableau"
EXCEL_DIR = ROOT / "reports" / "weekly"
REPORTS = ROOT / "reports"

COMPANY = "Thames & Shire Wholesale"
NOTICE = "Independent portfolio project. Fictional company, 100% synthetic data."

FIRST_WEEK = pd.Timestamp("2024-01-01")  # a Monday
LAST_DAY = pd.Timestamp("2026-12-20")  # a Sunday, the end of the last weekly file

# Data-quality and exception rules used by the pipeline
REVENUE_TOLERANCE = 0.02  # GBP, rounding allowed between invoiced and recalculated revenue
DISCOUNT_AUTHORITY = 0.08  # discount above contract + promotion that needs sign-off
PRICE_TOLERANCE = 0.25  # invoice list price v price master
COST_TOLERANCE = 0.25  # invoice unit cost v price master
QTY_ROBUST_Z = 4.0  # robust z-score of line value against that customer's own usual line
QTY_MIN_VALUE_GBP = 400.0  # ignore statistically odd but immaterial lines
LARGE_CREDIT_GBP = 400.0
MAX_QUARANTINE_RATE = 0.005  # the run fails if more than 0.5% of rows cannot be used
