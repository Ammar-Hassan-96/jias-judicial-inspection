@echo off
rem تجهيز القراءة العربية بخطوة واحدة:
rem 1) يستخدم Tesseract المثبت على الجهاز إن وُجد، وينسخه داخل مجلد البرنامج.
rem 2) وإلا ينزّله من أكثر من مصدر ويثبته صامتًا.
rem 3) ينزّل حزمة اللغة العربية إن كانت ناقصة.
rem 4) يتحقق من الاثنين. يحتاج إنترنت مرة واحدة فقط لو مش مثبت.
setlocal enabledelayedexpansion
cd /d "%~dp0"
chcp 65001 >nul
title تجهيز القراءة العربية (OCR)

set "HERE=%~dp0"
set "TESSDIR=%HERE%Tesseract-OCR"
set "TESSDATA=%TESSDIR%\tessdata"
set "SETUP=%TEMP%\jias_tesseract_setup.exe"
set "UA=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
set "TESSURL1=https://digi.bib.uni-mannheim.de/tesseract/tesseract-ocr-w64-setup-5.4.0.20240606.exe"
set "TESSURL2=https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.0.20240606/tesseract-ocr-w64-setup-5.4.0.20240606.exe"
set "ARAURL1=https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main/ara.traineddata"
set "ARAURL2=https://cdn.jsdelivr.net/gh/tesseract-ocr/tessdata_best@main/ara.traineddata"

echo ================================================
echo    تجهيز القراءة العربية
echo ================================================
echo.

rem ---------- 1) Tesseract موجود على الجهاز؟ ----------
set "SYS="
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" set "SYS=%ProgramFiles%\Tesseract-OCR"
set "PF86=%ProgramFiles(x86)%"
if not defined SYS if exist "%PF86%\Tesseract-OCR\tesseract.exe" set "SYS=%PF86%\Tesseract-OCR"
if not defined SYS if exist "%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe" set "SYS=%LOCALAPPDATA%\Programs\Tesseract-OCR"
if not defined SYS for /f "delims=" %%P in ('where tesseract.exe 2^>nul') do if not defined SYS for %%D in ("%%~dpP") do set "SYS=%%~fD"

if defined SYS if not exist "%TESSDIR%\tesseract.exe" (
  echo وجدت Tesseract مثبتًا على الجهاز في:
  echo    %SYS%
  echo وسأستخدمه بدل تنزيل نسخة جديدة.
  xcopy /E /I /Y "%SYS%" "%TESSDIR%" >nul 2>nul
)
if exist "%TESSDIR%\tesseract.exe" goto langpack

rem ---------- 2) تنزيل المثبت ----------
echo لم أجد Tesseract على الجهاز، وسأنزّله الآن، حجمه نحو 50 ميجابايت.
echo لا تغلق النافذة.
echo.
if exist "%SETUP%" del /q "%SETUP%" >nul 2>nul
call :getfile "%TESSURL1%" "%SETUP%" 30000000
if not defined OK (
  echo تعذّر المصدر الأول، أجرّب المصدر الثاني...
  call :getfile "%TESSURL2%" "%SETUP%" 30000000
)
if not defined OK goto try_winget

:install_silent
echo.
echo جارٍ التثبيت داخل مجلد البرنامج. قد تظهر نافذة صلاحية من Windows، اضغط نعم.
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

:try_winget
echo.
echo التنزيل المباشر لم ينجح. سأجرّب مدير حزم ويندوز إن كان متاحًا.
where winget >nul 2>nul
if errorlevel 1 goto dl_fail
winget install --id UB-Mannheim.TesseractOCR --exact --silent --accept-package-agreements --accept-source-agreements
timeout /t 5 >nul
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" (
  xcopy /E /I /Y "%ProgramFiles%\Tesseract-OCR" "%TESSDIR%" >nul 2>nul
  if exist "%TESSDIR%\tesseract.exe" (
    echo تم تثبيت Tesseract من مدير الحزم.
    goto langpack
  )
)
goto dl_fail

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
"%TESSDIR%\tesseract.exe" --list-langs > "%TEMP%\jias_langs.txt" 2>nul
findstr /i /c:"ara" "%TEMP%\jias_langs.txt" >nul
if not errorlevel 1 goto verify

