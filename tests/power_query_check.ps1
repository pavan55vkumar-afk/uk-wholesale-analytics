# Runs the scripts in power_query/ on Microsoft's own Power Query engine and compares the totals with Python.
# Needs Windows and Windows PowerShell 5.1. The engine comes from Microsoft's Power Query SDK on NuGet.
param([string]$Project = (Resolve-Path "$PSScriptRoot\..").Path, [string]$SdkVersion = "2.160.2")
$ErrorActionPreference = "Stop"

$sdk = Join-Path $env:TEMP "powerquery-sdk-$SdkVersion"
if (-not (Test-Path "$sdk\tools\PQTest.exe")) {
    $url = "https://api.nuget.org/v3-flatcontainer/microsoft.powerquery.sdktools/$SdkVersion/microsoft.powerquery.sdktools.$SdkVersion.nupkg"
    [Net.ServicePointManager]::SecurityProtocol = "Tls12"
    (New-Object Net.WebClient).DownloadFile($url, "$sdk.zip")
    Expand-Archive "$sdk.zip" $sdk -Force
}
Add-Type -Path "$sdk\tools\Microsoft.Data.Mashup.dll"
[Microsoft.Data.Mashup.MashupConnection]::SetProcessContainerDirectory("$sdk\tools\Mashup", $false)

# Join the files into one document, using the query name on the first line of each
$document = "section Main;`n"
foreach ($file in Get-ChildItem "$Project\power_query\*.pq" | Sort-Object Name) {
    $code = Get-Content $file.FullName -Raw -Encoding UTF8
    $name = [regex]::Match($code, "Query name: (\w+)").Groups[1].Value
    if ($name -eq "ProjectFolder") { $code = '"' + $Project + '"' }
    $document += "shared $name = $($code.Trim());`n"
}

$settings = New-Object "System.Collections.Generic.Dictionary[Microsoft.Data.Mashup.DataSource,Microsoft.Data.Mashup.DataSourceSetting]"
function Allow($kind, $path) {
    $setting = [Microsoft.Data.Mashup.DataSourceSetting]::CreateWindowsCredential().SetPrivacySetting("Organizational")
    $settings.Add((New-Object Microsoft.Data.Mashup.DataSource $kind, $path), $setting)
}
Allow "Folder" "$Project\data\raw\weekly_sales"
Get-ChildItem "$Project\data\raw\master\*.csv" | ForEach-Object { Allow "File" $_.FullName }
Allow "File" "$Project\data\processed\control_totals.csv"

function Read-Query($name) {
    $builder = New-Object Microsoft.Data.Mashup.MashupConnectionStringBuilder
    $builder.set_Mashup($document)
    $builder.set_Location($name)
    $builder.set_DataSourceSettings([Microsoft.Data.Mashup.DataSourceSettings]::Create($settings))
    $connection = New-Object Microsoft.Data.Mashup.MashupConnection $builder.ConnectionString
    $connection.Open()
    $command = $connection.CreateCommand()
    $command.CommandText = $name
    $command.CommandType = "TableDirect"
    $command.CommandTimeout = 900
    $reader = $command.ExecuteReader()
    while ($reader.Read()) {
        $row = [ordered]@{}
        for ($i = 0; $i -lt $reader.FieldCount; $i++) { $row[$reader.GetName($i)] = $reader.GetValue($i) }
        [pscustomobject]$row
    }
    $reader.Close()
    $connection.Close()
}

$totals = @(Read-Query "Reconciliation")
$totals | Format-Table -AutoSize | Out-String | Write-Host
if ($totals.Count -ne 3) { throw "Expected 3 totals, got $($totals.Count)" }
if ($totals | Where-Object { [math]::Abs([double]$_.difference) -gt 0.01 }) { throw "Power Query and Python do not agree" }

# The monthly sheet must carry the same revenue, and every target exactly once
$monthly = @(Read-Query "MonthlyTargets")
$revenue = 0.0; $target = 0.0; $expectedTarget = 0.0
foreach ($row in $monthly) {
    $revenue += [double]$row.revenue
    if ($row.target_revenue_gbp -isnot [DBNull]) { $target += [double]$row.target_revenue_gbp }
}
Import-Csv "$Project\data\raw\master\targets.csv" | ForEach-Object { $expectedTarget += [double]$_.target_revenue_gbp }
$expectedRevenue = [double]($totals | Where-Object { $_.measure -eq "revenue_gbp" }).python_total
Write-Host ("Monthly targets: {0} rows, revenue {1:N2} (expected {2:N2}), target {3:N2} (expected {4:N2})" -f $monthly.Count, $revenue, $expectedRevenue, $target, $expectedTarget)
if ([math]::Abs($revenue - $expectedRevenue) -gt 0.05 -or [math]::Abs($target - $expectedTarget) -gt 0.05) { throw "The monthly targets do not add up" }
Write-Host "Power Query and Python agree on every total."
