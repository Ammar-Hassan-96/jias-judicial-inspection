@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "JIAS_PYTHON="
if exist ".venv\Scripts\python.exe" set "JIAS_PYTHON=%~dp0.venv\Scripts\python.exe"
if not defined JIAS_PYTHON if exist "runtime\Python313\python.exe" set "JIAS_PYTHON=%~dp0runtime\Python313\python.exe"
if not defined JIAS_PYTHON (
  echo Local Python was not found. Run Install_Requirements.cmd first.
  pause
  exit /b 1
)
rem Do NOT force OLLAMA_MODEL here: the app picks the model itself (readiness page, manual or automatic).
rem A model forced here would win at every start, block the automatic button, and undo any in-app pick.
if not defined OLLAMA_NUM_CTX set "OLLAMA_NUM_CTX=8192"
rem The data folder rule (D:\JIAS\vault when a D: drive exists, else AppData) now lives
rem in ONE place: jias_paths.py. Do not set JIAS_DATA_DIR here; a second copy could disagree
rem with the built JIAS.exe and make an existing vault look lost.
rem Local engine: prefer the bundled package offline_ai because it works offline, then the old ollama folder, then the installed one.
if exist "%~dp0offline_ai\ollama\ollama.exe" (
  set "JIAS_OLLAMA=%~dp0offline_ai\ollama"
) else if exist "%~dp0ollama\ollama.exe" (
  set "JIAS_OLLAMA=%~dp0ollama"
)
if defined JIAS_OLLAMA (
  set "OLLAMA_MODELS=%JIAS_OLLAMA%\models"
  set "OLLAMA_HOST=127.0.0.1:11434"
  set "PATH=%JIAS_OLLAMA%;%PATH%"
)
if exist "%~dp0Tesseract-OCR\tesseract.exe" (
  set "TESSERACT_CMD=%~sdp0Tesseract-OCR\tesseract.exe"
  set "TESSDATA_PREFIX=%~sdp0Tesseract-OCR\tessdata"
  set "PATH=%~sdp0Tesseract-OCR;%PATH%"
)
where curl.exe >nul 2>nul && curl.exe --silent --max-time 1 http://127.0.0.1:11434/api/tags >nul 2>nul
if errorlevel 1 (
  if defined JIAS_OLLAMA (
    start "" /B "%JIAS_OLLAMA%\ollama.exe" serve
  ) else (
    where ollama >nul 2>nul && start "" /B ollama serve
  )
)
if "%JIAS_LAN%"=="1" (
  echo Starting with Wi-Fi phone access. If openssl is missing it starts LOCAL only instead.
) else (
  echo Starting LOCAL server only on 127.0.0.1:8000...
)
"%JIAS_PYTHON%" start_local.py
if errorlevel 1 (
  echo The server exited with an error. Take a screenshot of this window.
  pause
)
endlocal
