@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First install the Python dependencies using Install_Requirements.cmd
  pause
  exit /b 1
)
".venv\Scripts\python.exe" test_smoke.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m unittest discover -p "test_*.py" -v
if errorlevel 1 exit /b 1
pause
