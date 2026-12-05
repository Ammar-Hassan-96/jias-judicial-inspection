@echo off
rem صفحة البداية: كل ما يحتاجه المستخدم من خطوة واحدة.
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
echo  2  تجهيز القراءة العربية (مرة واحدة، نحو 12 ميجابايت)
echo  3  تجهيز الذكاء الاصطناعي (مرة واحدة، نحو 2 جيجابايت)
echo  4  فحص التجهيز على هذا الجهاز
echo  5  نسخة احتياطية للخزنة
echo  0  خروج
echo.
set "CHOICE="
set /p CHOICE=اكتب رقم الاختيار ثم Enter: 

if "%CHOICE%"=="1" goto run
if "%CHOICE%"=="2" goto ocr
if "%CHOICE%"=="3" goto ai
if "%CHOICE%"=="4" goto check
if "%CHOICE%"=="5" goto backup
if "%CHOICE%"=="0" goto end
echo اختيار غير معروف. اكتب رقمًا من القائمة.
timeout /t 2 >nul
goto menu

:run
call "%~dp0run.bat"
goto end

:ocr
call "%~dp0Setup_OCR_Arabic.cmd"
goto menu

:ai
call "%~dp0Setup_AI_Ollama.cmd"
goto menu

:check
call "%~dp0Check_Setup.cmd"
pause
goto menu

:backup
call "%~dp0Vault_Backup_Restore.cmd" backup
goto menu

:end
endlocal
