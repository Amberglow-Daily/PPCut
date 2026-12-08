@echo off
rem PPCut launcher - double click to start without console window
cd /d "%~dp0"

where pyw >nul 2>&1
if not errorlevel 1 (
  start "" pyw -3 app.py
  exit /b 0
)

where pythonw >nul 2>&1
if not errorlevel 1 (
  start "" pythonw app.py
  exit /b 0
)

where py >nul 2>&1
if not errorlevel 1 (
  py -3 app.py
  goto :check_err
)

where python >nul 2>&1
if not errorlevel 1 (
  python app.py
  goto :check_err
)

echo [ERROR] Python 3.10+ not found. Please install Python first.
pause
exit /b 1

:check_err
if errorlevel 1 pause
