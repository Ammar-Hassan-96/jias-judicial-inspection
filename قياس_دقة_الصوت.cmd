@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
echo.
echo Voice accuracy check - runs on this computer only, nothing is uploaded.
echo.
"%PY%" measure_voice_accuracy.py %*
echo.
pause
