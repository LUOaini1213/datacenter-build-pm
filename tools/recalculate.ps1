# Opens a workbook in WPS Spreadsheets (or Excel), optionally changes one cell, recalculates, saves, and closes only the
# program it started. Used by tools/check_workbook.py on a temporary copy, never on the committed file.
param([Parameter(Mandatory)][string]$Path, [string]$Sheet, [string]$Cell, [double]$Value)
$names = 'et', 'excel', 'wps', 'wpscloudsvr'
if (Get-Process et, excel -ErrorAction SilentlyContinue) { throw "Close WPS Spreadsheets / Excel first; this script does not touch windows you have open." }
$before = @(Get-Process $names -ErrorAction SilentlyContinue | ForEach-Object Id)
$app = $null
foreach ($id in 'Ket.Application', 'Excel.Application') { try { $app = New-Object -ComObject $id; break } catch { } }
if (-not $app) { throw "Neither WPS nor Excel is installed." }
try {
    $app.Visible = $false; $app.DisplayAlerts = $false
    $book = $app.Workbooks.Open((Resolve-Path $Path).Path)
    if ($Sheet) { $book.Worksheets.Item($Sheet).Range($Cell).Value2 = $Value }
    $app.CalculateFull(); $book.Save(); $book.Close($false)
    @{ "Ket.Application" = "WPS Spreadsheets"; "Excel.Application" = "Microsoft Excel" }[$id]
} finally {
    $app.Quit(); [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
    Start-Sleep 1
    Get-Process $names -ErrorAction SilentlyContinue | Where-Object { $_.Id -notin $before } | Stop-Process -Force -Confirm:$false
}
