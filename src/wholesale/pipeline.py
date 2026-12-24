"""Weekly sales pipeline: import, de-duplicate, repair, validate, cost, flag.

Design rules
* Every run rebuilds from the raw files, so re-running is always safe.
* Nothing is dropped silently: removed rows, repairs and quarantined rows are all counted and kept.
* Repairs use a reliable source (master data or the other fields on the line), never an average.
* Unusual transactions are flagged for a person to review. They are not deleted or "corrected".
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config as cfg

EXPECTED_COLUMNS = ["invoice_line_id", "order_id", "order_date", "customer_id", "region", "sales_rep_id", "sku", "quantity",
                    "list_price", "unit_cost", "discount_pct", "promo_code", "line_revenue"]
NUMERIC = ["quantity", "list_price", "unit_cost", "discount_pct", "line_revenue"]


@dataclass
class Result:
    sales: pd.DataFrame  # clean, costed lines
    exceptions: pd.DataFrame  # one row per line and rule broken
    repairs: pd.DataFrame  # one row per field repaired
    quarantine: pd.DataFrame  # rows that cannot be used, with the reason
    audit: pd.DataFrame  # counts for every step


def load_master() -> dict[str, pd.DataFrame]:
    return {f.stem: pd.read_csv(f) for f in sorted(cfg.MASTER.glob("*.csv"))}


# ---------------------------------------------------------------- 1. import
def read_weekly_files(up_to: pd.Timestamp | None = None) -> pd.DataFrame:
    frames = []
    for path in sorted(cfg.RAW_WEEKLY.glob("sales_week_*.csv")):
        week = pd.Timestamp(path.stem.removeprefix("sales_week_"))
        if up_to is not None and week > up_to:
            continue
        df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])
        missing = set(EXPECTED_COLUMNS) - set(df.columns)
        if missing:
            raise ValueError(f"{path.name}: missing columns {sorted(missing)}")
        frames.append(df[EXPECTED_COLUMNS].assign(file_week=week, source_file=path.name))
    if not frames:
        raise FileNotFoundError(f"No weekly files in {cfg.RAW_WEEKLY}")
    return pd.concat(frames, ignore_index=True)


def parse_types(raw: pd.DataFrame) -> pd.DataFrame:
    """Turn text into dates and numbers. The files mix ISO and UK dates, and plain and '£1,234.50' money."""
    df = raw.copy()
    for col in ("customer_id", "sales_rep_id", "sku", "promo_code", "order_id", "invoice_line_id"):
        df[col] = df[col].str.strip().str.upper()
    for col in NUMERIC:
        df[col] = pd.to_numeric(df[col].str.replace(r"[£,\s]", "", regex=True), errors="coerce")
    uk = df["order_date"].str.fullmatch(r"\d{2}/\d{2}/\d{4}", na=False)
    iso = pd.to_datetime(df["order_date"].where(~uk), format="%Y-%m-%d", errors="coerce")
    df["order_date"] = iso.fillna(pd.to_datetime(df["order_date"].where(uk), format="%d/%m/%Y", errors="coerce"))
    return df


# ---------------------------------------------------------------- 2. duplicates
def remove_duplicates(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Keep one row per invoice line: the version in the latest file, which holds any correction."""
    df = df.sort_values(["invoice_line_id", "file_week"], kind="stable")
    content = [c for c in EXPECTED_COLUMNS if c != "region"]
    same_as_next = pd.Series(True, index=df.index)
    for c in content:
        nxt = df[c].shift(-1)
        same_as_next &= (df[c] == nxt) | (df[c].isna() & nxt.isna())
    superseded = df["invoice_line_id"].eq(df["invoice_line_id"].shift(-1))
    same_file = df["file_week"].eq(df["file_week"].shift(-1))
    counts = {
        "repeated in the same file": int((superseded & same_as_next & same_file).sum()),
        "repeated in a later file": int((superseded & same_as_next & ~same_file).sum()),
        "replaced by a corrected version": int((superseded & ~same_as_next).sum()),
    }
    return df[~superseded].sort_index().copy(), counts


