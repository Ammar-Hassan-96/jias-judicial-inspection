@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo Voice search and local assistant check - this computer only, nothing is uploaded.
echo.
if exist "JIAS.exe" (
  "JIAS.exe" --voice-check %*
  goto done
)
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
if exist "runtime\Python313\python.exe" set PY=runtime\Python313\python.exe
if not exist "verify_voice_and_assistant.py" (
  echo verify_voice_and_assistant.py is missing next to this file.
  goto done
)
"%PY%" verify_voice_and_assistant.py %*
:done
echo.
pause
