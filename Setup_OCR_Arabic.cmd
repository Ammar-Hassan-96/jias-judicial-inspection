@echo off
rem تجهيز القراءة العربية بخطوة واحدة:
rem 1) ينزّل Tesseract ويثبته صامتًا داخل مجلد البرنامج.
rem 2) ينزّل حزمة اللغة العربية (نحو 12 ميجابايت).
rem 3) يتحقق من الاثنين. يحتاج إنترنت مرة واحدة.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title تجهيز القراءة العربية (OCR)

set "HERE=%~dp0"
set "TESSDIR=%HERE%Tesseract-OCR"
set "TESSDATA=%TESSDIR%\tessdata"
set "SETUP=%TEMP%\jias_tesseract_setup.exe"
set "TESSURL=https://digi.bib.uni-mannheim.de/tesseract/tesseract-ocr-w64-setup-5.4.0.20240606.exe"
set "ARAURL=https://github.com/tesseract-ocr/tessdata_best/raw/main/ara.traineddata"

if exist "%TESSDIR%\tesseract.exe" goto langpack

echo.
echo الخطوة 1 من 3: تنزيل برنامج القراءة Tesseract، حجمه نحو 50 ميجابايت.
echo لا تغلق النافذة.
echo.
if exist "%SETUP%" del /q "%SETUP%" >nul 2>nul
curl.exe -L --fail --retry 2 -o "%SETUP%" "%TESSURL%"
if errorlevel 1 goto dl_fail
if not exist "%SETUP%" goto dl_fail
for %%A in ("%SETUP%") do set "SETUPSIZE=%%~zA"
if %SETUPSIZE% LSS 30000000 goto dl_fail

echo.
echo الخطوة 2 من 3: التثبيت داخل مجلد البرنامج.
echo قد تظهر نافذة صلاحية من Windows، اضغط نعم.
echo.
set "SILENTDIR=%SystemDrive%\JIAS-tesseract"
if exist "%SILENTDIR%" rd /s /q "%SILENTDIR%" >nul 2>nul
start /wait "" "%SETUP%" /S /D=%SILENTDIR%
timeout /t 5 >nul
if not exist "%SILENTDIR%\tesseract.exe" goto manual_install
xcopy /E /I /Y "%SILENTDIR%" "%TESSDIR%" >nul
if not exist "%TESSDIR%\tesseract.exe" goto manual_install
rd /s /q "%SILENTDIR%" >nul 2>nul
echo تم تثبيت Tesseract داخل مجلد البرنامج.
goto langpack

:manual_install
echo.
echo التثبيت الصامت لم ينجح على هذا الجهاز.
echo سأفتح المثبت العادي الآن. في شاشة المجلد اختر هذا المسار:
echo    %TESSDIR%
echo ثم اضغط Next حتى النهاية.
echo.
start /wait "" "%SETUP%"
if exist "%TESSDIR%\tesseract.exe" goto langpack
echo.
echo لم أجد Tesseract بعد التثبيت في: %TESSDIR%
echo أعد تشغيل هذا الملف، أو ثبّته يدويًا في هذا المسار بالضبط.
echo.
pause
exit /b 1

:langpack
if not exist "%TESSDATA%" mkdir "%TESSDATA%"
if exist "%TESSDATA%\ara.traineddata" goto checkara
goto download_ara

:checkara
for %%A in ("%TESSDATA%\ara.traineddata") do set "ARASIZE=%%~zA"
if %ARASIZE% GTR 1000000 goto verify

:download_ara
echo.
echo الخطوة 3 من 3: تنزيل حزمة اللغة العربية، حجمها نحو 12 ميجابايت.
echo.
curl.exe -L --fail --retry 2 -o "%TESSDATA%\ara.traineddata" "%ARAURL%"
if errorlevel 1 goto ara_fail
for %%A in ("%TESSDATA%\ara.traineddata") do set "ARASIZE=%%~zA"
if %ARASIZE% LSS 1000000 goto ara_fail

:verify
echo.
echo التحقق النهائي...
"%TESSDIR%\tesseract.exe" --version >nul 2>nul
if errorlevel 1 goto verify_fail
echo.
echo تم. القراءة العربية جاهزة داخل البرنامج.
echo شغّل Check_Setup.cmd للتأكد، أو ارجع إلى START_HERE.cmd واختر 4.
echo.
pause
exit /b 0

:dl_fail
echo.
echo تعذّر تنزيل Tesseract. تأكد من الاتصال بالإنترنت ثم أعد المحاولة.
echo وإن كان الإنترنت مقطوعًا عندك، نزّل الملف من حاسوب آخر من هذا الرابط:
echo    %TESSURL%
echo ثم ضعه بجوار هذا الملف باسم jias_tesseract_setup.exe، أو ثبّت Tesseract
echo يدويًا في المجلد: %TESSDIR%
echo.
pause
exit /b 1

:ara_fail
echo.
echo تعذّر تنزيل حزمة اللغة العربية. تأكد من الاتصال ثم أعد المحاولة.
echo الملف المطلوب: %ARAURL%
echo ويوضع في: %TESSDATA%\ara.traineddata
echo.
pause
exit /b 1

:verify_fail
echo.
echo ثُبّت Tesseract ونزلت حزمة اللغة، لكن تشغيل البرنامج نفسه لم ينجح.
echo جرّب إعادة تشغيل الجهاز ثم شغّل هذا الملف مرة أخرى.
echo.
pause
exit /b 1
