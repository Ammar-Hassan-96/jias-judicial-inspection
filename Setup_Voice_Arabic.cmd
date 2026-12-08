@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ================================================
echo   Arabic voice search setup - run once
echo ================================================
echo.
echo This file installs nothing and downloads nothing.
echo It checks the voice engine files and runs a two second test.

set "ENGINE=voice_engine"
set "EXE=%ENGINE%\whisper-cli.exe"
set "MODEL="

if not exist "%ENGINE%" goto :no_engine
if not exist "%EXE%" goto :no_exe
for %%f in ("%ENGINE%\ggml-*.bin") do set "MODEL=%%~ff"
if not defined MODEL goto :no_model

echo Engine: %EXE%
echo Model : %MODEL%
echo.
echo Running the test...
echo.
"%EXE%" -m "%MODEL%" -f "%ENGINE%\selftest.wav" -l ar -t 2 -nt -np
if errorlevel 1 goto :test_failed
echo.
echo DONE. The voice engine works on this computer.
echo Start the program with run.bat, open the assistant panel, and the voice button is enabled.
echo Nothing is uploaded: the voice stays on this computer.
goto :end

:no_engine
echo [STOP] The folder voice_engine is missing next to this file.
echo Unzip the voice bundle JIAS_Voice_Arabic_Setup.zip into this folder first, then run this file again.
goto :end

:no_exe
echo [STOP] voice_engine\whisper-cli.exe is missing.
echo Unzip the voice bundle again and keep the whole voice_engine folder as it is.
goto :end

:no_model
echo [STOP] No ggml model file inside voice_engine.
echo Unzip the voice bundle again and keep the whole voice_engine folder as it is.
goto :end

:test_failed
echo.
echo [STOP] The engine is there but the test did not finish.
echo Send this window as a screenshot; the program itself still works without voice.

:end
echo.
pause