rem حزمة العربية تُسلَّم داخل البرنامج في offline_ocr، فتُنسخ محليًا بلا إنترنت.
set "BUNDLED=%HERE%offline_ocr\ara.traineddata"
if exist "%BUNDLED%" (
  echo نسخ حزمة اللغة العربية من داخل البرنامج، بلا إنترنت...
  copy /Y "%BUNDLED%" "%TESSDATA%\ara.traineddata" >nul 2>nul
  "%TESSDIR%\tesseract.exe" --list-langs > "%TEMP%\jias_langs.txt" 2>nul
  findstr /i /c:"ara" "%TEMP%\jias_langs.txt" >nul
  if not errorlevel 1 goto verify
  echo تعذّر النسخ، سأجرّب التنزيل.
)

echo.
echo الخطوة الأخيرة: تنزيل حزمة اللغة العربية، حجمها نحو 12 ميجابايت.
set "OK="
call :getfile "%ARAURL1%" "%TESSDATA%\ara.traineddata" 1000000
if not defined OK (
  echo تعذّر المصدر الأول، أجرّب المصدر الثاني...
  call :getfile "%ARAURL2%" "%TESSDATA%\ara.traineddata" 1000000
)
if not defined OK goto ara_fail

:verify
echo.
echo التحقق النهائي...
"%TESSDIR%\tesseract.exe" --version >nul 2>nul
if errorlevel 1 goto verify_fail
"%TESSDIR%\tesseract.exe" --list-langs > "%TEMP%\jias_langs.txt" 2>nul
findstr /i /c:"ara" "%TEMP%\jias_langs.txt" >nul
if errorlevel 1 goto verify_fail
del /q "%TEMP%\jias_langs.txt" >nul 2>nul
echo.
echo تم. القراءة العربية جاهزة داخل البرنامج.
echo ارجع إلى START_HERE.cmd واختر 4 للتأكد.
echo.
pause
exit /b 0

:getfile
rem :getfile <url> <dest> <min size>
set "OK="
curl.exe -L --fail --retry 3 --retry-delay 2 --connect-timeout 20 -A "%UA%" -o "%~2" "%~1"
if not exist "%~2" exit /b 1
for %%A in ("%~2") do if %%~zA LSS %~3 exit /b 1
set "OK=1"
exit /b 0

:dl_fail
echo.
echo تعذّر تنزيل Tesseract من كل المصادر. تأكد من الاتصال بالإنترنت، أو من أن
echo شبكة العمل لا تمنع مواقع التنزيل، ثم أعد المحاولة.
echo ولو الإنترنت مقطوعًا عندك، نزّل الملف من حاسوب آخر من أحد هذين الرابطين:
echo    %TESSURL1%
echo    %TESSURL2%
echo ثم ضعه بجوار هذا الملف باسم jias_tesseract_setup.exe، أو ثبّت Tesseract
echo يدويًا في المجلد: %TESSDIR%
echo.
pause
exit /b 1

:ara_fail
echo.
echo تعذّر تنزيل حزمة اللغة العربية. تأكد من الاتصال ثم أعد المحاولة.
echo الملف المطلوب (ara.traineddata) من أحد الرابطين:
echo    %ARAURL1%
echo    %ARAURL2%
echo ويوضع في: %TESSDATA%\ara.traineddata
echo.
pause
exit /b 1

:verify_fail
echo.
echo ثُبّت Tesseract لكن التحقق النهائي لم ينجح، أو حزمة العربية غير مقروءة.
echo جرّب إعادة تشغيل الجهاز ثم شغّل هذا الملف مرة أخرى.
echo.
pause
exit /b 1
