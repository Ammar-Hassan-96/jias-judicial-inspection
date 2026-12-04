@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if not exist ".venv\Scripts\python.exe" (
  echo Python setup is missing. Run Install_Requirements.cmd first.
  pause
  exit /b 1
)
if /i "%~1"=="backup" (
  ".venv\Scripts\python.exe" vault_backup.py backup
  pause
  exit /b %errorlevel%
)
if /i "%~1"=="restore" if not "%~2"=="" (
  ".venv\Scripts\python.exe" vault_backup.py restore "%~2"
  pause
  exit /b %errorlevel%
)
echo Usage:
echo   Vault_Backup_Restore.cmd backup
echo   Vault_Backup_Restore.cmd restore "C:\path\to\JIAS_vault.zip"
pause
exit /b 2
