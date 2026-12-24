// Query name: MonthlyTargets
// Monthly revenue and margin against target by region and category. Load this one to a sheet and build a PivotTable on it.
let
    Actual = Table.Group(SalesClean, {"month_start", "region", "category"}, {
        {"revenue", each List.Sum([revenue]), type number},
        {"gross_profit", each List.Sum([gross_profit]), type number},
        {"orders", each List.Count(List.Distinct([order_id])), Int64.Type}}),
    TargetRaw = Table.SelectColumns(fnMaster("targets"), {"month_start", "region", "category", "target_revenue_gbp", "target_margin_pct"}),
    Target = Table.TransformColumns(TargetRaw, {
        {"month_start", each Date.FromText(_, [Format = "yyyy-MM-dd"]), type date},
        {"target_revenue_gbp", each Number.FromText(_, "en-GB"), type number},
        {"target_margin_pct", each Number.FromText(_, "en-GB"), type number}}),
    Keys = {"month_start", "region", "category"},
    Joined = Table.NestedJoin(Actual, Keys, Target, Keys, "t", JoinKind.LeftOuter),
    Expanded = Table.ExpandTableColumn(Joined, "t", {"target_revenue_gbp", "target_margin_pct"}),
    Variance = Table.AddColumn(Expanded, "variance_gbp", each [revenue] - [target_revenue_gbp], type number),
    Margin = Table.AddColumn(Variance, "gross_margin_pct", each [gross_profit] / [revenue], type number),
    Sorted = Table.Sort(Margin, {{"month_start", Order.Ascending}, {"region", Order.Ascending}, {"category", Order.Ascending}})
in
    Sorted
