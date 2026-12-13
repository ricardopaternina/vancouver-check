# Rebuilds tests/data/*.pdf: writes the test documents with fixtures.py and exports them with Word.
# Needs Windows and Microsoft Word. Run from the repository folder:
#   powershell -ExecutionPolicy Bypass -File tests\make_pdf_fixtures.ps1
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$tmp = Join-Path $env:TEMP "vancouver_pdf_fixtures"
New-Item -ItemType Directory -Force $tmp | Out-Null
$names = "basic", "continued_list", "missing_reference", "clean"
$code = "import sys; sys.path.insert(0, r'$repo\tests'); import fixtures as f; " +
        (($names | ForEach-Object { "f.$_(r'$tmp\$_.docx')" }) -join "; ")
& "$repo\venv\Scripts\python.exe" -c $code
$job = Start-Job -ScriptBlock {
    param($dir, $names)
    $w = New-Object -ComObject Word.Application
    $w.Visible = $false
    $w.DisplayAlerts = 0
    try {
        foreach ($n in $names) {
            $d = $w.Documents.Open("$dir\$n.docx", $false, $true)
            $d.SaveAs2("$dir\$n.pdf", 17)
            $d.Close(0)
        }
    } finally { $w.Quit() }
} -ArgumentList $tmp, $names
if (-not (Wait-Job $job -Timeout 120)) { Stop-Job $job; throw "Word did not finish in 2 minutes" }
Receive-Job $job
Remove-Job $job -Force
foreach ($n in $names) { Copy-Item "$tmp\$n.pdf" "$repo\tests\data\$n.pdf" -Force }
Write-Host "PDF fixtures updated in tests\data"
