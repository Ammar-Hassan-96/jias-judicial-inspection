@echo off
rem Prepares the offline_ai folder once on a computer with internet, your own,
rem then the folder is copied as it is to the client computer that has no internet.
rem Output: offline_ai\ollama\ollama.exe + offline_ai\ollama\models + OllamaSetup.exe
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title Prepare the local AI bundle for the offline copy

set "MODEL=qwen2.5:3b"
set "BUNDLE=%~dp0offline_ai"
set "OLLAMA_DIR=%BUNDLE%\ollama"
set "MODELS_DIR=%OLLAMA_DIR%\models"
set "SRC=%LOCALAPPDATA%\Programs\Ollama"

if not exist "%SRC%\ollama.exe" (
  echo I did not find Ollama installed on this computer.
  echo Run Setup_AI_Ollama.cmd first, it needs internet once, then run this file again.
  pause
  exit /b 1
)

echo [1/4] Copying the Ollama engine into the bundle...
if not exist "%OLLAMA_DIR%" mkdir "%OLLAMA_DIR%"
xcopy "%SRC%\*" "%OLLAMA_DIR%\" /E /I /Y /Q >nul
if not exist "%MODELS_DIR%" mkdir "%MODELS_DIR%"

echo [2/4] Downloading the model %MODEL% into the bundle, once, needs internet...
set "OLLAMA_MODELS=%MODELS_DIR%"
"%OLLAMA_DIR%\ollama.exe" pull %MODEL%
if errorlevel 1 goto model_fail

echo [3/4] Copying the Ollama installer as a fallback...
set "SETUP=%BUNDLE%\OllamaSetup.exe"
if not exist "%SETUP%" (
  curl.exe -L --fail --retry 2 -A "Mozilla/5.0" -o "%SETUP%" "https://ollama.com/download/OllamaSetup.exe"
)

echo [4/4] Checking the bundle...
"%OLLAMA_DIR%\ollama.exe" list
echo.
echo Done. Copy the whole offline_ai folder next to the program on the client computer,
echo then run Setup_AI_Offline.cmd there once.
echo.
pause
exit /b 0

:model_fail
echo Could not download the model into the bundle. Check the internet connection then try again.
pause
exit /b 1
