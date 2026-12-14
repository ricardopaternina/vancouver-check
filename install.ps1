# install.ps1 - sets up vancouver-check in this folder (Windows, PowerShell)
# 1) find Python 3.11+  2) isolated venv  3) Python libraries (python-docx, pdfminer.six and their dependencies)
# Everything stays inside this folder: delete the folder and it is uninstalled.
# -NoPause: don't wait for Enter at the end (for scripts and tests).
param([switch]$NoPause)
$ErrorActionPreference = "Stop"

# Right-click > Run with PowerShell closes the window at the end: wait, so the message can be read.
function Stop-Installer([int]$code) {
    if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
    exit $code
}
Set-Location $PSScriptRoot

# Find a real Python 3.11+. 'py' is the official Windows launcher; plain 'python' can be the
# Microsoft Store shortcut, which opens the Store instead of running Python.
$python = $null
foreach ($candidate in @(@("py", "-3"), @("python"), @("python3"))) {
    $exe = $candidate[0]
    $pre = @($candidate | Select-Object -Skip 1)
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    try {
        $ver = & $exe @pre -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
    } catch { continue }
    if ($LASTEXITCODE -ne 0 -or -not $ver) { continue }
    $major, $minor = "$ver".Trim().Split(".") | ForEach-Object { [int]$_ }
    if ($major -gt 3 -or ($major -eq 3 -and $minor -ge 11)) {
        $python = @($exe) + $pre
        break
    }
}

if (-not $python) {
    Write-Host ""
    Write-Host "Python 3.11 or newer was not found." -ForegroundColor Yellow
    Write-Host "Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'),"
    Write-Host "then run this installer again."
    Write-Host "No Python wanted? Download vancouver-check.exe from the Releases page instead:"
    Write-Host "https://github.com/ricardopaternina/vancouver-check/releases/latest"
    Stop-Installer 1
}

$pyExe = $python[0]
$pyArgs = @($python | Select-Object -Skip 1)
Write-Host "Using Python $ver ($($python -join ' '))"

& $pyExe @pyArgs -m venv venv
if ($LASTEXITCODE -ne 0) { Write-Host "Could not create the venv." -ForegroundColor Red; Stop-Installer 1 }
.\venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) { Write-Host "Could not install the libraries." -ForegroundColor Red; Stop-Installer 1 }

Write-Host ""
Write-Host "Done. Drag a .docx, .md or .pdf file onto vancouver-check.bat." -ForegroundColor Green
Stop-Installer 0
