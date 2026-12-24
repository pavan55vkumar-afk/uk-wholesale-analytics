"""
Generate Native Tableau Workbook (.twb) — Thames & Shire Wholesale Analytics
============================================================================
Creates tableau/Thames_Shire_Wholesale_Analytics.twb connected directly to the
cleaned CSV exports in data/exports/tableau/ for Tableau Public 2025.2+.

Includes:
  - 4 connected CSV datasources:
      1. fact_sales.csv
      2. fact_targets.csv
      3. fact_pipeline.csv
      4. fact_pricing_recommendations.csv
      5. fact_forecast.csv
  - Pre-built calculated fields (Gross Margin %, AOV, Weighted Pipeline, etc.)
  - 11 analytical worksheets covering all 4 dashboards + Forecasting
  - 4 formatted Executive Dashboards (+ Forecast Dashboard) ready to save &
    publish to Tableau Public after signing in.
"""

from __future__ import annotations

import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

ROOT = Path(__file__).resolve().parents[1]
TAB_CSV_DIR = ROOT / "data" / "exports" / "tableau"
OUT_DIR = ROOT / "tableau"
OUT_TWB = OUT_DIR / "Thames_Shire_Wholesale_Analytics.twb"


def _ds_name(prefix: str) -> str:
    return f"federated.{uuid.uuid5(uuid.NAMESPACE_DNS, 'thames-shire-' + prefix).hex[:26]}"


def _csv_connection(ds_id: str, csv_dir: str, filename: str, table_alias: str, cols: list[tuple[str, str, str, str]]) -> str:
    """Build Tableau textscan CSV datasource XML snippet."""
    # cols: (col_name, local_type, datatype, role) where local_type in integer/real/string/date/boolean
    meta_records = []
    col_defs = []
    for idx, (cname, ltype, dtype, role) in enumerate(cols):
        ord_i = idx
        meta_records.append(
            f"""          <metadata-record class='column'>
            <remote-name>{cname}</remote-name>
            <remote-type>{'20' if ltype=='integer' else ('5' if ltype=='real' else ('133' if ltype=='date' else ('11' if ltype=='boolean' else '129')))}</remote-type>
            <local-name>[{cname}]</local-name>
            <parent-name>[{filename}]</parent-name>
            <remote-alias>{cname}</remote-alias>
            <ordinal>{ord_i}</ordinal>
            <local-type>{ltype}</local-type>
            <aggregation>{'Sum' if role=='measure' else 'Count'}</aggregation>
            <contains-null>true</contains-null>
          </metadata-record>"""
        )
        col_defs.append(
            f"      <column datatype={quoteattr(dtype)} name={quoteattr(f'[{cname}]')} role={quoteattr(role)} type={quoteattr('quantitative' if role=='measure' else 'nominal')} />"
        )

    return f"""    <datasource caption={quoteattr(table_alias)} inline='true' name={quoteattr(ds_id)} version='18.1'>
      <connection class='federated'>
        <named-connections>
          <named-connection caption={quoteattr(table_alias)} name='textscan.{ds_id[-12:]}'>
            <connection class='textscan' directory={quoteattr(csv_dir)} filename={quoteattr(filename)} password='' server='' />
          </named-connection>
        </named-connections>
        <relation connection='textscan.{ds_id[-12:]}' name={quoteattr(filename)} table={quoteattr(f'[{filename}]')} type='table'>
          <columns character-set='UTF-8' header='yes' locale='en_GB' separator=',' />
        </relation>
        <metadata-records>
{chr(10).join(meta_records)}
        </metadata-records>
      </connection>
      <aliases enabled='yes' />
{chr(10).join(col_defs)}
__CALC_PLACEHOLDER__
      <layout dim-ordering='alphabetic' dim-percentage='0.5' measure-ordering='alphabetic' measure-percentage='0.4' show-structure='true' />
    </datasource>"""


