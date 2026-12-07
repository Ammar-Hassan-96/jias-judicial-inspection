@echo off
rem صفحة البداية: كل ما يحتاجه المستخدم من مكان واحد.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title المرجع في التفتيش القضائي

:menu
cls
echo ================================================
echo    المرجع في التفتيش القضائي
echo ================================================
echo.
echo  1  تشغيل البرنامج
echo  2  تجهيز القراءة العربية (يستخدم المثبت الموجود، أو ينزّله هو، ثم اللغة العربية)
echo  3  تجهيز الذكاء الاصطناعي (ينزّل Ollama والنموذج، نحو 4 جيجابايت)
echo  4  فحص التجهيز على هذا الجهاز
echo  5  نسخة احتياطية للخزنة
echo  6  تثبيت متطلبات التشغيل (مرة واحدة، يحتاج إنترنت)
echo  7  تشغيل مع فتح البرنامج على الهاتف أو التابلت (نفس شبكة الواي فاي)
echo  8  تشغيل الذكاء الاصطناعي المحلي من الحزمة المرفقة (بلا إنترنت)
echo  0  خروج
echo.
set "CHOICE="
set /p CHOICE=اكتب رقم الاختيار ثم Enter: 

if "%CHOICE%"=="1" goto run
if "%CHOICE%"=="2" goto ocr
if "%CHOICE%"=="3" goto ai
if "%CHOICE%"=="4" goto check
if "%CHOICE%"=="5" goto backup
if "%CHOICE%"=="6" goto reqs
if "%CHOICE%"=="7" goto wifi
if "%CHOICE%"=="8" goto aioffline
if "%CHOICE%"=="0" goto end
echo اختيار غير معروف. اكتب رقمًا من القائمة.
timeout /t 2 >nul
goto menu

:run
if not exist ".venv\Scripts\python.exe" goto needreqs
call "%~dp0run.bat"
goto end

:ocr
call "%~dp0Setup_OCR_Arabic.cmd"
goto menu

:ai
call "%~dp0Setup_AI_Ollama.cmd"
goto menu

:aioffline
call "%~dp0Setup_AI_Offline.cmd"
goto menu

:check
if not exist ".venv\Scripts\python.exe" goto needreqs
call "%~dp0Check_Setup.cmd"
pause
goto menu

:backup
if not exist ".venv\Scripts\python.exe" goto needreqs
call "%~dp0Vault_Backup_Restore.cmd" backup
goto menu

:reqs
call "%~dp0Install_Requirements.cmd"
goto menu

:wifi
call "%~dp0Run_WiFi.cmd"
goto end

:needreqs
echo.
echo متطلبات التشغيل غير مثبتة بعد على هذا الجهاز.
echo سأشغّل تثبيت المتطلبات الآن، ويحتاج إنترنت مرة واحدة.
echo.
pause
call "%~dp0Install_Requirements.cmd"
goto menu

:end
endlocal
