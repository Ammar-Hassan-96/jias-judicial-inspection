@echo off
rem تشغيل الذكاء الاصطناعي المحلي على جهاز بلا إنترنت من الحزمة المرفقة.
rem يُشغَّل مرة واحدة بعد نقل فولدر offline_ai بجوار البرنامج.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title تشغيل الذكاء الاصطناعي المحلي من الحزمة

set "MODEL=qwen2.5:3b"
set "OLLAMA="
if exist "%~dp0offline_ai\ollama\ollama.exe" set "OLLAMA=%~dp0offline_ai\ollama\ollama.exe"
if not defined OLLAMA if exist "%~dp0ollama\ollama.exe" set "OLLAMA=%~dp0ollama\ollama.exe"
if not defined OLLAMA if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"

if not defined OLLAMA (
  if exist "%~dp0offline_ai\OllamaSetup.exe" (
    echo تثبيت محرك Ollama من الحزمة...
    start /wait "" "%~dp0offline_ai\OllamaSetup.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER
    timeout /t 8 >nul
    if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
  )
)

if not defined OLLAMA (
  echo لم أجد محرك Ollama ولا حزمة offline_ai بجوار البرنامج.
  echo انقل فولدر offline_ai كما هو بجوار البرنامج، ثم شغّل هذا الملف مرة أخرى.
  pause
  exit /b 1
)

rem النماذج تُقرأ من داخل الحزمة إن وُجدت، حتى لا يُنزَّل شيء من الإنترنت
if exist "%~dp0offline_ai\ollama\models" set "OLLAMA_MODELS=%~dp0offline_ai\ollama\models"
if not defined OLLAMA_MODELS if exist "%~dp0ollama\models" set "OLLAMA_MODELS=%~dp0ollama\models"

echo تشغيل المحرك في الخلفية...
start "" /B "%OLLAMA%" serve
set "TRIES=0"

:wait
"%OLLAMA%" list > "%TEMP%\jias_ai_list.txt" 2>nul
if not errorlevel 1 goto up
set /a TRIES+=1
if %TRIES% GEQ 10 goto failed
timeout /t 3 >nul
goto wait

:up
findstr /C:"qwen2.5" "%TEMP%\jias_ai_list.txt" >nul
if errorlevel 1 goto nomodel
del /q "%TEMP%\jias_ai_list.txt" >nul 2>nul
echo.
echo تم. الذكاء الاصطناعي المحلي يعمل من الحزمة، بلا إنترنت.
echo افتح البرنامج واستخدم المساعد كالمعتاد.
pause
exit /b 0

:nomodel
echo.
echo المحرك يعمل، لكن النموذج غير موجود داخل الحزمة.
echo على جهاز متصل بالإنترنت: شغّل prepare_offline_ai_bundle.cmd ثم انقل offline_ai من جديد.
pause
exit /b 1

:failed
echo.
echo لم يبدأ المحرك. أعد تشغيل الجهاز ثم شغّل هذا الملف مرة أخرى.
pause
exit /b 1
