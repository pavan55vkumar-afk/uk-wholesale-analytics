// Query name: fnMaster
// Reads one master-data file, for example fnMaster("customers").
(TableName as text) as table =>
let
    Separator = if Text.Contains(ProjectFolder, "\") then "\" else "/",
    Path = Text.Combine({ProjectFolder, "data", "raw", "master", TableName & ".csv"}, Separator),
    Parsed = Csv.Document(File.Contents(Path), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Parsed, [PromoteAllScalars = true])
in
    Promoted
