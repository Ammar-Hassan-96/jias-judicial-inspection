@echo off
rem Run local AI on a computer with no internet, from the bundled package.
rem Run once after copying the offline_ai folder next to the program.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title Run local AI from the bundle

set "MODEL=qwen2.5:3b"
set "OLLAMA="
if exist "%~dp0offline_ai\ollama\ollama.exe" set "OLLAMA=%~dp0offline_ai\ollama\ollama.exe"
if not defined OLLAMA if exist "%~dp0ollama\ollama.exe" set "OLLAMA=%~dp0ollama\ollama.exe"
if not defined OLLAMA if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"

if not defined OLLAMA (
  if exist "%~dp0offline_ai\OllamaSetup.exe" (
    echo Installing the Ollama engine from the bundle...
    start /wait "" "%~dp0offline_ai\OllamaSetup.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER
    timeout /t 8 >nul
    if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
  )
)

if not defined OLLAMA (
  echo I did not find the Ollama engine or the offline_ai bundle next to the program.
  echo Copy the offline_ai folder as it is next to the program, then run this file again.
  pause
  exit /b 1
)

rem Models are read from inside the bundle when present, so nothing is downloaded.
if exist "%~dp0offline_ai\ollama\models" set "OLLAMA_MODELS=%~dp0offline_ai\ollama\models"
if not defined OLLAMA_MODELS if exist "%~dp0ollama\models" set "OLLAMA_MODELS=%~dp0ollama\models"

echo Starting the engine in the background...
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
echo Done. Local AI runs from the bundle, with no internet.
echo Open the program and use the assistant as usual.
pause
exit /b 0

:nomodel
echo.
echo The engine runs, but the model is not inside the bundle.
echo On a computer with internet: run prepare_offline_ai_bundle.cmd then copy offline_ai again.
pause
exit /b 1

:failed
echo.
echo The engine did not start. Restart the computer then run this file again.
pause
exit /b 1
