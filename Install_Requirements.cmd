@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "BASEPY="
if exist "runtime\Python313\python.exe" set "BASEPY=runtime\Python313\python.exe"
if not defined BASEPY where python >nul 2>nul && set "BASEPY=python"
if not defined BASEPY (
  echo No Python found. Put the bundled runtime\Python313 folder here, or install free Python 3.11+ from python.org.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  "%BASEPY%" -m venv ".venv"
  if errorlevel 1 goto error
)
if exist "offline_wheels" (
  ".venv\Scripts\python.exe" -m pip install --no-index --find-links "offline_wheels" -r requirements.txt
) else (
  echo offline_wheels folder not found: installing the free packages from the internet instead.
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto error
".venv\Scripts\python.exe" -c "import fastapi,uvicorn,fitz,docx,httpx,pytesseract,PIL,rank_bm25,sqlcipher3,numpy,cryptography;print('Offline dependencies and SQLCipher: OK')"
if errorlevel 1 goto error
".venv\Scripts\python.exe" check_device.py
echo Offline installation completed. Start the system with run.bat.
pause
exit /b 0
:error
echo Offline installation failed. Check runtime and offline_wheels folders.
pause
exit /b 1
