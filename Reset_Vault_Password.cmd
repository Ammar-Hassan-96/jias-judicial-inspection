@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if not exist ".venv\Scripts\python.exe" (
  echo Python setup is missing. Run Install_Requirements.cmd first.
  pause
  exit /b 1
)
rem Same data folder rule as run.bat, so the tool finds your real vault.
if not defined JIAS_DATA_DIR if exist "D:\" set "JIAS_DATA_DIR=D:\JIAS\vault"
echo Close JIAS first. Your cases, drafts and library are kept. Only the password changes.
".venv\Scripts\python.exe" reset_vault_password.py
pause
exit /b %errorlevel%
