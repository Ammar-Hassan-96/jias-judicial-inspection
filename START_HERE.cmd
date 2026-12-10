@echo off
rem Start page: everything the user needs in one place.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title Judicial Inspection Reference

:menu
cls
echo ================================================
echo    Judicial Inspection Reference
echo ================================================
echo.
echo  1  Run the program
echo  2  Set up Arabic reading: uses the installed copy, or downloads it, then the Arabic data
echo  3  Set up local AI: downloads Ollama and the model, about 4 GB
echo  4  Check the setup on this computer
echo  5  Vault backup
echo  6  Install the runtime requirements, once, needs internet
echo  7  Run and open the program on your phone or tablet, same Wi-Fi network
echo  8  Run local AI from the bundled package, no internet
echo  9  Install or update everything at once (install_vX.bat)
echo  0  Exit
echo.
set "CHOICE="
set /p CHOICE=Enter the choice number then press Enter: 

if "%CHOICE%"=="1" goto run
if "%CHOICE%"=="2" goto ocr
if "%CHOICE%"=="3" goto ai
if "%CHOICE%"=="4" goto check
if "%CHOICE%"=="5" goto backup
if "%CHOICE%"=="6" goto reqs
if "%CHOICE%"=="7" goto wifi
if "%CHOICE%"=="8" goto aioffline
if "%CHOICE%"=="9" goto installupdate
if "%CHOICE%"=="0" goto end
echo Unknown choice. Enter a number from the list.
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
echo The runtime requirements are not installed on this computer yet.
echo I will run the requirements install now; it needs internet once.
echo.
pause
call "%~dp0Install_Requirements.cmd"
goto menu

:installupdate
call "%~dp0install_vX.bat" /all
goto menu

:end
endlocal
