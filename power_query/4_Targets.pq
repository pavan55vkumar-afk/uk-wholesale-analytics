// Query name: Targets
// Reads the monthly targets on their own. Power Query's privacy rules block a query that both opens a file and joins it to another query.
let
    Raw = Table.SelectColumns(fnMaster("targets"), {"month_start", "region", "category", "target_revenue_gbp", "target_margin_pct"}),
    Typed = Table.TransformColumns(Raw, {
        {"month_start", each Date.FromText(_, [Format = "yyyy-MM-dd"]), type date},
        {"target_revenue_gbp", each Number.FromText(_, "en-GB"), type number},
        {"target_margin_pct", each Number.FromText(_, "en-GB"), type number}})
in
    Typed
