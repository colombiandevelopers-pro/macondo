@echo off
setlocal EnableExtensions

set "DOCTOR=%~dp0tools\maco_doctor.py"
if not exist "%DOCTOR%" (
  echo [ERROR] Could not find "%DOCTOR%".
  exit /b 1
)

where py >nul 2>nul
if not errorlevel 1 goto :use_py
where python >nul 2>nul
if not errorlevel 1 goto :use_python
where python3 >nul 2>nul
if not errorlevel 1 goto :use_python3

echo [ERROR] Python 3.9+ was not found on PATH.
echo Install Python or add its directory to PATH, then run this file again.
echo You can also run the interpreter configured in maco.config manually:
echo   "C:\path\to\python.exe" tools\maco_doctor.py %*
exit /b 1

:use_py
py -3 "%DOCTOR%" %*
exit /b %ERRORLEVEL%

:use_python
python "%DOCTOR%" %*
exit /b %ERRORLEVEL%

:use_python3
python3 "%DOCTOR%" %*
exit /b %ERRORLEVEL%
