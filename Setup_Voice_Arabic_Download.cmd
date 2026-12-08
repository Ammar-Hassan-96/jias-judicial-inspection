@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ================================================
echo   Arabic voice engine - one time download
echo ================================================
echo.
echo This file downloads the whisper.cpp engine and the Arabic model from
echo their official sources, checks the fingerprint of each file, and puts
echo them in the voice_engine folder next to the program.
echo No admin rights, and no internet needed after this run.
echo Arabic instructions: see the file "khotwat_tarkeeb_alsawt.txt" in this folder.
echo.

set "ENGINE=voice_engine"
set "ZIP_URL=https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip"
set "ZIP_MD5=0f8d8d2902ff114150fc794d892eb2ae"
set "MODEL_URL=https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin"
set "MODEL_NAME=ggml-large-v3-turbo-q5_0.bin"
set "MODEL_MD5=ad241953f81406aec41cf63bcceea794"

if not exist "%ENGINE%" mkdir "%ENGINE%"
if not exist "%ENGINE%" goto :no_folder

echo [1/3] Downloading the engine (about 9 MB)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; try { Invoke-WebRequest -Uri '%ZIP_URL%' -OutFile '%TEMP%\jias-voice-engine.zip' -UseBasicParsing } catch { exit 1 }"
if errorlevel 1 goto :no_net
if not exist "%TEMP%\jias-voice-engine.zip" goto :no_net

echo [2/3] Checking the engine fingerprint...
for /f %%h in ('powershell -NoProfile -Command "(Get-FileHash -Algorithm MD5 -LiteralPath '%TEMP%\jias-voice-engine.zip').Hash.ToLower()"') do set "GOT=%%h"
if not "%GOT%"=="%ZIP_MD5%" goto :bad_engine

echo       Unpacking the engine files...
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { Expand-Archive -LiteralPath '%TEMP%\jias-voice-engine.zip' -DestinationPath '%TEMP%\jias-voice-engine' -Force } catch { exit 1 }"
if errorlevel 1 goto :bad_engine
copy /y "%TEMP%\jias-voice-engine\Release\whisper-cli.exe" "%ENGINE%\" >nul
for %%f in ("%TEMP%\jias-voice-engine\Release\*.dll") do copy /y "%%f" "%ENGINE%\" >nul
del /q "%TEMP%\jias-voice-engine.zip" >nul 2>&1
rmdir /s /q "%TEMP%\jias-voice-engine" >nul 2>&1
if not exist "%ENGINE%\whisper-cli.exe" goto :bad_engine

echo.
echo [3/3] Downloading the Arabic model (about 550 MB, this takes a while)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; try { Invoke-WebRequest -Uri '%MODEL_URL%' -OutFile '%ENGINE%\%MODEL_NAME%' -UseBasicParsing } catch { exit 1 }"
if errorlevel 1 goto :no_net
if not exist "%ENGINE%\%MODEL_NAME%" goto :no_net

echo       Checking the model fingerprint...
for /f %%h in ('powershell -NoProfile -Command "(Get-FileHash -Algorithm MD5 -LiteralPath '%ENGINE%\%MODEL_NAME%').Hash.ToLower()"') do set "GOT=%%h"
if not "%GOT%"=="%MODEL_MD5%" goto :bad_model

echo.
echo ================================================
echo   DONE. The engine and the Arabic model are in place.
echo   Run Setup_Voice_Arabic.cmd once to check, then start the program.
echo   Nothing is downloaded again, and no audio leaves this computer.
echo ================================================
goto :end

:no_folder
echo [STOP] Could not create the voice_engine folder next to the program.
echo Put this file inside the program folder (next to run.bat) and run it again.
goto :end

:no_net
echo.
echo [STOP] The download did not finish. Usual causes: no internet, the network
echo blocks the download, or antivirus stops PowerShell from writing.
echo Nothing in the program changed. Check the connection and run this file again.
goto :end

:bad_engine
echo.
echo [STOP] The engine file arrived damaged or incomplete (fingerprint mismatch).
echo Delete the voice_engine folder and run this file again.
goto :end

:bad_model
echo.
echo [STOP] The model file arrived damaged or incomplete (fingerprint mismatch).
echo Delete "%ENGINE%\%MODEL_NAME%" and run this file again.
goto :end

:end
echo.
pause
