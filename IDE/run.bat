REM Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

@echo off
setlocal
cd /d "%~dp0"
if not exist "dist\MacondoIDE\MacondoIDE.exe" goto source
REM Run from source when the IDE sources are newer than the packaged build, so
REM edits are visible without having to rebuild the executable first.
powershell -NoProfile -Command "if ((Get-ChildItem 'macondo_ide\*.py','main.py' | Measure-Object -Property LastWriteTime -Maximum).Maximum -gt (Get-Item 'dist\MacondoIDE\MacondoIDE.exe').LastWriteTime) { exit 1 }"
if errorlevel 1 goto source
start "" "dist\MacondoIDE\MacondoIDE.exe" %*
exit /b 0
:source
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "main.py" %*
    exit /b 0
)
echo Macondo IDE is not installed. Run setup.bat first.
pause
exit /b 1
