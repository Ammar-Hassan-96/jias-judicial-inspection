@echo off
rem تجهيز محرك الذكاء المحلي Ollama وتنزيل النموذج بخطوة واحدة.
rem يحتاج إنترنت مرة واحدة لتنزيل المحرك والنموذج (النموذج نحو 2 جيجابايت).
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title تجهيز الذكاء الاصطناعي المحلي

set "OLLAMA="
if exist "%~dp0ollama\ollama.exe" set "OLLAMA=%~dp0ollama\ollama.exe"
if not defined OLLAMA where ollama.exe >nul 2>nul && set "OLLAMA=ollama.exe"

if not defined OLLAMA (
  echo.
  echo محرك Ollama غير مثبت على هذا الجهاز.
  echo سأفتح صفحة التنزيل الآن. نزّل الملف وثبّته، ثم شغّل هذا الملف مرة أخرى.
  echo.
  start "" "https://ollama.com/download/windows"
  pause
  exit /b 1
)

echo.
echo وجدت Ollama. جارٍ التأكد أنه يعمل...
if defined OLLAMA_MODELS set "OLLAMA_MODELS=%OLLAMA_MODELS%"
start "" /B "%OLLAMA%" serve >nul 2>nul
timeout /t 3 >nul

set "MODEL=qwen2.5:3b"
echo.
echo جارٍ تنزيل النموذج %MODEL% (نحو 2 جيجابايت). قد يستغرق من دقائق إلى ربع ساعة حسب الإنترنت.
echo لا تغلق النافذة.
echo.
"%OLLAMA%" pull %MODEL%
if errorlevel 1 (
  echo.
  echo تعذّر تنزيل النموذج. تأكد من الإنترنت ومن أن Ollama يعمل، ثم أعد المحاولة.
  echo.
  pause
  exit /b 1
)

echo.
echo جارٍ التحقق من النموذج...
"%OLLAMA%" list | findstr /C:"qwen2.5" >nul
if errorlevel 1 (
  echo.
  echo نزل النموذج لكنه لا يظهر في القائمة. أعد تشغيل الجهاز ثم شغّل هذا الملف مرة أخرى.
  echo.
  pause
  exit /b 1
)

echo.
echo تم. الذكاء الاصطناعي المحلي جاهز.
echo افتح البرنامج، ثم صفحة «جاهزية التشغيل المحلي»، واختر النموذج.
echo إن كان جهازك 16 جيجابايت أو أكثر وتريد نموذجًا أدق: افتح هذا الملف بالنص
echo وغيّر السطر set "MODEL=qwen2.5:3b" إلى qwen2.5:7b ثم شغّله.
echo.
pause
endlocal
