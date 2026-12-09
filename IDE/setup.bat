REM Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    echo Install Python 3.13 or 3.14 and enable the Python launcher first.
    exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
    py -3.13 -m venv .venv
    if errorlevel 1 (
        echo Python 3.13 is required by this setup script. Install it with: py install 3.13
        exit /b 1
    )
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
echo Setup complete. Run run.bat to launch from source or build.bat to package the IDE.
