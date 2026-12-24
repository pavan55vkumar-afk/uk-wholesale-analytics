// ============================================================================
// Power Query (M) — Weekly Wholesale Sales Batch Ingestion & Cleaning
// Thames & Shire Wholesale Ltd (SYNTHETIC Independent Portfolio Project)
//
// Usage: In Excel (Data > Get Data > From Other Sources > Blank Query) or
// Power BI Desktop, paste this script into the Advanced Editor and update
// FolderPath to your local data/raw/weekly_batches directory.
// ============================================================================
let
    // 1. Point to weekly raw CSV drop folder
    FolderPath = "C:\Projects\uk-wholesale-analytics\data\raw\weekly_batches",
    Source = Folder.Files(FolderPath),
    CsvOnly = Table.SelectRows(Source, each Text.EndsWith(Text.Lower([Name]), ".csv")),

    // 2. Parse each CSV with explicit column handling & attach source filename
    ReadCsv = Table.AddColumn(CsvOnly, "Data", each
        let
            Parsed = Csv.Document([Content], [Delimiter=",", Columns=18, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
            Promoted = Table.PromoteHeaders(Parsed, [PromoteAllScalars=true])
        in
            Promoted
    ),
    KeepFile = Table.SelectColumns(ReadCsv, {"Name", "Data"}),
    Expanded = Table.ExpandTableColumn(KeepFile, "Data", {
        "invoice_line_id","order_id","order_date","customer_id","customer_segment",
        "region","sales_rep_id","sku","category","quantity","list_price",
        "unit_price","unit_cost","discount_pct","promo_code","line_revenue",
        "payment_terms_days","data_source"
    }),
    RenamedFile = Table.RenameColumns(Expanded, {{"Name", "source_file"}}),

    // 3. Enforce strong data types
    Typed = Table.TransformColumnTypes(RenamedFile, {
        {"order_date", type date}, {"quantity", Int64.Type},
        {"list_price", type number}, {"unit_price", type number},
        {"unit_cost", type number}, {"discount_pct", type number},
        {"line_revenue", type number}, {"payment_terms_days", Int64.Type}
    }),

    // 4. Standardize casing & trim whitespace (fixes injected formatting glitches)
    TrimmedReg = Table.TransformColumns(Typed, {
        {"region", each if _ = null then null else Text.Proper(Text.Trim(_)), type text},
        {"customer_segment", each if _ = null then null else Text.Proper(Text.Trim(_)), type text},
        {"promo_code", each if _ = null then "" else Text.Trim(_), type text}
    }),
    FixAndCase = Table.ReplaceValue(TrimmedReg, " And ", " & ", Replacer.ReplaceText, {"region", "customer_segment"}),

    // 5. Deduplicate by invoice_line_id (matches Python ETL deduplication step)
    Deduped = Table.Distinct(FixAndCase, {"invoice_line_id"}),

    // 6. Impute null discount_pct to 0.0
    ImputedDisc = Table.ReplaceValue(Deduped, null, 0.0, Replacer.ReplaceValue, {"discount_pct"}),

    // 7. Recalculate validated line revenue & flag raw discrepancies > £0.02
    AddExpectedRev = Table.AddColumn(ImputedDisc, "expected_line_revenue", each
        Number.Round([quantity] * [unit_price] * (1 - [discount_pct]), 2), type number),
    AddRevFlag = Table.AddColumn(AddExpectedRev, "revenue_validation_flag", each
        Number.Abs([line_revenue] - [expected_line_revenue]) > 0.02, type logical),

    // 8. Calculate COGS, Gross Profit, Gross Margin %, and Anomaly Flag
    AddCOGS = Table.AddColumn(AddRevFlag, "cogs", each
        if [unit_cost] = null then null else Number.Round([quantity] * [unit_cost], 2), type number),
    AddGP = Table.AddColumn(AddCOGS, "gross_profit", each
        if [cogs] = null then null else Number.Round([expected_line_revenue] - [cogs], 2), type number),
    AddGM = Table.AddColumn(AddGP, "gross_margin_pct", each
        if [expected_line_revenue] = 0 or [gross_profit] = null then 0
        else Number.Round([gross_profit] / [expected_line_revenue], 4), type number),
    AddUnusual = Table.AddColumn(AddGM, "is_unusual_transaction", each
        [quantity] < 0 or [discount_pct] > 0.25 or ([quantity] > 0 and [gross_margin_pct] < 0.02) or [revenue_validation_flag],
        type logical),

    // 9. Add reporting calendar columns
    AddYear = Table.AddColumn(AddUnusual, "year", each Date.Year([order_date]), Int64.Type),
    AddMonthStart = Table.AddColumn(AddYear, "month_start", each Date.StartOfMonth([order_date]), type date)
in
    AddMonthStart
