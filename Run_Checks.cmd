@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run Install_Requirements.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m compileall -q .
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m unittest discover -p "test_*.py"
if errorlevel 1 goto fail
echo ALL CHECKS PASSED
pause
exit /b 0
:fail
echo CHECKS FAILED. Take a screenshot of this window.
pause
exit /b 1
