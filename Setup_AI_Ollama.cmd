@echo off
rem تجهيز الذكاء الاصطناعي المحلي بخطوة واحدة:
rem 1) ينزّل Ollama ويثبته صامتًا إن لم يكن مثبتًا.
rem 2) ينزّل النموذج qwen2.5:3b.
rem 3) يتحقق من عمله. يحتاج إنترنت مرة واحدة.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title تجهيز الذكاء الاصطناعي المحلي

set "HERE=%~dp0"
set "SETUP=%TEMP%\jias_ollama_setup.exe"
set "UA=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
set "OLLAMAURL=https://ollama.com/download/OllamaSetup.exe"
set "OLLAMAURL2=https://github.com/ollama/ollama/releases/latest/download/OllamaSetup.exe"
set "MODEL=qwen2.5:3b"
set "OLLAMA="

if exist "%HERE%ollama\ollama.exe" set "OLLAMA=%HERE%ollama\ollama.exe"
if defined OLLAMA goto have
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if defined OLLAMA goto have
where ollama.exe >nul 2>nul
if not errorlevel 1 set "OLLAMA=ollama.exe"
if defined OLLAMA goto have

echo.
echo الخطوة 1 من 3: تنزيل محرك Ollama، حجمه نحو 2 جيجابايت.
echo لا تغلق النافذة. قد يستغرق التنزيل ربع ساعة أو أكثر حسب سرعة الإنترنت.
echo.
if exist "%SETUP%" del /q "%SETUP%" >nul 2>nul
set "GOT="
curl.exe -L --fail --retry 3 --retry-delay 2 --connect-timeout 20 -A "%UA%" -o "%SETUP%" "%OLLAMAURL%"
if exist "%SETUP%" for %%A in ("%SETUP%") do if %%~zA GEQ 200000000 set "GOT=1"
if not defined GOT (
  echo تعذّر المصدر الأول، أجرّب مصدر GitHub مباشرة...
  curl.exe -L --fail --retry 3 --retry-delay 2 --connect-timeout 20 -A "%UA%" -o "%SETUP%" "%OLLAMAURL2%"
  if exist "%SETUP%" for %%A in ("%SETUP%") do if %%~zA GEQ 200000000 set "GOT=1"
)
if not defined GOT goto dl_fail

echo.
echo الخطوة 2 من 3: التثبيت الصامت. لا تظهر أي شاشات.
echo.
start /wait "" "%SETUP%" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER
timeout /t 8 >nul
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if defined OLLAMA goto have

echo.
echo لم أجد Ollama بعد التثبيت الصامت. سأفتح المثبت العادي، اضغط Install ثم Finish.
echo.
start /wait "" "%SETUP%"
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if defined OLLAMA goto have
echo.
echo لم يكتمل تثبيت Ollama. أعد تشغيل الجهاز ثم شغّل هذا الملف مرة أخرى.
echo.
pause
exit /b 1

:have
echo.
echo وجدت Ollama في: %OLLAMA%
echo جارٍ تشغيله في الخلفية...
start "" /B "%OLLAMA%" serve >nul 2>nul
set "TRIES=0"
:wait_srv
"%OLLAMA%" list >nul 2>nul
if not errorlevel 1 goto srv_ok
set /a TRIES+=1
if %TRIES% GEQ 8 goto srv_ok
timeout /t 5 >nul
goto wait_srv
:srv_ok

echo.
echo الخطوة 3 من 3: تنزيل النموذج %MODEL%، حجمه نحو 2 جيجابايت.
echo لا تغلق النافذة.
echo.
"%OLLAMA%" pull %MODEL%
if errorlevel 1 goto model_fail

echo.
echo التحقق من النموذج...
"%OLLAMA%" list > "%TEMP%\jias_ollama_list.txt" 2>nul
findstr /C:"qwen2.5" "%TEMP%\jias_ollama_list.txt" >nul
if errorlevel 1 goto model_fail
del /q "%TEMP%\jias_ollama_list.txt" >nul 2>nul

echo.
echo تم. الذكاء الاصطناعي المحلي جاهز.
echo افتح البرنامج، ثم صفحة «جاهزية التشغيل المحلي»، واختر النموذج.
echo وإن كان جهازك 16 جيجابايت أو أكثر وتريد نموذجًا أدق: افتح هذا الملف بالنص
echo وغيّر السطر set "MODEL=qwen2.5:3b" إلى qwen2.5:7b ثم شغّله.
echo.
pause
exit /b 0

:dl_fail
echo.
echo تعذّر تنزيل Ollama. تأكد من الاتصال بالإنترنت ثم أعد المحاولة.
echo وإن كان الإنترنت مقطوعًا عندك، نزّله من حاسوب آخر من أحد هذين الرابطين:
echo    %OLLAMAURL%
echo    %OLLAMAURL2%
echo وثبّته على هذا الجهاز، ثم شغّل هذا الملف مرة أخرى.
echo.
pause
exit /b 1

:model_fail
echo.
echo نزل Ollama لكن النموذج لم يكتمل.
echo تأكد من الإنترنت ومن أن Ollama يعمل، ثم شغّل هذا الملف مرة أخرى.
echo وإن تكرر الخطأ: افتح نافذة أوامر واكتب: ollama pull %MODEL%
echo.
pause
exit /b 1
