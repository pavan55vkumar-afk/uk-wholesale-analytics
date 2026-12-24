"""
Build Self-Contained Packaged Tableau Workbook (.twbx) with Real .hyper Extracts
================================================================================
Generates tableau/Thames_Shire_Wholesale_Analytics.twbx using the official
Tableau Hyper API so Tableau Public 2026.3.3 opens all 11 worksheets and
5 executive dashboards directly with ZERO "extract required" (3C242D89) errors!

Run with:
  /tmp/hyper-venv/bin/python src/build_tableau_twbx.py
"""

from __future__ import annotations

import shutil
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import pandas as pd
from tableauhyperapi import (
    Connection,
    CreateMode,
    HyperProcess,
    Inserter,
    Nullability,
    SqlType,
    TableDefinition,
    TableName,
    Telemetry,
)

ROOT = Path(__file__).resolve().parents[1]
TAB_CSV_DIR = ROOT / "data" / "exports" / "tableau"
OUT_DIR = ROOT / "tableau"
OUT_TWBX = OUT_DIR / "Thames_Shire_Wholesale_Analytics.twbx"


def _sql_type(ltype: str) -> SqlType:
    return {
        "integer": SqlType.big_int(),
        "real": SqlType.double(),
        "boolean": SqlType.bool(),
        "date": SqlType.date(),
        "string": SqlType.text(),
    }[ltype]


def _remote_type(ltype: str) -> str:
    return {"integer": "20", "real": "5", "date": "133", "boolean": "11", "string": "129"}[ltype]


def write_hyper(csv_path: Path, hyper_path: Path, cols: list[tuple[str, str, str, str]]) -> int:
    df = pd.read_csv(csv_path)
    # Prepare typed dataframe rows
    for cname, ltype, _, _ in cols:
        if ltype == "date":
            df[cname] = pd.to_datetime(df[cname], errors="coerce").dt.date
        elif ltype == "integer":
            df[cname] = pd.to_numeric(df[cname], errors="coerce").round().astype("Int64")
        elif ltype == "real":
            df[cname] = pd.to_numeric(df[cname], errors="coerce")
        elif ltype == "boolean":
            df[cname] = df[cname].astype(bool)
        else:
            df[cname] = df[cname].fillna("").astype(str)

    hyper_path.parent.mkdir(parents=True, exist_ok=True)
    if hyper_path.exists():
        hyper_path.unlink()

    col_defs = [
        TableDefinition.Column(cname, _sql_type(ltype), Nullability.NULLABLE)
        for cname, ltype, _, _ in cols
    ]
    tname = TableName("Extract", "Extract")
    tdef = TableDefinition(tname, col_defs)

    with HyperProcess(telemetry=Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU) as hyper:
        with Connection(endpoint=hyper.endpoint, database=hyper_path, create_mode=CreateMode.CREATE_AND_REPLACE) as conn:
            conn.catalog.create_schema("Extract")
            conn.catalog.create_table(tdef)
            rows = []
            col_names = [c[0] for c in cols]
            col_types = [c[1] for c in cols]
            for tup in df[col_names].itertuples(index=False, name=None):
                clean_row = []
                for val, ltype in zip(tup, col_types):
                    if pd.isna(val):
                        clean_row.append(None)
                    elif ltype == "integer":
                        clean_row.append(int(val))
                    elif ltype == "real":
                        clean_row.append(float(val))
                    elif ltype == "boolean":
                        clean_row.append(bool(val))
                    elif ltype == "date":
                        clean_row.append(val)
                    else:
                        clean_row.append(str(val))
                rows.append(clean_row)
            with Inserter(conn, tdef) as inserter:
                inserter.add_rows(rows)
                inserter.execute()
    return len(df)


def _ds_id(prefix: str) -> str:
    return f"federated.{uuid.uuid5(uuid.NAMESPACE_DNS, 'thames-shire-hyper-' + prefix).hex[:26]}"


