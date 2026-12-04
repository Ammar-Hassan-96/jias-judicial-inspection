@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if not exist ".venv\Scripts\python.exe" (
  echo Python setup is missing. Run Install_Requirements.cmd first.
  pause
  exit /b 1
)
echo Close JIAS first. This only reads; it changes nothing.
".venv\Scripts\python.exe" find_jias_vaults.py
pause
exit /b %errorlevel%
