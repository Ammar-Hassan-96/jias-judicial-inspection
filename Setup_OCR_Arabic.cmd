@echo off
rem تنزيل حزمة اللغة العربية لبرنامج القراءة Tesseract داخل مجلد البرنامج.
rem تحتاج إنترنت مرة واحدة، وحجمها نحو 12 ميجابايت.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title تجهيز القراءة العربية (OCR)

if not exist "Tesseract-OCR\tesseract.exe" goto notess
set "TESSDATA=%~dp0Tesseract-OCR\tessdata"
if not exist "%TESSDATA%" mkdir "%TESSDATA%"
if exist "%TESSDATA%\ara.traineddata" goto checkexisting
goto download

:checkexisting
for %%A in ("%TESSDATA%\ara.traineddata") do set "SZ=%%~zA"
if %SZ% GTR 1000000 goto alreadyok
goto download

:alreadyok
echo.
echo حزمة اللغة العربية موجودة بالفعل، وحجمها مقبول. لا حاجة لأي خطوة.
echo.
pause
exit /b 0

:notess
echo.
echo لم أجد Tesseract داخل مجلد البرنامج.
echo ثبّت Tesseract أولًا من الرابط الذي في دليل التشغيل، ثم انسخ مجلد التثبيت
echo إلى هذا المجلد باسم Tesseract-OCR، وشغّل هذا الملف مرة أخرى.
echo.
pause
exit /b 1

:download
echo.
echo جارٍ تنزيل حزمة اللغة العربية، نحو 12 ميجابايت. لا تغلق النافذة.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Invoke-WebRequest -Uri 'https://github.com/tesseract-ocr/tessdata_best/raw/main/ara.traineddata' -OutFile '%TESSDATA%\ara.traineddata' -UseBasicParsing"
if errorlevel 1 goto dlfail
for %%A in ("%TESSDATA%\ara.traineddata") do set "SZ=%%~zA"
if %SZ% LSS 1000000 goto small
echo.
echo تم. صارت قراءة الصفحات العربية جاهزة.
echo للتحقق: شغّل Check_Setup.cmd، ويجب أن يظهر سطر Tesseract بدون not found.
echo.
pause
exit /b 0

:dlfail
echo.
echo تعذّر التنزيل. تأكد من الاتصال بالإنترنت ثم شغّل هذا الملف مرة أخرى.
echo.
pause
exit /b 1

:small
echo.
echo الملف الذي نزل أصغر من المتوقع، فالتنزيل لم يكتمل.
echo احذف الملف ara.traineddata من مجلد tessdata وأعد المحاولة.
echo.
pause
exit /b 1
