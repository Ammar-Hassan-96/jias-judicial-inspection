@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if not exist ".venv\Scripts\python.exe" (
  echo Python setup is missing. Run Install_Requirements.cmd first.
  pause
  exit /b 1
)
rem The tool uses the same data folder rule as the program itself (jias_paths.py),
rem so it always finds the real vault. Nothing to set here.
echo Close JIAS first. Your cases, drafts and library are kept. Only the password changes.
".venv\Scripts\python.exe" reset_vault_password.py
pause
exit /b %errorlevel%
