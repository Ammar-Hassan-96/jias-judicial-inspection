@echo off
rem فحص التجهيز: يقول بالعربي إيه اللي موجود وإيه اللي ناقص، بدون تثبيت أي حاجة.
setlocal enabledelayedexpansion
cd /d "%~dp0"
chcp 65001 >nul
title فحص التجهيز - المرجع في التفتيش القضائي
set "MISSING="
set "PYOK=0"
set "VENVOK=0"
set "TESSOK=0"
set "ARAOK=0"
set "OLLAMAOK=0"
set "MODELOK=0"

echo ================================================
echo    فحص التجهيز على هذا الجهاز
echo ================================================
echo.

echo [1] بايثون
python --version >nul 2>nul
if errorlevel 1 (
  echo     غير موجود. ثبّت بايثون 3.11 أو أحدث من python.org وفعّل Add to PATH.
  set "MISSING=!MISSING! بايثون"
) else (
  for /f "tokens=*" %%v in ('python --version 2^>^&1') do echo     موجود: %%v
  set "PYOK=1"
)
echo.

echo [2] مكتبات التشغيل
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import fastapi, uvicorn, fitz, docx, httpx, pytesseract, PIL, rank_bm25, sqlcipher3" >nul 2>nul
  if errorlevel 1 (
    echo     البيئة موجودة لكن المكتبات ناقصة. شغّل الاختيار 6 من صفحة البداية.
    set "MISSING=!MISSING! مكتبات"
  ) else (
    echo     موجودة وسليمة.
    set "VENVOK=1"
  )
) else (
  echo     غير مثبتة. شغّل الاختيار 6 من صفحة البداية.
  set "MISSING=!MISSING! مكتبات"
)
echo.

echo [3] القراءة العربية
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
  echo     البرنامج موجود: !TESSVER!
  set "TESSOK=1"
  "!TESS!" --list-langs 2>nul | findstr /i /c:"ara" >nul
  if errorlevel 1 (
    echo     اللغة العربية غير موجودة. شغّل الاختيار 2 من صفحة البداية.
    set "MISSING=!MISSING! اللغة-العربية"
  ) else (
    echo     اللغة العربية موجودة.
    set "ARAOK=1"
  )
) else (
  echo     غير مثبت. شغّل الاختيار 2 من صفحة البداية وهو ينزّله ويضبطه.
  set "MISSING=!MISSING! قراءة-عربية"
)
echo.

echo [4] الذكاء الاصطناعي المحلي
set "OLLAMA_EXE="
if exist "%~dp0offline_ai\ollama\ollama.exe" (
  set "OLLAMA_EXE=%~dp0offline_ai\ollama\ollama.exe"
  set "OLLAMA_MODELS=%~dp0offline_ai\ollama\models"
  echo     الحزمة المرفقة موجودة: offline_ai
)
if not defined OLLAMA_EXE if exist "%~dp0ollama\ollama.exe" (
  set "OLLAMA_EXE=%~dp0ollama\ollama.exe"
  set "OLLAMA_MODELS=%~dp0ollama\models"
  echo     الحزمة المرفقة موجودة: ollama
)
if not defined OLLAMA_EXE (
  where ollama >nul 2>nul && set "OLLAMA_EXE=ollama"
)
if not defined OLLAMA_EXE if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if defined OLLAMA_EXE (
  echo     البرنامج موجود.
  set "OLLAMAOK=1"
  "!OLLAMA_EXE!" list 2>nul | findstr /i /c:"qwen2.5:3b" >nul
  if errorlevel 1 (
    echo     النموذج غير منزّل. شغّل الاختيار 3 من صفحة البداية (أو 8 لو عندك الحزمة offline_ai).
    set "MISSING=!MISSING! نموذج-الذكاء"
  ) else (
    echo     النموذج منزّل وجاهز.
    set "MODELOK=1"
  )
) else (
  echo     غير مثبت. شغّل الاختيار 3 من صفحة البداية (أو 8 لو عندك الحزمة offline_ai) وهو ينزّله ويضبطه.
  set "MISSING=!MISSING! ذكاء-اصطناعي"
)
echo.

echo ================================================
if "%PYOK%"=="1" if "%VENVOK%"=="1" (
  echo  البرنامج جاهز للتشغيل: الاختيار 1 من صفحة البداية.
) else (
  echo  البرنامج غير جاهز للتشغيل بعد.
)
if "%TESSOK%"=="1" if "%ARAOK%"=="1" (
  echo  القراءة العربية جاهزة.
) else (
  echo  القراءة العربية غير جاهزة.
)
if "%OLLAMAOK%"=="1" if "%MODELOK%"=="1" (
  echo  الذكاء الاصطناعي جاهز. وهو اختياري: البرنامج يفتح ويعمل بدونه.
) else (
  echo  الذكاء الاصطناعي غير جاهز. وهو اختياري: البرنامج يفتح ويعمل بدونه.
)
if not "%MISSING%"=="" echo  الناقص:%MISSING%
echo ================================================
echo.
pause
endlocal
