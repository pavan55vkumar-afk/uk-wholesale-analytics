// ============================================================================
// Power Query (M) — Merge Cleaned Monthly Actuals with Budget Targets & KPIs
// Thames & Shire Wholesale Ltd (SYNTHETIC Independent Portfolio Project)
// ============================================================================
let
    // Assumes `clean_weekly_sales` and `fact_targets` queries exist in the workbook
    SalesGrouped = Table.Group(clean_weekly_sales, {"month_start", "region", "customer_segment"}, {
        {"actual_revenue_gbp", each List.Sum([expected_line_revenue]), type number},
        {"gross_profit_gbp", each List.Sum([gross_profit]), type number},
        {"total_orders", each List.Count(List.Distinct([order_id])), Int64.Type},
        {"avg_discount_pct", each List.Average([discount_pct]), type number}
    }),
    TargetsTyped = Table.TransformColumnTypes(fact_targets, {
        {"month_start", type date}, {"target_revenue_gbp", type number}, {"target_gross_margin_pct", type number}
    }),
    Merged = Table.NestedJoin(
        SalesGrouped, {"month_start", "region", "customer_segment"},
        TargetsTyped, {"month_start", "region", "customer_segment"},
        "Targets", JoinKind.LeftOuter
    ),
    Expanded = Table.ExpandTableColumn(Merged, "Targets", {"target_revenue_gbp", "target_gross_margin_pct"}),
    AddVariance = Table.AddColumn(Expanded, "revenue_variance_gbp", each
        Number.Round([actual_revenue_gbp] - [target_revenue_gbp], 2), type number),
    AddAttainment = Table.AddColumn(AddVariance, "target_attainment_pct", each
        Number.Round([actual_revenue_gbp] / [target_revenue_gbp], 4), type number),
    AddGM = Table.AddColumn(AddAttainment, "gross_margin_pct", each
        Number.Round([gross_profit_gbp] / [actual_revenue_gbp], 4), type number),
    AddAOV = Table.AddColumn(AddGM, "avg_order_value_gbp", each
        Number.Round([actual_revenue_gbp] / [total_orders], 2), type number)
in
    AddAOV
