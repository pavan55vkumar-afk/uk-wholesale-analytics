// Query name: SalesClean
// Combines every weekly sales file and applies the same rules as src/wholesale/pipeline.py:
// de-duplicate, repair from a reliable source, recalculate revenue, then add profit.
let
    Separator = if Text.Contains(ProjectFolder, "\") then "\" else "/",
    Folder_ = Text.Combine({ProjectFolder, "data", "raw", "weekly_sales"}, Separator),
    Files = Table.SelectRows(Folder.Files(Folder_), each Text.StartsWith([Name], "sales_week_") and [Extension] = ".csv"),

    // 1. Import
    Fields = {"invoice_line_id", "order_id", "order_date", "customer_id", "region", "sales_rep_id", "sku", "quantity",
              "list_price", "unit_cost", "discount_pct", "promo_code", "line_revenue"},
    WithData = Table.AddColumn(Files, "Data", each Table.PromoteHeaders(
        Csv.Document([Content], [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]), [PromoteAllScalars = true])),
    WithWeek = Table.AddColumn(WithData, "file_week", each Date.FromText(Text.Middle([Name], 11, 10), [Format = "yyyy-MM-dd"]), type date),
    Expanded = Table.ExpandTableColumn(Table.SelectColumns(WithWeek, {"file_week", "Data"}), "Data", Fields),

    // 2. Types. Files mix 2026-12-14 with 14/12/2026, and 1234.5 with £1,234.50
    Blank = (t) => if t = null or Text.Trim(t) = "" then null else Text.Trim(t),
    ToNumber = (t) => let b = Blank(t) in if b = null then null else Number.FromText(Text.Remove(b, {"£", ",", " "}), "en-GB"),
    ToDate = (t) => let b = Blank(t) in
        if b = null then null
        else if Text.Contains(b, "/") then Date.FromText(b, [Format = "dd/MM/yyyy"])
        else Date.FromText(b, [Format = "yyyy-MM-dd"]),
    ToCode = (t) => let b = Blank(t) in if b = null then null else Text.Upper(b),
    Typed = Table.TransformColumns(Expanded, {
        {"invoice_line_id", ToCode, type text}, {"order_id", ToCode, type text}, {"customer_id", ToCode, type text},
        {"sales_rep_id", ToCode, type text}, {"sku", ToCode, type text}, {"promo_code", ToCode, type text},
        {"order_date", ToDate, type date}, {"quantity", ToNumber, type number}, {"list_price", ToNumber, type number},
        {"unit_cost", ToNumber, type number}, {"discount_pct", ToNumber, type number}, {"line_revenue", ToNumber, type number}}),

    // 3. One row per invoice line, keeping the latest file. Table.Buffer fixes the sort order before Table.Distinct
    Sorted = Table.Buffer(Table.Sort(Typed, {{"file_week", Order.Descending}})),
    OnePerLine = Table.Distinct(Sorted, {"invoice_line_id"}),

    // 4. Blank dates and customers come from other lines on the same order
    ByOrder = Table.Group(OnePerLine, {"order_id"}, {
        {"order_date_any", each List.First(List.RemoveNulls([order_date])), type nullable date},
        {"customer_any", each List.First(List.RemoveNulls([customer_id])), type nullable text}}),
    WithOrder = Table.ExpandTableColumn(Table.NestedJoin(OnePerLine, {"order_id"}, ByOrder, {"order_id"}, "o", JoinKind.LeftOuter),
        "o", {"order_date_any", "customer_any"}),
    FixDate = Table.AddColumn(WithOrder, "date", each List.First(List.RemoveNulls({[order_date], [order_date_any], [file_week]})), type date),
    FixCustomer = Table.AddColumn(FixDate, "customer", each if [customer_id] <> null then [customer_id] else [customer_any], type text),

    // 5. Region and salesperson come from the customer master, category from the product master.
    //    Inner joins drop rows whose customer or SKU does not exist (the Python version lists them in quarantine)
    Customers = Table.SelectColumns(fnMaster("customers"), {"customer_id", "customer_name", "segment", "region", "sales_rep_id"}),
    CustomersRenamed = Table.RenameColumns(Customers, {{"customer_id", "c_id"}, {"region", "c_region"}, {"sales_rep_id", "c_rep"}}),
    Products = Table.RenameColumns(Table.SelectColumns(fnMaster("products"), {"sku", "category"}), {{"sku", "p_sku"}}),
    JoinCustomer = Table.Join(FixCustomer, {"customer"}, CustomersRenamed, {"c_id"}, JoinKind.Inner),
    JoinProduct = Table.Join(JoinCustomer, {"sku"}, Products, {"p_sku"}, JoinKind.Inner),

    // 6. Blank costs come from the supplier price in force on the order date
    Prices = Table.Buffer(Table.Sort(Table.TransformColumns(
        Table.SelectColumns(fnMaster("price_history"), {"effective_date", "sku", "unit_cost"}),
        {{"effective_date", ToDate, type date}, {"unit_cost", ToNumber, type number}}), {{"effective_date", Order.Ascending}})),
    CostOn = (code as text, day as date) => Table.Last(Table.SelectRows(Prices, (p) => p[sku] = code and p[effective_date] <= day))[unit_cost],
    FixCost = Table.AddColumn(JoinProduct, "cost", each if [unit_cost] <> null then [unit_cost] else CostOn([sku], [date]), type number),

    // 7. A blank discount or quantity can be solved from the invoiced revenue
    FixDiscount = Table.AddColumn(FixCost, "discount", each
        if [discount_pct] <> null then [discount_pct]
        else if [quantity] = null or [line_revenue] = null then null
        else List.Max({0, Number.Round(1 - [line_revenue] / ([quantity] * [list_price]), 3)}), type number),
    FixQuantity = Table.AddColumn(FixDiscount, "units", each
        if [quantity] <> null then [quantity]
        else if [line_revenue] = null or [discount] = null then null
        else Number.Round([line_revenue] / ([list_price] * (1 - [discount])), 0), type number),
    Usable = Table.SelectRows(FixQuantity, each [units] <> null and [discount] <> null),

    // 8. Recalculate revenue and add profit
    Revenue = Table.AddColumn(Usable, "revenue", each
        let expected = Number.Round([units] * [list_price] * (1 - [discount]), 2, RoundingMode.ToEven)
        in if [line_revenue] <> null and Number.Abs([line_revenue] - expected) <= 0.02 then [line_revenue] else expected, type number),
    Corrected = Table.AddColumn(Revenue, "revenue_corrected", each [line_revenue] <> null and [line_revenue] <> [revenue], type logical),
    Profit = Table.AddColumn(Corrected, "gross_profit", each Number.Round([revenue] - [units] * [cost], 2), type number),
    WeekStart = Table.AddColumn(Profit, "week_start", each Date.StartOfWeek([date], Day.Monday), type date),
    MonthStart = Table.AddColumn(WeekStart, "month_start", each Date.StartOfMonth([date]), type date),

    Final = Table.SelectColumns(MonthStart, {"invoice_line_id", "order_id", "date", "week_start", "month_start", "customer", "customer_name",
        "segment", "c_region", "c_rep", "sku", "category", "units", "list_price", "cost", "discount", "promo_code", "revenue",
        "gross_profit", "revenue_corrected"}),
    Renamed = Table.RenameColumns(Final, {{"customer", "customer_id"}, {"c_region", "region"}, {"c_rep", "sales_rep_id"}})
in
    Renamed
