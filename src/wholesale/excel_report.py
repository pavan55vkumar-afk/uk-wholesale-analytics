"""Weekly Excel report. The summary is live: change the week in one cell and every figure recalculates."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import xlsxwriter

from . import config as cfg
from .pipeline import Result

WEEKS_OF_DATA = 78  # lets any of the last 13 weeks show its own 13-week trend with last year alongside
NAVY, INK, MUTED, PALE, LINE = "#17375E", "#1B2733", "#5B6B7A", "#EEF2F6", "#D5DCE3"

DATA_SQL = """
WITH t AS (
    SELECT d.week_start, m.region, m.category, SUM(m.target_revenue_gbp * d.weight) AS target
    FROM target_day d JOIN fact_target m USING (month_start) GROUP BY 1, 2, 3
), s AS (
    SELECT week_start, region, category, SUM(line_revenue) AS revenue, SUM(gross_profit) AS gross_profit FROM v_sales GROUP BY 1, 2, 3
)
SELECT t.week_start, t.region, t.category, COALESCE(s.revenue, 0) AS revenue, COALESCE(s.gross_profit, 0) AS gross_profit, t.target
FROM t LEFT JOIN s USING (week_start, region, category)
WHERE t.week_start BETWEEN :first AND :last ORDER BY 1, 2, 3"""
ACTIONS = {"Quantity": "Confirm the quantity with the branch", "Price": "Correct the price and re-invoice", "Cost": "Check the supplier invoice",
           "Discount": "Ask the salesperson for sign-off", "Large": "Check the return paperwork"}


def commentary(d: pd.DataFrame, week: pd.Timestamp) -> list[str]:
    """Plain-English variance notes written from the numbers."""
    now, prev, ly = (d[d.week_start == w] for w in (week, week - pd.Timedelta(days=7), week - pd.Timedelta(days=364)))
    rev, target, last = now.revenue.sum(), now.target.sum(), ly.revenue.sum()
    gm, gm_ly = now.gross_profit.sum() / rev, ly.gross_profit.sum() / last

    def move(a, b):
        return f"{'up' if a >= b else 'down'} {abs(a / b - 1):.1%}"

    out = [f"Revenue was £{rev:,.0f}, {move(rev, prev.revenue.sum())} on the week before and {move(rev, last)} on the same week last year. "
           f"That is {rev / target:.0%} of target (£{abs(rev - target):,.0f} {'above' if rev >= target else 'below'})."]
    reg = (now.groupby("region").revenue.sum() - now.groupby("region").target.sum()).sort_values()
    best, worst = reg.index[-1], reg.index[0]
    if reg.iloc[0] >= 0:
        out.append(f"Every region beat its target. {best} was furthest ahead (£{reg.iloc[-1]:,.0f}).")
    elif reg.iloc[-1] < 0:
        out.append(f"Every region missed its target. {worst} was furthest behind (£{-reg.iloc[0]:,.0f}).")
    else:
        out.append(f"{best} was furthest ahead of target (£{reg.iloc[-1]:,.0f} above) and {worst} was furthest behind (£{-reg.iloc[0]:,.0f} below).")
    c = pd.DataFrame({"r1": now.groupby("category").revenue.sum(), "g1": now.groupby("category").gross_profit.sum(),
                      "r0": ly.groupby("category").revenue.sum(), "g0": ly.groupby("category").gross_profit.sum()})
    bps = ((c.g1 / c.r1 - c.g0 / c.r0) * 1e4).sort_values()
    out.append(f"Gross margin was {gm:.1%} against {gm_ly:.1%} a year ago. The biggest margin fall was in {bps.index[0]} ({bps.iloc[0]:+,.0f} basis points).")
    return out


def write(con: sqlite3.Connection, res: Result, marts: dict[str, pd.DataFrame], week: pd.Timestamp) -> Path:
    first = week - pd.Timedelta(days=7 * (WEEKS_OF_DATA - 1))
    d = pd.read_sql_query(DATA_SQL, con, params={"first": str(first.date()), "last": str(week.date())}, parse_dates=["week_start"])
    regions, categories = sorted(d.region.unique()), sorted(d.category.unique())
    cfg.EXCEL_DIR.mkdir(parents=True, exist_ok=True)
    out = cfg.EXCEL_DIR / f"weekly_sales_report_{week:%Y-%m-%d}.xlsx"
    wb = xlsxwriter.Workbook(out, {"default_date_format": "dd mmm yyyy", "nan_inf_to_errors": False})
    wb.set_calc_mode("auto")

    def f(**k):
        return wb.add_format({"font_name": "Arial", "font_size": 10, "font_color": INK, "valign": "vcenter", **k})

    text, muted, wrap = f(), f(font_color=MUTED, font_size=9), f(text_wrap=True, valign="top")
    head = f(bold=True, font_color="white", bg_color=NAVY, text_wrap=True, border=1, border_color=NAVY)
    head_r = f(bold=True, font_color="white", bg_color=NAVY, text_wrap=True, align="right", border=1, border_color=NAVY)
    title, section = f(bold=True, font_size=16), f(bold=True, font_size=11, font_color=NAVY)
    line = dict(bottom=1, bottom_color=LINE)
    cell, gbp, pct = f(**line), f(num_format="£#,##0;-£#,##0;-", **line), f(num_format="0.0%", **line)
    chg, date = f(num_format="+0.0%;-0.0%;0.0%", **line), f(num_format="dd mmm yyyy", align="left", **line)
    tot = dict(bold=True, top=1, bottom=1, bg_color=PALE)
    t_cell, t_gbp, t_pct, t_chg = f(**tot), f(num_format="£#,##0;-£#,##0;-", **tot), f(num_format="0.0%", **tot), f(num_format="+0.0%;-0.0%;0.0%", **tot)
    k_label, k_gbp = f(font_color=MUTED, font_size=9, bg_color=PALE), f(bold=True, font_size=16, num_format="£#,##0", bg_color=PALE, align="left")
    k_pct = f(bold=True, font_size=16, num_format="0.0%", bg_color=PALE, align="left")
    k_chg = f(bold=True, font_size=16, num_format="+0.0%;-0.0%;0.0%", bg_color=PALE, align="left")
    entry = f(bold=True, font_color="#0000FF", bg_color="#FFFF00", num_format="dd mmm yyyy", align="left", border=1, border_color=LINE)

    ws, cu, ex, pr, dq, da, no = (wb.add_worksheet(n) for n in
                                  ("Summary", "Customers to call", "Review list", "Price actions", "Data quality", "Data", "Notes"))
    for s in (ws, cu, ex, pr, dq, no):
        s.hide_gridlines(2)
        s.set_landscape()
        s.fit_to_pages(1, 0)
        s.set_paper(9)

    # --- Data -----------------------------------------------------------------
    n = len(d)
    da.set_column("A:A", 13, text); da.set_column("B:C", 25, text); da.set_column("D:F", 14, text)
    da.add_table(0, 0, n, 5, {"name": "SalesData", "style": "Table Style Light 1", "columns": [
        {"header": "Week starting", "format": f(num_format="dd mmm yyyy", align="left")}, {"header": "Region"}, {"header": "Category"},
        {"header": "Revenue", "format": f(num_format="£#,##0.00")}, {"header": "Gross profit", "format": f(num_format="£#,##0.00")},
        {"header": "Target", "format": f(num_format="£#,##0.00")}]})
    for i, r in enumerate(d.itertuples(index=False), 1):
        da.write_datetime(i, 0, r.week_start.to_pydatetime(), f(num_format="dd mmm yyyy", align="left") if i == 1 else None)
        da.write_row(i, 1, [r.region, r.category, round(r.revenue, 2), round(r.gross_profit, 2), round(r.target, 2)])
    da.freeze_panes(1, 0)
    rng = {c: f"Data!${c}$2:${c}${n + 1}" for c in "ABCDEF"}
    col = {"D": "revenue", "E": "gross_profit", "F": "target"}

    def sumifs(c: str, wk: str, w: pd.Timestamp, by: str | None = None, ref: str = "", member: str = ""):
        """A SUMIFS formula plus the value Excel will calculate, so previews show numbers too."""
        m = d.week_start == w
        extra = ""
        if by:
            m &= d["region" if by == "B" else "category"] == member
            extra = f",{rng[by]},{ref}"
        return f"SUMIFS({rng[c]},{rng['A']},{wk}{extra})", float(d.loc[m, col[c]].sum())

    # --- Summary --------------------------------------------------------------
    ws.set_column("A:A", 27, text); ws.set_column("B:I", 13.5, text)
    ws.write("A1", f"{cfg.COMPANY}: weekly sales report", title); ws.set_row(0, 26)
    ws.write("A2", cfg.NOTICE, muted)
    ws.write("A4", "Week starting (choose here)", f(bold=True)); ws.write_datetime("B4", week.to_pydatetime(), entry)
    weeks_list = list(dict.fromkeys(d.week_start))[-13:][::-1]
    no.set_column("H:H", 14, None, {"hidden": True})
    for i, w in enumerate(weeks_list):
        no.write_datetime(i, 7, w.to_pydatetime(), f(num_format="dd mmm yyyy"))
    ws.data_validation("B4", {"validate": "list", "source": f"=Notes!$H$1:$H${len(weeks_list)}"})
    ws.write("C4", "Pick any of the last 13 weeks. Every figure and chart on this page updates.", muted)
    W, P, L = "$B$4", "$B$4-7", "$B$4-364"
    w0, w1, w2 = week, week - pd.Timedelta(days=7), week - pd.Timedelta(days=364)
    (r, rv), (g, gv), (t, tv) = (sumifs(c, W, w0) for c in "DEF")
    (rp, rpv), (rl, rlv), (gl, glv) = sumifs("D", P, w1), sumifs("D", L, w2), sumifs("E", L, w2)
    cards = [("Revenue", f"={r}", k_gbp, rv), ("Gross profit", f"={g}", k_gbp, gv), ("Gross margin", f"=IFERROR({g}/{r},0)", k_pct, gv / rv),
             ("Against target", f"=IFERROR({r}/{t}-1,0)", k_chg, rv / tv - 1), ("On week before", f"=IFERROR({r}/{rp}-1,0)", k_chg, rv / rpv - 1),
             ("On same week last year", f"=IFERROR({r}/{rl}-1,0)", k_chg, rv / rlv - 1)]
    ws.set_row(6, 26)
    for i, (label, formula, fmt, value) in enumerate(cards):
        c = [0, 1, 3, 4, 6, 7][i]
        if c in (1, 4, 7):
            ws.merge_range(5, c, 5, c + 1, label, k_label); ws.merge_range(6, c, 6, c + 1, "", fmt)
        else:
            ws.write(5, c, label, k_label)
        ws.write_formula(6, c, formula, fmt, value)
    ws.write("A9", f"What happened (week starting {week:%d %b %Y})", section)
    for i, note in enumerate(commentary(d, week)):
        ws.merge_range(9 + i, 0, 9 + i, 8, note, wrap); ws.set_row(9 + i, 28 if i == 0 else 16)

    def block(top: int, heading: str, by: str, members: list[str]):
        ws.write(top, 0, heading, section)
        ws.write(top + 1, 0, "Region" if by == "B" else "Category", head)
        for j, h in enumerate(["Revenue", "Target", "Variance", "Against target", "On week before", "On last year", "Gross margin", "Margin last year"], 1):
            ws.write(top + 1, j, h, head_r)
        ws.set_row(top + 1, 28)
        start = top + 2
        for i, m in enumerate([*members, "Total"]):
            row, x, last = start + i, start + i + 1, i == len(members)
            F = (t_cell, t_gbp, t_pct, t_chg) if last else (cell, gbp, pct, chg)
            args = () if last else (by, f"$A{x}", m)
            (a, av), (b, bv), (p, pv), (l_, lv), (e, ev), (el, elv) = (
                sumifs("D", W, w0, *args), sumifs("F", W, w0, *args), sumifs("D", P, w1, *args), sumifs("D", L, w2, *args),
                sumifs("E", W, w0, *args), sumifs("E", L, w2, *args))
            if last:  # totals add up the rows above so the table visibly reconciles
                a, b = f"SUM(B{start + 1}:B{row})", f"SUM(C{start + 1}:C{row})"
            ws.write(row, 0, m, F[0])
            ws.write_formula(row, 1, f"={a}", F[1], av); ws.write_formula(row, 2, f"={b}", F[1], bv)
            ws.write_formula(row, 3, f"=B{x}-C{x}", F[1], av - bv)
            ws.write_formula(row, 4, f"=IFERROR(B{x}/C{x}-1,0)", F[3], av / bv - 1)
            ws.write_formula(row, 5, f"=IFERROR(B{x}/{p}-1,0)", F[3], av / pv - 1)
            ws.write_formula(row, 6, f"=IFERROR(B{x}/{l_}-1,0)", F[3], av / lv - 1)
            ws.write_formula(row, 7, f"=IFERROR({e}/B{x},0)", F[2], ev / av)
            ws.write_formula(row, 8, f"=IFERROR({el}/{l_},0)", F[2], elv / lv)
        end = start + len(members)
        ws.conditional_format(start, 4, end, 6, {"type": "cell", "criteria": "<", "value": 0, "format": wb.add_format({"font_color": "#B23A24"})})
        ws.conditional_format(start, 3, end - 1, 3, {"type": "data_bar", "bar_solid": True, "bar_color": "#A9D6D0", "bar_negative_color": "#EBB9AE"})
        return end

    end = block(13, "By region", "B", regions)
    end = block(end + 2, "By category", "C", categories)

    # 13-week trend, driven by the chosen week
    top = end + 2
    ws.write(top, 0, "Last 13 weeks", section)
    for j, h in enumerate(["Week starting", "Revenue", "Target", "Last year", "Gross margin"]):
        ws.write(top + 1, j, h, head if j == 0 else head_r)
    for i in range(13):
        row, back = top + 2 + i, 7 * (12 - i)
        wk = f"$A{row + 1}"
        wd = week - pd.Timedelta(days=back)
        ws.write_formula(row, 0, f"=$B$4-{back}", date, (wd - pd.Timestamp("1899-12-30")).days)
        (a, av), (b, bv), (l_, lv), (e, ev) = (sumifs("D", wk, wd), sumifs("F", wk, wd), sumifs("D", f"{wk}-364", wd - pd.Timedelta(days=364)), sumifs("E", wk, wd))
        ws.write_formula(row, 1, f"={a}", gbp, av); ws.write_formula(row, 2, f"={b}", gbp, bv)
        ws.write_formula(row, 3, f'={l_}', gbp, lv); ws.write_formula(row, 4, f"=IFERROR({e}/B{row + 1},0)", pct, ev / av)
    chart = wb.add_chart({"type": "column"})
    cats = ["Summary", top + 2, 0, top + 14, 0]
    chart.add_series({"name": "Revenue", "categories": cats, "values": ["Summary", top + 2, 1, top + 14, 1], "fill": {"color": "#2B63A6"}, "gap": 45})
    ln = wb.add_chart({"type": "line"})
    ln.add_series({"name": "Target", "categories": cats, "values": ["Summary", top + 2, 2, top + 14, 2], "line": {"color": "#E09F3E", "width": 2.25}})
    ln.add_series({"name": "Last year", "categories": cats, "values": ["Summary", top + 2, 3, top + 14, 3], "line": {"color": "#8494A3", "width": 1.5, "dash_type": "dash"}})
    chart.combine(ln)
    axis = {"name": "Arial", "size": 9, "color": MUTED}
    chart.set_title({"name": "Revenue against target and last year", "name_font": {"name": "Arial", "size": 11, "color": INK}, "overlay": False})
    chart.set_x_axis({"num_format": "dd mmm", "num_font": axis, "line": {"color": LINE}, "text_axis": True})
    chart.set_y_axis({"num_format": "£#,##0,K", "num_font": axis, "major_gridlines": {"visible": True, "line": {"color": "#E6EAEE"}}, "line": {"none": True}, "min": 0})
    chart.set_legend({"position": "bottom", "font": axis}); chart.set_size({"width": 430, "height": 300}); chart.set_chartarea({"border": {"none": True}})
    ws.insert_chart(top + 1, 5, chart, {"x_offset": 12})
    ws.print_area(0, 0, top + 17, 8)

    # --- Lists ----------------------------------------------------------------
    def table(s, heading, note, df, cols, widths):
        s.write(0, 0, heading, title); s.set_row(0, 26); s.write(1, 0, note, muted)
        for j, ((name, fmt), width) in enumerate(zip(cols, widths)):
            s.set_column(j, j, width, text)
            s.write(3, j, name, head if fmt in (cell, date) else head_r)
        for i, r in enumerate(df.itertuples(index=False), 4):
            for j, v in enumerate(r):
                s.write(i, j, None if pd.isna(v) else v, cols[j][1])
        s.freeze_panes(4, 0)
        if len(df):
            s.autofilter(3, 0, 3 + len(df), len(cols) - 1)
        s.repeat_rows(3)

    whole, num1 = f(num_format="#,##0", **line), f(num_format="0.0", **line)
    names = marts["mart_customer"][["customer_id", "customer_name"]]
    reps = marts["mart_rep"][["sales_rep_id", "sales_rep_name"]]
    c = marts["mart_customer"].merge(reps, on="sales_rep_id").query("status in ['At risk', 'Inactive']").sort_values("last_52w_revenue", ascending=False)
    c = c.assign(last_order=pd.to_datetime(c.last_order))
    table(cu, "Customers to call", "Customers who have gone quiet compared with their own ordering rhythm, largest first.",
          c[["customer_name", "sales_rep_name", "region", "status", "last_order", "days_since_order", "avg_gap_days", "last_52w_revenue"]],
          [("Customer", cell), ("Salesperson", cell), ("Region", cell), ("Status", cell), ("Last order", date), ("Days since order", whole),
           ("Usual gap (days)", num1), ("Yearly revenue at stake", gbp)], [32, 19, 24, 11, 14, 12, 12, 16])
    e = res.exceptions[res.exceptions.order_date.between(week, week + pd.Timedelta(days=6))].merge(names, on="customer_id", how="left").merge(reps, on="sales_rep_id")
    e = e.assign(action=[next(v for k, v in ACTIONS.items() if r.startswith(k)) for r in e.rule]) if len(e) else e.assign(action=[])
    table(ex, "Transactions to review", f"Unusual lines this week: {len(e)}. They stay in the figures until someone confirms or corrects them.",
          e[["rule", "invoice_line_id", "order_date", "customer_name", "sales_rep_name", "sku", "quantity", "discount_pct", "line_revenue", "exposure_gbp", "action"]],
          [("Why it was flagged", cell), ("Invoice line", cell), ("Date", date), ("Customer", cell), ("Salesperson", cell), ("SKU", cell),
           ("Quantity", whole), ("Discount", pct), ("Revenue", gbp), ("Value at stake", gbp), ("What to do", cell)], [38, 14, 13, 32, 18, 10, 10, 10, 11, 12, 34])
    p = marts["mart_sku"].query("recommended_increase > 0")
    table(pr, "Price actions", "Products whose cost has outrun price. Gains assume volume falls 1% (or 2%) for every 1% on price: test before rolling out.",
          p[["product_name", "category", "gross_margin", "margin_change_bps", "cost_inflation", "price_increase", "recommended_increase",
             "break_even_volume_loss", "gp_impact_base", "gp_impact_cautious", "recommendation"]],
          [("Product", cell), ("Category", cell), ("Margin this year", pct), ("Change (basis points)", whole), ("Cost since Jan 2024", chg), ("Price since Jan 2024", chg),
           ("Suggested rise", chg), ("Volume we could lose", pct), ("Yearly gain (1%)", gbp), ("Yearly gain (2%)", gbp), ("Action", cell)],
          [34, 23, 11, 12, 12, 12, 11, 12, 12, 12, 34])
    table(dq, "Data quality", "What the pipeline found and fixed across all files loaded so far.", res.audit, [("Step", cell), ("Check", cell), ("Rows", whole)], [18, 58, 12])

    notes = [cfg.NOTICE, "The yellow cell on Summary is the only input. Choose a week and the page recalculates from the Data sheet.",
             "The written commentary, customer, review and price sheets describe the week the report was made for and do not change with the yellow cell.",
             "Targets are last year's sales plus 6%, set before the year began. Each month's target is spread over its days in the shape of last year's sales.",
             "Last year means the same weekday 364 days earlier, so each week compares with a full Monday-to-Sunday week.",
             "Gross margin is revenue less product cost, divided by revenue. It excludes delivery and overheads.",
             f"Made by the Python pipeline in this repository from {res.audit.rows.iloc[0]} weekly sales files."]
    no.set_column("A:A", 110, text); no.write(0, 0, "Notes", title)
    for i, x in enumerate(notes, 2):
        no.write(i, 0, x, wrap); no.set_row(i, 30)
    ws.activate()
    wb.close()
    return out