def _hyper_datasource_xml(
    ds_id: str,
    caption: str,
    hyper_rel: str,
    cols: list[tuple[str, str, str, str]],
    calcs_xml: str = "",
) -> str:
    meta_records = []
    col_defs = []
    for idx, (cname, ltype, dtype, role) in enumerate(cols):
        meta_records.append(
            f"""          <metadata-record class='column'>
            <remote-name>{cname}</remote-name>
            <remote-type>{_remote_type(ltype)}</remote-type>
            <local-name>[{cname}]</local-name>
            <parent-name>[Extract]</parent-name>
            <remote-alias>{cname}</remote-alias>
            <ordinal>{idx}</ordinal>
            <local-type>{ltype}</local-type>
            <aggregation>{'Sum' if role=='measure' else 'Count'}</aggregation>
            <contains-null>true</contains-null>
          </metadata-record>"""
        )
        col_defs.append(
            f"      <column datatype={quoteattr(dtype)} name={quoteattr(f'[{cname}]')} role={quoteattr(role)} type={quoteattr('quantitative' if role=='measure' else 'nominal')} />"
        )

    return f"""    <datasource caption={quoteattr(caption)} inline='true' name={quoteattr(ds_id)} version='18.1'>
      <connection class='federated'>
        <named-connections>
          <named-connection caption={quoteattr(caption)} name='hyper.{ds_id[-12:]}'>
            <connection class='hyper' dbname={quoteattr(hyper_rel)} default-settings='yes' schema='Extract' sslmode='' tablename='Extract' username='tableau_internal_user' />
          </named-connection>
        </named-connections>
        <relation connection='hyper.{ds_id[-12:]}' name='Extract' table='[Extract].[Extract]' type='table' />
        <metadata-records>
{chr(10).join(meta_records)}
        </metadata-records>
      </connection>
      <aliases enabled='yes' />
{chr(10).join(col_defs)}
{calcs_xml}
      <extract count='-1' enabled='true' units='records'>
        <connection access_mode='readonly' class='hyper' dbname={quoteattr(hyper_rel)} default-settings='yes' schema='Extract' sslmode='' tablename='Extract' username='tableau_internal_user'>
          <relation name='Extract' table='[Extract].[Extract]' type='table' />
        </connection>
      </extract>
      <layout dim-ordering='alphabetic' dim-percentage='0.5' measure-ordering='alphabetic' measure-percentage='0.4' show-structure='true' />
    </datasource>"""


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Schema definitions (identical to build_tableau_workbook.py)
    sales_cols = [
        ("invoice_line_id", "string", "string", "dimension"),
        ("order_id", "string", "string", "dimension"),
        ("order_date", "date", "date", "dimension"),
        ("customer_id", "string", "string", "dimension"),
        ("customer_segment", "string", "string", "dimension"),
        ("region", "string", "string", "dimension"),
        ("sales_rep_id", "string", "string", "dimension"),
        ("sku", "string", "string", "dimension"),
        ("category", "string", "string", "dimension"),
        ("quantity", "integer", "integer", "measure"),
        ("list_price", "real", "real", "measure"),
        ("unit_price", "real", "real", "measure"),
        ("unit_cost", "real", "real", "measure"),
        ("discount_pct", "real", "real", "measure"),
        ("promo_code", "string", "string", "dimension"),
        ("line_revenue", "real", "real", "measure"),
        ("discount_amount", "real", "real", "measure"),
        ("cogs", "real", "real", "measure"),
        ("gross_profit", "real", "real", "measure"),
        ("gross_margin_pct", "real", "real", "measure"),
        ("is_promo", "boolean", "boolean", "dimension"),
        ("year", "integer", "integer", "dimension"),
        ("quarter", "string", "string", "dimension"),
        ("year_month", "string", "string", "dimension"),
        ("month_start", "date", "date", "dimension"),
        ("week_start", "date", "date", "dimension"),
        ("is_unusual_transaction", "boolean", "boolean", "dimension"),
    ]
    pipe_cols = [
        ("opportunity_id", "string", "string", "dimension"),
        ("prospect_name", "string", "string", "dimension"),
        ("customer_segment", "string", "string", "dimension"),
        ("region", "string", "string", "dimension"),
        ("sales_rep_name", "string", "string", "dimension"),
        ("stage", "string", "string", "dimension"),
        ("status", "string", "string", "dimension"),
        ("probability", "real", "real", "measure"),
        ("deal_value_gbp", "real", "real", "measure"),
        ("weighted_value_gbp", "real", "real", "measure"),
        ("sales_cycle_days", "integer", "integer", "measure"),
        ("lost_reason", "string", "string", "dimension"),
    ]
    price_cols = [
        ("sku", "string", "string", "dimension"),
        ("product_name", "string", "string", "dimension"),
        ("category", "string", "string", "dimension"),
        ("rev_26", "real", "real", "measure"),
        ("gm_25", "real", "real", "measure"),
        ("gm_26", "real", "real", "measure"),
        ("gm_bps_change", "real", "real", "measure"),
        ("cum_cost_inflation_pct", "real", "real", "measure"),
        ("cum_price_increase_pct", "real", "real", "measure"),
        ("recommendation", "string", "string", "dimension"),
        ("est_annual_gp_uplift_gbp", "real", "real", "measure"),
    ]
    fc_cols = [
        ("week_start", "date", "date", "dimension"),
        ("series_type", "string", "string", "dimension"),
        ("actual_revenue_gbp", "real", "real", "measure"),
        ("forecast_revenue_gbp", "real", "real", "measure"),
        ("lower_80_gbp", "real", "real", "measure"),
        ("upper_80_gbp", "real", "real", "measure"),
        ("model", "string", "string", "dimension"),
    ]

    ds_sales_id = _ds_id("fact_sales")
    ds_pipe_id = _ds_id("fact_pipeline")
    ds_price_id = _ds_id("fact_pricing")
    ds_fc_id = _ds_id("fact_forecast")

    # Import worksheet & dashboard structure cleanly from build_tableau_workbook.py
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    import build_tableau_workbook as btw

    orig_xml = btw.build_twb()
    # Replace datasource IDs consistently from csv builder -> hyper builder
    id_map = {
        btw._ds_name("fact_sales"): ds_sales_id,
        btw._ds_name("fact_pipeline"): ds_pipe_id,
        btw._ds_name("fact_pricing"): ds_price_id,
        btw._ds_name("fact_forecast"): ds_fc_id,
    }
    for old_id, new_id in id_map.items():
        orig_xml = orig_xml.replace(old_id, new_id)

    sales_calcs = """      <column caption='Gross Margin %' datatype='real' default-format='p0.0%' name='[Calculation_GM]' role='measure' type='quantitative'>
        <calculation class='tableau' formula='SUM([gross_profit]) / SUM([line_revenue])' />
      </column>
      <column caption='Average Order Value (£)' datatype='real' default-format='c&quot;£&quot;#,##0.00' name='[Calculation_AOV]' role='measure' type='quantitative'>
        <calculation class='tableau' formula='SUM([line_revenue]) / COUNTD([order_id])' />
      </column>
      <column caption='Avg Discount %' datatype='real' default-format='p0.0%' name='[Calculation_AvgDisc]' role='measure' type='quantitative'>
        <calculation class='tableau' formula='AVG([discount_pct])' />
      </column>"""
    pipe_calcs = """      <column caption='Win Conversion Rate' datatype='real' default-format='p0.0%' name='[Calculation_WinRate]' role='measure' type='quantitative'>
        <calculation class='tableau' formula='SUM(IIF([status]=&quot;Closed Won&quot;,1,0)) / SUM(IIF([status]=&quot;Closed Won&quot; OR [status]=&quot;Closed Lost&quot;,1,0))' />
      </column>"""
    fc_calcs = """      <column caption='Revenue (Actual + Forecast)' datatype='real' default-format='c&quot;£&quot;#,##0' name='[Calculation_RevAF]' role='measure' type='quantitative'>
        <calculation class='tableau' formula='ZN([actual_revenue_gbp]) + ZN([forecast_revenue_gbp])' />
      </column>"""

    new_ds_section = "\n".join([
        _hyper_datasource_xml(ds_sales_id, "fact_sales (Synthetic)", "Data/Extracts/fact_sales.hyper", sales_cols, sales_calcs),
        _hyper_datasource_xml(ds_pipe_id, "fact_pipeline (Synthetic)", "Data/Extracts/fact_pipeline.hyper", pipe_cols, pipe_calcs),
        _hyper_datasource_xml(ds_price_id, "fact_pricing_recs (Synthetic)", "Data/Extracts/fact_pricing_recommendations.hyper", price_cols, ""),
        _hyper_datasource_xml(ds_fc_id, "fact_forecast (Synthetic)", "Data/Extracts/fact_forecast.hyper", fc_cols, fc_calcs),
    ])

    start_tag = "<datasources>"
    end_tag = "</datasources>"
    s_idx = orig_xml.index(start_tag) + len(start_tag)
    e_idx = orig_xml.index(end_tag)
    twb_xml = orig_xml[:s_idx] + "\n" + new_ds_section + "\n  " + orig_xml[e_idx:]

    # Validate XML strictly
    ET.fromstring(twb_xml)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        ext_dir = tmp / "Data" / "Extracts"
        ext_dir.mkdir(parents=True, exist_ok=True)

        jobs = [
            ("fact_sales.csv", "fact_sales.hyper", sales_cols),
            ("fact_pipeline.csv", "fact_pipeline.hyper", pipe_cols),
            ("fact_pricing_recommendations.csv", "fact_pricing_recommendations.hyper", price_cols),
            ("fact_forecast.csv", "fact_forecast.hyper", fc_cols),
        ]
        for csv_name, hyp_name, cols in jobs:
            n = write_hyper(TAB_CSV_DIR / csv_name, ext_dir / hyp_name, cols)
            sz = (ext_dir / hyp_name).stat().st_size / 1024
            print(f"  [HYPER OK] {hyp_name:40s} ({n:,} rows, {sz:.1f} KB)")

        twb_file = tmp / "Thames_Shire_Wholesale_Analytics.twb"
        twb_file.write_text(twb_xml, encoding="utf-8")

        if OUT_TWBX.exists():
            OUT_TWBX.unlink()
        with zipfile.ZipFile(OUT_TWBX, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(twb_file, arcname="Thames_Shire_Wholesale_Analytics.twb")
            for _, hyp_name, _ in jobs:
                zf.write(ext_dir / hyp_name, arcname=f"Data/Extracts/{hyp_name}")

    print(f"\n[OK] Packaged Tableau Workbook created: {OUT_TWBX} ({OUT_TWBX.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
