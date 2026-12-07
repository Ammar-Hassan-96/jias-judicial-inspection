@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
echo.
echo Voice search and local assistant check - this computer only, nothing is uploaded.
echo.
"%PY%" verify_voice_and_assistant.py %*
echo.
pause
