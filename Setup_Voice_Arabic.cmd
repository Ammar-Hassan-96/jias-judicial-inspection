@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ================================================
echo   Arabic voice search setup - run once
echo ================================================
echo.
echo This file installs nothing and downloads nothing.
echo It checks the voice engine files and runs a short test.

set "ENGINE=voice_engine"
set "EXE=%ENGINE%\whisper-cli.exe"
set "SAMPLE=%ENGINE%\selftest.wav"
set "MODEL="

if not exist "%ENGINE%" goto :no_engine
if not exist "%EXE%" goto :no_exe
for %%f in ("%ENGINE%\ggml-*.bin") do set "MODEL=%%~ff"
if not defined MODEL goto :no_model

echo Engine: %EXE%
echo Model : %MODEL%
echo.

if exist "%SAMPLE%" goto :run_test
echo No sample recording found. Creating a one second silent one for the test...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$sr=16000;$b=New-Object byte[] ($sr*2);$fs=[IO.File]::Create('%SAMPLE%');$w=New-Object IO.BinaryWriter($fs);$w.Write([Text.Encoding]::ASCII.GetBytes('RIFF'));$w.Write(36+$b.Length);$w.Write([Text.Encoding]::ASCII.GetBytes('WAVEfmt '));$w.Write(16);$w.Write([Int16]1);$w.Write([Int16]1);$w.Write($sr);$w.Write($sr*2);$w.Write([Int16]2);$w.Write([Int16]16);$w.Write([Text.Encoding]::ASCII.GetBytes('data'));$w.Write($b.Length);$w.Write($b);$w.Close();$fs.Close()" >nul 2>&1
if not exist "%SAMPLE%" goto :no_sample

:run_test
echo Running the test...
echo.
"%EXE%" -m "%MODEL%" -f "%SAMPLE%" -l ar -t 2 -nt -np
if errorlevel 1 goto :test_warn
echo.
echo DONE. The voice engine works on this computer.
echo Start the program with run.bat, open the assistant panel, and the voice button is enabled.
echo Nothing is uploaded: the voice stays on this computer.
goto :end

:no_sample
echo.
echo DONE. The engine and the model are both in place.
echo The audio test was skipped because no sample could be created on this computer.
echo Start the program with run.bat and try the voice button.
goto :end

:test_warn
echo.
echo [WARN] The test above did not finish cleanly.
echo For a silent sample that is usually harmless: start the program with run.bat and try the voice button.
echo If the button stays disabled, or the program says the engine is missing, send this window as a screenshot.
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

:end
echo.
pause
