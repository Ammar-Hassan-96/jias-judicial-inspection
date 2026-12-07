@echo off
rem يُجهّز فولدر offline_ai مرة واحدة على جهاز متصل بالإنترنت (جهازك أنت)،
rem ثم يُنقل الفولدر كما هو إلى جهاز العميل الذي لا يوجد به إنترنت.
rem الناتج: offline_ai\ollama\ollama.exe + offline_ai\ollama\models + OllamaSetup.exe
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title تجهيز حزمة الذكاء الاصطناعي للنسخة التي تعمل بلا إنترنت

set "MODEL=qwen2.5:3b"
set "BUNDLE=%~dp0offline_ai"
set "OLLAMA_DIR=%BUNDLE%\ollama"
set "MODELS_DIR=%OLLAMA_DIR%\models"
set "SRC=%LOCALAPPDATA%\Programs\Ollama"

if not exist "%SRC%\ollama.exe" (
  echo لم أجد Ollama مثبتًا على هذا الجهاز.
  echo شغّل Setup_AI_Ollama.cmd أولًا (يحتاج إنترنت مرة واحدة)، ثم أعد تشغيل هذا الملف.
  pause
  exit /b 1
)

echo [1/4] نسخ محرك Ollama داخل الحزمة...
if not exist "%OLLAMA_DIR%" mkdir "%OLLAMA_DIR%"
xcopy "%SRC%\*" "%OLLAMA_DIR%\" /E /I /Y /Q >nul
if not exist "%MODELS_DIR%" mkdir "%MODELS_DIR%"

echo [2/4] تنزيل النموذج %MODEL% داخل الحزمة (مرة واحدة، يحتاج إنترنت)...
set "OLLAMA_MODELS=%MODELS_DIR%"
"%OLLAMA_DIR%\ollama.exe" pull %MODEL%
if errorlevel 1 goto model_fail

echo [3/4] نسخ مثبّت Ollama كخطة بديلة...
set "SETUP=%BUNDLE%\OllamaSetup.exe"
if not exist "%SETUP%" (
  curl.exe -L --fail --retry 2 -A "Mozilla/5.0" -o "%SETUP%" "https://ollama.com/download/OllamaSetup.exe"
)

echo [4/4] التحقق من الحزمة...
"%OLLAMA_DIR%\ollama.exe" list
echo.
echo تم. انقل فولدر offline_ai كاملًا إلى جوار البرنامج على جهاز العميل،
echo ثم شغّل هناك Setup_AI_Offline.cmd مرة واحدة.
echo.
pause
exit /b 0

:model_fail
echo تعذّر تنزيل النموذج داخل الحزمة. تأكد من الاتصال بالإنترنت ثم أعد المحاولة.
pause
exit /b 1
