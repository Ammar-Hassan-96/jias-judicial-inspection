@echo off
rem One-command install or update for JIAS.
rem It does not repeat any step: it calls the same files START_HERE.cmd offers, in order,
rem so there is one behaviour in the project, not two.
rem   install_vX.bat        libraries (once), then the setup check
rem   install_vX.bat /ocr   also set up Arabic reading
rem   install_vX.bat /ai    also set up the bundled local AI
rem   install_vX.bat /all   everything above
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title JIAS install or update

set "MODE=%~1"
set "WANT_OCR="
set "WANT_AI="
if /i "%MODE%"=="/ocr" set "WANT_OCR=1"
if /i "%MODE%"=="/ai" set "WANT_AI=1"
if /i "%MODE%"=="/all" set "WANT_OCR=1"
if /i "%MODE%"=="/all" set "WANT_AI=1"

echo ================================================
echo    JIAS install or update
echo ================================================
echo Folder: %~dp0
echo.

rem ---------- Built program folder: nothing to install, only the side packages ----------
if exist "%~dp0JIAS.exe" goto :built_folder

rem ---------- Source folder: the same steps as START_HERE.cmd ----------
if not exist "%~dp0Install_Requirements.cmd" (
  echo [STOP] Install_Requirements.cmd is not in this folder.
  echo        Run this file from the project folder that contains START_HERE.cmd.
  goto :fail
)
echo [1/3] runtime requirements, once, needs internet
call "%~dp0Install_Requirements.cmd" /quiet
if errorlevel 1 (
  echo [STOP] The runtime requirements did not install. Nothing else was changed.
  goto :fail
)

if defined WANT_OCR (
  echo [2/3] Arabic reading
  call "%~dp0Setup_OCR_Arabic.cmd"
  if errorlevel 1 echo [note] Arabic reading is not set up; the program still runs, OCR stays off.
) else (
  echo [2/3] Arabic reading: skipped. Add /ocr to set it up.
)

if defined WANT_AI (
  echo [3/3] local AI from the bundled package, no internet
  if exist "%~dp0Setup_AI_Offline.cmd" (
    call "%~dp0Setup_AI_Offline.cmd"
    if errorlevel 1 echo [note] The local AI package is not set up; the program still runs.
  ) else (
    echo [note] Setup_AI_Offline.cmd is not in this folder, so the AI step is skipped.
  )
) else (
  echo [3/3] local AI: skipped. Add /ai to set it up from offline_ai.
)

echo.
echo Checking the setup on this computer
call "%~dp0Check_Setup.cmd"
echo.
echo Done. Start the program with START_HERE.cmd and choice 1.
goto :end

:built_folder
echo This is the built program folder, so there is nothing to install here.
if defined WANT_OCR (
  if exist "%~dp0Setup_OCR_Arabic.cmd" (
    echo Setting up Arabic reading
    call "%~dp0Setup_OCR_Arabic.cmd"
  ) else (
    echo [note] Setup_OCR_Arabic.cmd is not in this folder.
  )
)
echo Start the program by running JIAS.exe in this folder.
echo For phone access on the same Wi-Fi network, run Run_WiFi.cmd.
goto :end

:fail
echo.
echo INSTALL STOPPED. Nothing that can be shipped was produced.
pause
exit /b 1

:end
pause
exit /b 0
