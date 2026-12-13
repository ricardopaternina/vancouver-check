# install.ps1 - sets up vancouver-check in this folder (Windows, PowerShell)
# 1) isolated venv  2) Python libraries (python-docx, pdfminer.six and their dependencies)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt

Write-Host "Done. Drag a .docx, .md or .pdf file onto vancouver-check.bat."
