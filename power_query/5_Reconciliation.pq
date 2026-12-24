// Query name: Reconciliation
// Proves the Power Query result agrees with the Python pipeline. Every difference should be 0.
let
    Separator = if Text.Contains(ProjectFolder, "\") then "\" else "/",
    Path = Text.Combine({ProjectFolder, "data", "processed", "control_totals.csv"}, Separator),
    Control = Table.PromoteHeaders(Csv.Document(File.Contents(Path), [Delimiter = ",", Encoding = 65001]), [PromoteAllScalars = true]),
    Python = Table.TransformColumns(Control, {{"python_total", each Number.FromText(_, "en-GB"), type number}}),
    Sales = Table.Buffer(Table.SelectColumns(SalesClean, {"revenue", "gross_profit"})),
    Mine = [invoice_lines = Table.RowCount(Sales), revenue_gbp = List.Sum(Sales[revenue]), gross_profit_gbp = List.Sum(Sales[gross_profit])],
    Added = Table.AddColumn(Python, "power_query_total", each Number.Round(Record.Field(Mine, [measure]), 2), type number),
    Difference = Table.AddColumn(Added, "difference", each Number.Round([power_query_total] - [python_total], 2), type number)
in
    Difference
