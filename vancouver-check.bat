@echo off
rem Drag one or more .docx, .md or .pdf files onto this file.
rem For each one it saves <name>_vancouver_report.txt next to it (and, for Word and Markdown,
rem a renumbered copy <name>_vancouver.docx / .md when it can) and opens the report.
setlocal
set "HERE=%~dp0"
if "%~1"=="" (
    echo Drag a .docx, .md or .pdf file onto this icon.
    pause
    exit /b 1
)
if not exist "%HERE%venv\Scripts\python.exe" (
    echo vancouver-check is not installed yet. Run install.ps1 first.
    pause
    exit /b 2
)
pushd "%HERE%"
rem One call for all the files, so the exit code is the worst of them (not only the last one's).
"%HERE%venv\Scripts\python.exe" -m vancouver_check auto %*
set "CODE=%ERRORLEVEL%"
popd
if "%CODE%"=="2" pause
exit /b %CODE%