def build_twb() -> str:
    csv_dir = str(TAB_CSV_DIR)

    ds_sales_id = _ds_name("fact_sales")
    ds_pipe_id = _ds_name("fact_pipeline")
    ds_price_id = _ds_name("fact_pricing")
    ds_fc_id = _ds_name("fact_forecast")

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
    sales_calcs = """      <column caption='Gross Margin %' datatype='real' default-format='p0.0%' name='[Calculation_GM]' role='measure' type='quantitative'>
        <calculation class='tableau' formula='SUM([gross_profit]) / SUM([line_revenue])' />
      </column>
      <column caption='Average Order Value (£)' datatype='real' default-format='c&quot;£&quot;#,##0.00' name='[Calculation_AOV]' role='measure' type='quantitative'>
        <calculation class='tableau' formula='SUM([line_revenue]) / COUNTD([order_id])' />
      </column>
      <column caption='Avg Discount %' datatype='real' default-format='p0.0%' name='[Calculation_AvgDisc]' role='measure' type='quantitative'>
        <calculation class='tableau' formula='AVG([discount_pct])' />
      </column>"""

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
    pipe_calcs = """      <column caption='Win Conversion Rate' datatype='real' default-format='p0.0%' name='[Calculation_WinRate]' role='measure' type='quantitative'>
        <calculation class='tableau' formula='SUM(IIF([status]=&quot;Closed Won&quot;,1,0)) / SUM(IIF([status]=&quot;Closed Won&quot; OR [status]=&quot;Closed Lost&quot;,1,0))' />
      </column>"""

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

    fc_calcs = """      <column caption='Revenue (Actual + Forecast)' datatype='real' default-format='c&quot;£&quot;#,##0' name='[Calculation_RevAF]' role='measure' type='quantitative'>
        <calculation class='tableau' formula='ZN([actual_revenue_gbp]) + ZN([forecast_revenue_gbp])' />
      </column>"""
    ds_sales = _csv_connection(ds_sales_id, csv_dir, "fact_sales.csv", "fact_sales (Synthetic)", sales_cols).replace("__CALC_PLACEHOLDER__", sales_calcs)
    ds_pipe = _csv_connection(ds_pipe_id, csv_dir, "fact_pipeline.csv", "fact_pipeline (Synthetic)", pipe_cols).replace("__CALC_PLACEHOLDER__", pipe_calcs)
    ds_price = _csv_connection(ds_price_id, csv_dir, "fact_pricing_recommendations.csv", "fact_pricing_recs (Synthetic)", price_cols).replace("__CALC_PLACEHOLDER__", "")
    ds_fc = _csv_connection(ds_fc_id, csv_dir, "fact_forecast.csv", "fact_forecast (Synthetic)", fc_cols).replace("__CALC_PLACEHOLDER__", fc_calcs)

    def ws_block(name: str, title: str, ds_id: str, ds_cap: str, rows_expr: str, cols_expr: str, mark_cls: str, color_field: str = "", label_field: str = "", filter_xml: str = "", deps_xml: str = "") -> str:
        enc_color = f"\n            <color column={quoteattr(color_field)} />" if color_field else ""
        enc_label = f"\n            <text column={quoteattr(label_field)} />" if label_field else ""
        return f"""    <worksheet name={quoteattr(name)}>
      <layout-options>
        <title>
          <formatted-text>
            <run bold='true' fontcolor='#0f2942' fontsize='12'>{escape(title)}</run>
          </formatted-text>
        </title>
      </layout-options>
      <table>
        <view>
          <datasources>
            <datasource caption={quoteattr(ds_cap)} name={quoteattr(ds_id)} />
          </datasources>
          <datasource-dependencies datasource={quoteattr(ds_id)}>
{deps_xml}
          </datasource-dependencies>
{filter_xml}
          <aggregation value='true' />
        </view>
        <style />
        <panes>
          <pane selection-relaxation-option='selection-relaxation-allow'>
            <view><breakdown value='auto' /></view>
            <mark class={quoteattr(mark_cls)} />
            <encodings>{enc_color}{enc_label}
            </encodings>
          </pane>
        </panes>
        <rows>{rows_expr}</rows>
        <cols>{cols_expr}</cols>
      </table>
    </worksheet>"""

    def dep(col: str, dtype: str, role: str, calc_xml: str = "") -> str:
        qtype = "quantitative" if role == "measure" else "nominal"
        if calc_xml:
            return f"""            <column datatype={quoteattr(dtype)} name={quoteattr(col)} role={quoteattr(role)} type={quoteattr(qtype)}>{calc_xml}</column>"""
        return f"""            <column datatype={quoteattr(dtype)} name={quoteattr(col)} role={quoteattr(role)} type={quoteattr(qtype)} />"""

    gm_calc = "<calculation class='tableau' formula='SUM([gross_profit]) / SUM([line_revenue])' />"

    # Build clean worksheets
    ws1 = ws_block(
        "Monthly Revenue Trend", "Monthly Net Revenue (£)",
        ds_sales_id, "fact_sales (Synthetic)",
        f"[{ds_sales_id}].[sum:line_revenue:qk]",
        f"[{ds_sales_id}].[none:year_month:nk]",
        "Bar",
        color_field=f"[{ds_sales_id}].[none:year:nk]",
        deps_xml="\n".join([
            dep("[line_revenue]", "real", "measure"),
            dep("[year_month]", "string", "dimension"),
            dep("[year]", "integer", "dimension"),
            f"            <column-instance column='[line_revenue]' derivation='Sum' name='[sum:line_revenue:qk]' pivot='key' type='quantitative' />",
            f"            <column-instance column='[year_month]' derivation='None' name='[none:year_month:nk]' pivot='key' type='nominal' />",
            f"            <column-instance column='[year]' derivation='None' name='[none:year:nk]' pivot='key' type='nominal' />",
        ]),
    )
    ws2 = ws_block(
        "Regional Revenue", "Revenue by UK Region (£)",
        ds_sales_id, "fact_sales (Synthetic)",
        f"[{ds_sales_id}].[none:region:nk]",
        f"[{ds_sales_id}].[sum:line_revenue:qk]",
        "Bar",
        color_field=f"[{ds_sales_id}].[none:year:nk]",
        deps_xml="\n".join([
            dep("[line_revenue]", "real", "measure"),
            dep("[region]", "string", "dimension"),
            dep("[year]", "integer", "dimension"),
            f"            <column-instance column='[line_revenue]' derivation='Sum' name='[sum:line_revenue:qk]' pivot='key' type='quantitative' />",
            f"            <column-instance column='[region]' derivation='None' name='[none:region:nk]' pivot='key' type='nominal' />",
            f"            <column-instance column='[year]' derivation='None' name='[none:year:nk]' pivot='key' type='nominal' />",
        ]),
    )
    ws3 = ws_block(
        "Category Revenue & GM", "Category Gross Profit (£) by Year",
        ds_sales_id, "fact_sales (Synthetic)",
        f"[{ds_sales_id}].[none:category:nk]",
        f"[{ds_sales_id}].[sum:gross_profit:qk]",
        "Bar",
        color_field=f"[{ds_sales_id}].[none:category:nk]",
        deps_xml="\n".join([
            dep("[gross_profit]", "real", "measure"),
            dep("[category]", "string", "dimension"),
            f"            <column-instance column='[gross_profit]' derivation='Sum' name='[sum:gross_profit:qk]' pivot='key' type='quantitative' />",
            f"            <column-instance column='[category]' derivation='None' name='[none:category:nk]' pivot='key' type='nominal' />",
        ]),
    )
    ws4 = ws_block(
        "Segment Performance", "Revenue by Customer Segment (£)",
        ds_sales_id, "fact_sales (Synthetic)",
        f"[{ds_sales_id}].[none:customer_segment:nk]",
        f"[{ds_sales_id}].[sum:line_revenue:qk]",
        "Bar",
        color_field=f"[{ds_sales_id}].[none:customer_segment:nk]",
        deps_xml="\n".join([
            dep("[line_revenue]", "real", "measure"),
            dep("[customer_segment]", "string", "dimension"),
            f"            <column-instance column='[line_revenue]' derivation='Sum' name='[sum:line_revenue:qk]' pivot='key' type='quantitative' />",
            f"            <column-instance column='[customer_segment]' derivation='None' name='[none:customer_segment:nk]' pivot='key' type='nominal' />",
        ]),
    )
    ws5 = ws_block(
        "Customer Profit Scatter", "Customer Revenue vs Gross Profit (£)",
        ds_sales_id, "fact_sales (Synthetic)",
        f"[{ds_sales_id}].[sum:gross_profit:qk]",
        f"[{ds_sales_id}].[sum:line_revenue:qk]",
        "Circle",
        color_field=f"[{ds_sales_id}].[none:customer_segment:nk]",
        deps_xml="\n".join([
            dep("[line_revenue]", "real", "measure"),
            dep("[gross_profit]", "real", "measure"),
            dep("[customer_id]", "string", "dimension"),
            dep("[customer_segment]", "string", "dimension"),
            f"            <column-instance column='[line_revenue]' derivation='Sum' name='[sum:line_revenue:qk]' pivot='key' type='quantitative' />",
            f"            <column-instance column='[gross_profit]' derivation='Sum' name='[sum:gross_profit:qk]' pivot='key' type='quantitative' />",
            f"            <column-instance column='[customer_segment]' derivation='None' name='[none:customer_segment:nk]' pivot='key' type='nominal' />",
        ]),
    )
    ws6 = ws_block(
        "Customer Margin by Segment", "Gross Margin % by Category & Segment",
        ds_sales_id, "fact_sales (Synthetic)",
        f"[{ds_sales_id}].[none:category:nk]",
        f"[{ds_sales_id}].[none:customer_segment:nk]",
        "Square",
        color_field=f"[{ds_sales_id}].[usr:Calculation_GM:qk]",
        label_field=f"[{ds_sales_id}].[usr:Calculation_GM:qk]",
        deps_xml="\n".join([
            dep("[line_revenue]", "real", "measure"),
            dep("[gross_profit]", "real", "measure"),
            dep("[category]", "string", "dimension"),
            dep("[customer_segment]", "string", "dimension"),
            dep("[Calculation_GM]", "real", "measure", gm_calc),
            f"            <column-instance column='[Calculation_GM]' derivation='User' name='[usr:Calculation_GM:qk]' pivot='key' type='quantitative' />",
            f"            <column-instance column='[category]' derivation='None' name='[none:category:nk]' pivot='key' type='nominal' />",
            f"            <column-instance column='[customer_segment]' derivation='None' name='[none:customer_segment:nk]' pivot='key' type='nominal' />",
        ]),
    )
    ws7 = ws_block(
        "Pipeline by Stage", "Pipeline Value by Stage & Status (£)",
        ds_pipe_id, "fact_pipeline (Synthetic)",
        f"[{ds_pipe_id}].[sum:weighted_value_gbp:qk]",
        f"[{ds_pipe_id}].[none:stage:nk]",
        "Bar",
        color_field=f"[{ds_pipe_id}].[none:status:nk]",
        deps_xml="\n".join([
            dep("[weighted_value_gbp]", "real", "measure"),
            dep("[stage]", "string", "dimension"),
            dep("[status]", "string", "dimension"),
            f"            <column-instance column='[weighted_value_gbp]' derivation='Sum' name='[sum:weighted_value_gbp:qk]' pivot='key' type='quantitative' />",
            f"            <column-instance column='[stage]' derivation='None' name='[none:stage:nk]' pivot='key' type='nominal' />",
            f"            <column-instance column='[status]' derivation='None' name='[none:status:nk]' pivot='key' type='nominal' />",
        ]),
    )
    ws8 = ws_block(
        "Sales Rep Pipeline", "Sales Rep Performance — Weighted Value (£)",
        ds_pipe_id, "fact_pipeline (Synthetic)",
        f"[{ds_pipe_id}].[none:sales_rep_name:nk]",
        f"[{ds_pipe_id}].[sum:weighted_value_gbp:qk]",
        "Bar",
        color_field=f"[{ds_pipe_id}].[none:status:nk]",
        deps_xml="\n".join([
            dep("[weighted_value_gbp]", "real", "measure"),
            dep("[sales_rep_name]", "string", "dimension"),
            dep("[status]", "string", "dimension"),
            f"            <column-instance column='[weighted_value_gbp]' derivation='Sum' name='[sum:weighted_value_gbp:qk]' pivot='key' type='quantitative' />",
            f"            <column-instance column='[sales_rep_name]' derivation='None' name='[none:sales_rep_name:nk]' pivot='key' type='nominal' />",
            f"            <column-instance column='[status]' derivation='None' name='[none:status:nk]' pivot='key' type='nominal' />",
        ]),
    )
    ws9 = ws_block(
        "Pricing Recommendations", "Est. Annual GP Uplift by Pricing Action (£)",
        ds_price_id, "fact_pricing_recs (Synthetic)",
        f"[{ds_price_id}].[none:recommendation:nk]",
        f"[{ds_price_id}].[sum:est_annual_gp_uplift_gbp:qk]",
        "Bar",
        color_field=f"[{ds_price_id}].[none:category:nk]",
        deps_xml="\n".join([
            dep("[est_annual_gp_uplift_gbp]", "real", "measure"),
            dep("[recommendation]", "string", "dimension"),
            dep("[category]", "string", "dimension"),
            f"            <column-instance column='[est_annual_gp_uplift_gbp]' derivation='Sum' name='[sum:est_annual_gp_uplift_gbp:qk]' pivot='key' type='quantitative' />",
            f"            <column-instance column='[recommendation]' derivation='None' name='[none:recommendation:nk]' pivot='key' type='nominal' />",
            f"            <column-instance column='[category]' derivation='None' name='[none:category:nk]' pivot='key' type='nominal' />",
        ]),
    )
    ws10 = ws_block(
        "SKU Margin Erosion", "SKU-Level Margin Change (bps) by Category",
        ds_price_id, "fact_pricing_recs (Synthetic)",
        f"[{ds_price_id}].[avg:gm_bps_change:qk]",
        f"[{ds_price_id}].[none:category:nk]",
        "Bar",
        color_field=f"[{ds_price_id}].[none:category:nk]",
        deps_xml="\n".join([
            dep("[gm_bps_change]", "real", "measure"),
            dep("[category]", "string", "dimension"),
            f"            <column-instance column='[gm_bps_change]' derivation='Avg' name='[avg:gm_bps_change:qk]' pivot='key' type='quantitative' />",
            f"            <column-instance column='[category]' derivation='None' name='[none:category:nk]' pivot='key' type='nominal' />",
        ]),
    )
    rev_af_calc = "<calculation class='tableau' formula='ZN([actual_revenue_gbp]) + ZN([forecast_revenue_gbp])' />"
    ws11 = ws_block(
        "Weekly Sales Forecast", "Weekly Revenue: Actual vs 12w Forecast (£)",
        ds_fc_id, "fact_forecast (Synthetic)",
        f"[{ds_fc_id}].[usr:Calculation_RevAF:qk]",
        f"[{ds_fc_id}].[twk:week_start:ok]",
        "Line",
        color_field=f"[{ds_fc_id}].[none:series_type:nk]",
        deps_xml="\n".join([
            dep("[actual_revenue_gbp]", "real", "measure"),
            dep("[forecast_revenue_gbp]", "real", "measure"),
            dep("[week_start]", "date", "dimension"),
            dep("[series_type]", "string", "dimension"),
            dep("[Calculation_RevAF]", "real", "measure", rev_af_calc),
            f"            <column-instance column='[Calculation_RevAF]' derivation='User' name='[usr:Calculation_RevAF:qk]' pivot='key' type='quantitative' />",
            f"            <column-instance column='[week_start]' derivation='Week-Trunc' name='[twk:week_start:ok]' pivot='key' type='ordinal' />",
            f"            <column-instance column='[series_type]' derivation='None' name='[none:series_type:nk]' pivot='key' type='nominal' />",
        ]),
    )

    def dashboard_block(name: str, sheets: list[str]) -> str:
        zones = []
        if len(sheets) == 4:
            coords = [
                (0, 8000, 50000, 46000),
                (50000, 8000, 50000, 46000),
                (0, 54000, 50000, 46000),
                (50000, 54000, 50000, 46000),
            ]
        elif len(sheets) == 2:
            coords = [
                (0, 8000, 50000, 92000),
                (50000, 8000, 50000, 92000),
            ]
        else:
            coords = [(0, 8000, 100000, 92000)]

        zones.append(
            f"""          <zone h='8000' id='1' type-v2='text' w='100000' x='0' y='0'>
            <formatted-text>
              <run bold='true' fontcolor='#0f2942' fontsize='16'>{escape(name)}  </run>
              <run fontcolor='#b45309' fontsize='10'>[SYNTHETIC DATA — Independent UK Wholesale Portfolio Project]</run>
            </formatted-text>
          </zone>"""
        )
        for i, (sh, (x, y, w, h)) in enumerate(zip(sheets, coords), start=2):
            zones.append(
                f"""          <zone h='{h}' id='{i}' name={quoteattr(sh)} w='{w}' x='{x}' y='{y}' />"""
            )
        return f"""    <dashboard name={quoteattr(name)}>
      <size maxheight='800' maxwidth='1366' minheight='800' minwidth='1366' />
      <zones>
        <zone h='100000' id='0' type-v2='layout-basic' w='100000' x='0' y='0'>
{chr(10).join(zones)}
        </zone>
      </zones>
    </dashboard>"""

    dashboards_xml = "\n".join([
        dashboard_block("1. Executive Sales Performance", ["Monthly Revenue Trend", "Regional Revenue", "Category Revenue & GM", "Segment Performance"]),
        dashboard_block("2. Customer Profitability", ["Customer Profit Scatter", "Customer Margin by Segment"]),
        dashboard_block("3. Sales Pipeline", ["Pipeline by Stage", "Sales Rep Pipeline"]),
        dashboard_block("4. Pricing & Margin Analysis", ["Pricing Recommendations", "SKU Margin Erosion"]),
        dashboard_block("5. Sales Forecast", ["Weekly Sales Forecast"]),
    ])

    ws_names = [
        "Monthly Revenue Trend", "Regional Revenue", "Category Revenue & GM",
        "Segment Performance", "Customer Profit Scatter", "Customer Margin by Segment",
        "Pipeline by Stage", "Sales Rep Pipeline", "Pricing Recommendations",
        "SKU Margin Erosion", "Weekly Sales Forecast",
    ]
    dash_names = [
        "1. Executive Sales Performance",
        "2. Customer Profitability",
        "3. Sales Pipeline",
        "4. Pricing & Margin Analysis",
        "5. Sales Forecast",
    ]
    ws_windows = [
        f"""    <window class='worksheet' name={quoteattr(w)}>
      <cards>
        <edge name='left'>
          <strip size='160'>
            <card type='pages' />
            <card type='filters' />
            <card type='marks' />
          </strip>
        </edge>
        <edge name='top'>
          <strip size='2147483647'>
            <card type='columns' />
          </strip>
          <strip size='2147483647'>
            <card type='rows' />
          </strip>
          <strip size='31'>
            <card type='title' />
          </strip>
        </edge>
      </cards>
    </window>"""
        for w in ws_names
    ]
    dash_windows = [
        f"""    <window class='dashboard' {'maximized=\'true\' ' if i == 0 else ''}name={quoteattr(d)}>
      <viewpoints />
      <active id='-1' />
      <device-preview />
    </window>"""
        for i, d in enumerate(dash_names)
    ]
    windows_xml = "\n".join(ws_windows + dash_windows)

    xml = f"""<?xml version='1.0' encoding='utf-8' ?>
<workbook original-version='18.1' source-build='2025.2.4 (20252.25.0000.0000)' source-platform='mac' version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>
  <document-format-change-manifest>
    <_.fcp.ObjectModelEncapsulationLegacy.true...ObjectModelEncapsulationLegacy />
    <_.fcp.ObjectModelTableType.true...ObjectModelTableType />
  </document-format-change-manifest>
  <preferences>
    <preference name='ui.encoding.shelf.height' value='24' />
    <preference name='ui.shelf.height' value='26' />
  </preferences>
  <datasources>
{ds_sales}
{ds_pipe}
{ds_price}
{ds_fc}
  </datasources>
  <worksheets>
{chr(10).join([ws1, ws2, ws3, ws4, ws5, ws6, ws7, ws8, ws9, ws10, ws11])}
  </worksheets>
  <dashboards>
{dashboards_xml}
  </dashboards>
  <windows source-height='30'>
{windows_xml}
  </windows>
</workbook>
"""
    return xml


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    xml = build_twb()
    OUT_TWB.write_text(xml, encoding="utf-8")
    # Validate XML parses cleanly
    ET.fromstring(xml)
    print(f"[OK] Native Tableau workbook generated: {OUT_TWB} ({OUT_TWB.stat().st_size / 1024:.1f} KB)")
    print("     Sheets: 11 worksheets | Dashboards: 5 executive dashboards")


if __name__ == "__main__":
    main()
