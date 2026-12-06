@echo off
cd /d "%~dp0"
setlocal
set "CLAB_PYTHON=.venv\Scripts\python.exe"
if exist "windows-bundled.txt" set "CLAB_PYTHON=runtime\python.exe"
if not exist "%CLAB_PYTHON%" (
  echo Please run start_windows.bat once before installing the browser.
  pause
  exit /b 1
)
"%CLAB_PYTHON%" -m playwright install chromium
if errorlevel 1 (
  echo Browser installation failed. Check network connectivity and retry.
) else (
  echo Browser installed. Return to CLab and start Bilibili import.
)
pause
