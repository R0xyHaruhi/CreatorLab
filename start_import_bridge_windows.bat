@echo off
cd /d "%~dp0"
setlocal
set "CLAB_PYTHON=.venv\Scripts\python.exe"
if exist "windows-bundled.txt" set "CLAB_PYTHON=runtime\python.exe"
if not exist "%CLAB_PYTHON%" (echo Check the CLab runtime and run start_windows.bat first & pause & exit /b 1)
"%CLAB_PYTHON%" -m creatorlab.bridge
pause
