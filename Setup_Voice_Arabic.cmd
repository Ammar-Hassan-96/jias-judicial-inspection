@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ================================================
echo   Arabic voice search setup - run once
echo ================================================
echo.
echo This file installs the voice engine only.
echo The voice model ships in the separate bundle, inside the voice_models folder.
echo.

if not exist "voice_models" goto :no_models
if not exist "voice_models\faster-whisper-small-ct2\model.bin" goto :no_model

set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if exist "runtime\Python313\python.exe" if not exist ".venv\Scripts\python.exe" set "PY=runtime\Python313\python.exe"

"%PY%" -c "import faster_whisper" >nul 2>&1
if not errorlevel 1 goto :ready

echo [INSTALL] The voice engine is not installed on this computer. Installing now.
if exist "wheels" goto :from_wheels
"%PY%" -m pip install faster-whisper
goto :verify

:from_wheels
echo [INSTALL] Installing from the wheels folder, no internet needed.
"%PY%" -m pip install --no-index --find-links wheels faster-whisper

:verify
"%PY%" -c "import faster_whisper" >nul 2>&1
if errorlevel 1 goto :failed

:ready
echo.
echo DONE. The voice engine is ready.
echo Start the program with run.bat, then open the assistant panel; the voice button is now enabled.
echo The voice stays on this computer; nothing is uploaded.
goto :end

:no_models
echo [STOP] The folder voice_models is missing next to this file.
echo Unzip the voice bundle JIAS_Voice_Arabic_Setup.zip into this folder first, then run this file again.
goto :end

:no_model
echo [STOP] The model file voice_models\faster-whisper-small-ct2\model.bin is missing.
echo Unzip the voice bundle JIAS_Voice_Arabic_Setup.zip into this folder first, then run this file again.
goto :end

:failed
echo.
echo [STOP] The voice engine did not install.
echo 1. Check the internet connection, then run this file again.
echo 2. If this computer has no internet, put the engine wheel files in a folder named wheels next to this file.

:end
echo.
pause
