@echo off
rem Setup check: says in plain English what is present and what is missing. Installs nothing.
setlocal enabledelayedexpansion
cd /d "%~dp0"
chcp 65001 >nul
title Setup Check - Judicial Inspection Reference
set "MISSING="
set "PYOK=0"
set "VENVOK=0"
set "TESSOK=0"
set "ARAOK=0"
set "OLLAMAOK=0"
set "MODELOK=0"

echo ================================================
echo    Setup check on this computer
echo ================================================
echo.

echo [1] Python
python --version >nul 2>nul
if errorlevel 1 (
  echo     not found. Install Python 3.11 or newer from python.org and tick Add to PATH.
  set "MISSING=!MISSING! python"
) else (
  for /f "tokens=*" %%v in ('python --version 2^>^&1') do echo     found: %%v
  set "PYOK=1"
)
echo.

echo [2] Runtime libraries
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import fastapi, uvicorn, fitz, docx, httpx, pytesseract, PIL, rank_bm25, sqlcipher3, numpy, cryptography" >nul 2>nul
  if errorlevel 1 (
    echo     the environment exists but libraries are missing. Run choice 6 from the start page.
    set "MISSING=!MISSING! libraries"
  ) else (
    echo     present and complete.
    set "VENVOK=1"
  )
) else (
  echo     not installed. Run choice 6 from the start page.
  set "MISSING=!MISSING! libraries"
)
echo.

echo [3] Arabic reading (OCR)
set "PF86=%ProgramFiles(x86)%"
if exist "%~dp0Tesseract-OCR\tesseract.exe" (
  set "TESS=%~sdp0Tesseract-OCR\tesseract.exe"
  set "TESSDATA_PREFIX=%~sdp0Tesseract-OCR\tessdata"
) else if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" (
  set "TESS=C:\Program Files\Tesseract-OCR\tesseract.exe"
) else if exist "%PF86%\Tesseract-OCR\tesseract.exe" (
  set "TESS=%PF86%\Tesseract-OCR\tesseract.exe"
) else if exist "%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe" (
  set "TESS=%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"
) else (
  for /f "delims=" %%P in ('where tesseract.exe 2^>nul') do if not defined TESS set "TESS=%%~fP"
)
if defined TESS (
  set "TESSVER="
  for /f "tokens=*" %%v in ('"!TESS!" --version 2^>^&1') do if not defined TESSVER set "TESSVER=%%v"
  echo     program found: !TESSVER!
  set "TESSOK=1"
  "!TESS!" --list-langs 2>nul | findstr /i /c:"ara" >nul
  if errorlevel 1 (
    echo     Arabic language data missing. Run choice 2 from the start page.
    set "MISSING=!MISSING! arabic-ocr"
  ) else (
    echo     Arabic language data present.
    set "ARAOK=1"
  )
) else (
  echo     not installed. Run choice 2 from the start page; it downloads and sets it up.
  set "MISSING=!MISSING! arabic-ocr"
)
echo.

echo [4] Local AI
set "OLLAMA_EXE="
if exist "%~dp0offline_ai\ollama\ollama.exe" (
  set "OLLAMA_EXE=%~dp0offline_ai\ollama\ollama.exe"
  set "OLLAMA_MODELS=%~dp0offline_ai\ollama\models"
  echo     bundled package present: offline_ai
)
if not defined OLLAMA_EXE if exist "%~dp0ollama\ollama.exe" (
  set "OLLAMA_EXE=%~dp0ollama\ollama.exe"
  set "OLLAMA_MODELS=%~dp0ollama\models"
  echo     bundled package present: ollama
)
if not defined OLLAMA_EXE (
  where ollama >nul 2>nul && set "OLLAMA_EXE=ollama"
)
if not defined OLLAMA_EXE if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if defined OLLAMA_EXE (
  echo     program present.
  set "OLLAMAOK=1"
  "!OLLAMA_EXE!" list 2>nul | findstr /i /c:"qwen2.5:3b" >nul
  if errorlevel 1 (
    echo     model not downloaded. Run choice 3 from the start page, or 8 if you have the offline_ai bundle.
    set "MISSING=!MISSING! ai-model"
  ) else (
    echo     model downloaded and ready.
    set "MODELOK=1"
  )
) else (
  echo     not installed. Run choice 3 from the start page, or 8 if you have the offline_ai bundle.
  set "MISSING=!MISSING! local-ai"
)
echo.

echo ================================================
if "%PYOK%"=="1" if "%VENVOK%"=="1" (
  echo  The program is ready to run: choice 1 from the start page.
) else (
  echo  The program is not ready to run yet.
)
if "%TESSOK%"=="1" if "%ARAOK%"=="1" (
  echo  Arabic reading is ready.
) else (
  echo  Arabic reading is not ready.
)
if "%OLLAMAOK%"=="1" if "%MODELOK%"=="1" (
  echo  Local AI is ready. It is optional: the program opens and works without it.
) else (
  echo  Local AI is not ready. It is optional: the program opens and works without it.
)
if not "%MISSING%"=="" echo  Missing:%MISSING%
echo ================================================
echo.
pause
endlocal