# ---------------------------------------------------------------- 3. missing values
def attach_price_master(df: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """Add the cost and list price that were in force on the order date."""
    p = prices[["effective_date", "sku", "unit_cost", "list_price"]].rename(
        columns={"unit_cost": "master_cost", "list_price": "master_price"})
    p["effective_date"] = pd.to_datetime(p["effective_date"]).astype(df["order_date"].dtype)
    df = df.assign(_row=np.arange(len(df)))
    out = pd.merge_asof(df.sort_values("order_date"), p.sort_values("effective_date"), left_on="order_date",
                        right_on="effective_date", by="sku", direction="backward")
    return out.sort_values("_row").drop(columns=["_row", "effective_date"]).set_axis(df.index)


def repair_missing(df: pd.DataFrame, master: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    repairs, quarantined = [], []

    def fill(col, values, method, mask=None):
        nonlocal df
        todo = df[col].isna() if mask is None else mask
        got = todo & values.notna()
        df.loc[got, col] = values[got]
        repairs.append(pd.DataFrame({"invoice_line_id": df.loc[got, "invoice_line_id"], "field": col, "method": method}))

    def quarantine(mask, reason):
        nonlocal df
        quarantined.append(df[mask].assign(reason=reason))
        df = df[~mask].copy()

    by_order = df.groupby("order_id")
    fill("order_date", by_order["order_date"].transform("first"), "other lines on the same order")
    fill("order_date", df["file_week"], "Monday of the file's week")
    fill("customer_id", by_order["customer_id"].transform("first"), "other lines on the same order")
    quarantine(df["customer_id"].isna(), "customer unknown")
    quarantine(~df["sku"].isin(master["products"]["sku"]), "SKU not in product master")

    customers = master["customers"].set_index("customer_id")
    fill("sales_rep_id", df["customer_id"].map(customers["sales_rep_id"]), "customer master")
    # Region always comes from the customer master; blanks are logged, spelling variants are standardised
    blank = df["region"].isna()
    fill("region", df["customer_id"].map(customers["region"]), "customer master", blank)
    df["region"] = df["customer_id"].map(customers["region"])

    df = attach_price_master(df, master["price_history"])
    fill("unit_cost", df["master_cost"], "price master on the order date")

    gross = df["quantity"] * df["list_price"]
    fill("discount_pct", (1 - df["line_revenue"] / gross).round(3).where(lambda s: s.between(-.001, .9)).clip(lower=0),
         "solved from invoiced revenue")
    qty = df["line_revenue"] / (df["list_price"] * (1 - df["discount_pct"]))
    fill("quantity", qty.round().where((qty - qty.round()).abs() < .05), "solved from invoiced revenue")
    fill("line_revenue", (df["quantity"] * df["list_price"] * (1 - df["discount_pct"])).round(2), "quantity x price x (1 - discount)")
    quarantine(df[["quantity", "discount_pct", "line_revenue"]].isna().any(axis=1), "quantity or value cannot be recovered")
    df["quantity"] = df["quantity"].astype(int)
    df["promo_code"] = df["promo_code"].fillna("")
    return df, pd.concat(repairs, ignore_index=True), pd.concat(quarantined, ignore_index=True)


# ---------------------------------------------------------------- 4 and 5. validate revenue, cost and margin
def validate_revenue(df: pd.DataFrame) -> pd.DataFrame:
    """Recalculate every line. Quantity, price and discount are the contract, so the recalculation wins."""
    expected = (df["quantity"] * df["list_price"] * (1 - df["discount_pct"])).round(2)
    df["invoiced_revenue"] = df["line_revenue"]
    df["revenue_corrected"] = (df["line_revenue"] - expected).abs() > cfg.REVENUE_TOLERANCE
    df["line_revenue"] = expected.where(df["revenue_corrected"], df["line_revenue"])
    return df


def add_profit(df: pd.DataFrame, master: dict[str, pd.DataFrame]) -> pd.DataFrame:
    category = master["products"].set_index("sku")["category"]
    share = master["category_terms"].set_index("category")["contract_discount_share"]
    contract = master["customers"].set_index("customer_id")["contract_discount_pct"]
    promo = master["promotions"].set_index("promo_code")["promo_discount_pct"]
    df["category"] = df["sku"].map(category)
    df["gross_value"] = (df["quantity"] * df["list_price"]).round(2)
    df["discount_value"] = (df["gross_value"] - df["line_revenue"]).round(2)
    df["cost_value"] = (df["quantity"] * df["unit_cost"]).round(2)
    df["gross_profit"] = (df["line_revenue"] - df["cost_value"]).round(2)
    df["gross_margin_pct"] = (df["gross_profit"] / df["line_revenue"].where(df["line_revenue"] != 0)).round(4)
    # Split the discount into what was agreed and what the salesperson added
    df["contract_disc_pct"] = df["customer_id"].map(contract) * df["category"].map(share)
    df["promo_disc_pct"] = df["promo_code"].map(promo).fillna(0.0)
    df["discretionary_disc_pct"] = (df["discount_pct"] - df["contract_disc_pct"] - df["promo_disc_pct"]).round(4)
    df.loc[df["discretionary_disc_pct"].abs() < .001, "discretionary_disc_pct"] = 0.0
    return df


# ---------------------------------------------------------------- 6. unusual transactions
def flag_unusual(df: pd.DataFrame) -> pd.DataFrame:
    """One row per line and rule. `exposure_gbp` is the money at stake, used to rank the review list."""
    value = df["quantity"].abs() * df["master_price"]
    sale = df["quantity"] > 0
    log_v = np.log(value.where(sale))
    med = log_v.groupby(df["customer_id"]).transform("median")
    mad = (log_v - med).abs().groupby(df["customer_id"]).transform("median") * 1.4826
    z = (log_v - med) / mad.clip(lower=.35)
    price_off = df["list_price"] / df["master_price"] - 1
    cost_off = df["unit_cost"] / df["master_cost"] - 1
    rules = {
        "Quantity far above this customer's normal": (
            sale & (z > cfg.QTY_ROBUST_Z) & (value > cfg.QTY_MIN_VALUE_GBP), value - np.exp(med)),
        "Price does not match price list": (
            price_off.abs() > cfg.PRICE_TOLERANCE, (df["quantity"] * (df["list_price"] - df["master_price"])).abs()),
        "Cost does not match supplier cost": (
            cost_off.abs() > cfg.COST_TOLERANCE, (df["quantity"] * (df["unit_cost"] - df["master_cost"])).abs()),
        "Discount above authority": (
            sale & (df["discretionary_disc_pct"] > cfg.DISCOUNT_AUTHORITY), df["gross_value"] * df["discretionary_disc_pct"]),
        "Large credit note": (df["line_revenue"] < -cfg.LARGE_CREDIT_GBP, df["line_revenue"].abs()),
    }
    out = []
    for rule, (mask, exposure) in rules.items():
        hit = df.loc[mask, ["invoice_line_id", "order_date", "customer_id", "sales_rep_id", "sku", "quantity", "list_price",
                            "discount_pct", "line_revenue", "gross_profit"]].copy()
        hit.insert(1, "rule", rule)
        hit["exposure_gbp"] = exposure[mask].round(2)
        out.append(hit)
    return pd.concat(out, ignore_index=True).sort_values("exposure_gbp", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------- run
def run(up_to: pd.Timestamp | None = None) -> Result:
    master = load_master()
    raw = read_weekly_files(up_to)
    audit = [("Import", "Weekly files read", raw["source_file"].nunique()), ("Import", "Rows imported", len(raw))]
    regions = set(master["customers"]["region"])
    audit.append(("Standardise", "Region spellings standardised", int((~raw["region"].isin(regions) & raw["region"].notna()).sum())))
    df, dup = remove_duplicates(parse_types(raw))
    audit += [("De-duplicate", f"Rows {k}", v) for k, v in dup.items()]
    audit += [("Missing values", f"Blank {c}", int(df[c].isna().sum())) for c in EXPECTED_COLUMNS
              if c != "promo_code" and df[c].isna().any()]
    df, repairs, quarantine = repair_missing(df, master)
    audit += [("Repair", f"{f}: {m}", int(n)) for (f, m), n in repairs.groupby(["field", "method"]).size().items()]
    audit += [("Quarantine", r, int(n)) for r, n in quarantine["reason"].value_counts().items()]
    df = add_profit(validate_revenue(df), master)
    audit.append(("Validate", "Revenue calculations corrected", int(df["revenue_corrected"].sum())))
    exceptions = flag_unusual(df)
    df["is_flagged"] = df["invoice_line_id"].isin(exceptions["invoice_line_id"])
    # Likely keying errors stay in reported revenue but are left out of price and promotion analysis
    df["is_suspect"] = df["invoice_line_id"].isin(
        exceptions.loc[exceptions["rule"].str.startswith(("Quantity", "Price", "Cost")), "invoice_line_id"])
    audit += [("Flag for review", r, int(n)) for r, n in exceptions["rule"].value_counts().items()]
    audit.append(("Output", "Clean invoice lines", len(df)))

    rate = len(quarantine) / len(raw)
    if rate > cfg.MAX_QUARANTINE_RATE:
        raise RuntimeError(f"{rate:.2%} of rows are unusable (limit {cfg.MAX_QUARANTINE_RATE:.2%}). Check the source files.")
    assert df["invoice_line_id"].is_unique and not df[["order_date", "customer_id", "line_revenue", "unit_cost"]].isna().any().any()
    keep = ["invoice_line_id", "order_id", "order_date", "customer_id", "region", "sales_rep_id", "sku", "category", "quantity",
            "list_price", "unit_cost", "discount_pct", "contract_disc_pct", "promo_disc_pct", "discretionary_disc_pct", "promo_code",
            "gross_value", "discount_value", "line_revenue", "cost_value", "gross_profit", "gross_margin_pct", "invoiced_revenue",
            "revenue_corrected", "is_flagged", "is_suspect", "source_file"]
    return Result(df[keep].sort_values(["order_date", "invoice_line_id"]).reset_index(drop=True), exceptions, repairs, quarantine,
                  pd.DataFrame(audit, columns=["step", "check", "rows"]))


def score_against_truth(res: Result) -> pd.DataFrame:
    """Compare what the pipeline caught with the faults that were planted."""
    faults = pd.read_csv(cfg.REFERENCE / "injected_faults.csv")
    flagged, repaired = set(res.exceptions.invoice_line_id), set(res.repairs.invoice_line_id)
    corrected = set(res.sales.loc[res.sales.revenue_corrected, "invoice_line_id"])
    quarantined, clean = set(res.quarantine.invoice_line_id), res.sales.invoice_line_id.value_counts()
    rows = []
    for fault, ids in faults.groupby("fault")["invoice_line_id"]:
        ids = set(ids)
        if fault.startswith("missing_"):
            how, ok = "repaired or quarantined", ids & (repaired | quarantined)
        elif fault in ("unknown_sku", "unrecoverable_line"):
            how, ok = "quarantined", ids & quarantined
        elif fault == "revenue_miscalculated":
            how, ok = "recalculated", ids & corrected
        elif fault.startswith("duplicate") or fault == "corrected_later":
            how, ok = "kept once", {i for i in ids if clean.get(i, 0) + (i in quarantined) == 1}
        else:
            how, ok = "flagged for review", ids & flagged
        rows.append((fault, how, len(ids), len(ok), round(len(ok) / len(ids), 4)))
    return pd.DataFrame(rows, columns=["planted_fault", "expected_handling", "planted", "caught", "recall"])
