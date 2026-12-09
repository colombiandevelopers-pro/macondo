REM Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.bat first.
    exit /b 1
)
.venv\Scripts\python.exe build.py
if errorlevel 1 exit /b 1
echo Executable: dist\MacondoIDE\MacondoIDE.exe
