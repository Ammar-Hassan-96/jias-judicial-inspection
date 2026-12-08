@echo off
rem One-step local AI setup:
rem 1) downloads Ollama and installs it silently if it is not installed.
rem 2) downloads the qwen2.5:3b model.
rem 3) verifies that it works. Needs internet once.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title Local AI setup

set "HERE=%~dp0"
set "SETUP=%TEMP%\jias_ollama_setup.exe"
set "UA=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
set "OLLAMAURL=https://ollama.com/download/OllamaSetup.exe"
set "OLLAMAURL2=https://github.com/ollama/ollama/releases/latest/download/OllamaSetup.exe"
set "MODEL=qwen2.5:3b"
set "OLLAMA="

if exist "%HERE%ollama\ollama.exe" set "OLLAMA=%HERE%ollama\ollama.exe"
if defined OLLAMA goto have
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if defined OLLAMA goto have
where ollama.exe >nul 2>nul
if not errorlevel 1 set "OLLAMA=ollama.exe"
if defined OLLAMA goto have

echo.
echo Step 1 of 3: downloading the Ollama engine, about 2 GB.
echo Do not close this window. The download may take 15 minutes or more depending on your connection.
echo.
if exist "%SETUP%" del /q "%SETUP%" >nul 2>nul
set "GOT="
curl.exe -L --fail --retry 3 --retry-delay 2 --connect-timeout 20 -A "%UA%" -o "%SETUP%" "%OLLAMAURL%"
if exist "%SETUP%" for %%A in ("%SETUP%") do if %%~zA GEQ 200000000 set "GOT=1"
if not defined GOT (
  echo First source failed, trying GitHub directly...
  curl.exe -L --fail --retry 3 --retry-delay 2 --connect-timeout 20 -A "%UA%" -o "%SETUP%" "%OLLAMAURL2%"
  if exist "%SETUP%" for %%A in ("%SETUP%") do if %%~zA GEQ 200000000 set "GOT=1"
)
if not defined GOT goto dl_fail

echo.
echo Step 2 of 3: silent install. No windows will appear.
echo.
start /wait "" "%SETUP%" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER
timeout /t 8 >nul
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if defined OLLAMA goto have

echo.
echo I did not find Ollama after the silent install. Opening the normal installer: click Install then Finish.
echo.
start /wait "" "%SETUP%"
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if defined OLLAMA goto have
echo.
echo The Ollama install did not complete. Restart the computer then run this file again.
echo.
pause
exit /b 1

:have
echo.
echo Found Ollama in: %OLLAMA%
echo Starting it in the background...
start "" /B "%OLLAMA%" serve >nul 2>nul
set "TRIES=0"
:wait_srv
"%OLLAMA%" list >nul 2>nul
if not errorlevel 1 goto srv_ok
set /a TRIES+=1
if %TRIES% GEQ 8 goto srv_ok
timeout /t 5 >nul
goto wait_srv
:srv_ok

echo.
echo Step 3 of 3: downloading the model %MODEL%, about 2 GB.
echo Do not close this window.
echo.
"%OLLAMA%" pull %MODEL%
if errorlevel 1 goto model_fail

echo.
echo Verifying the model...
"%OLLAMA%" list > "%TEMP%\jias_ollama_list.txt" 2>nul
findstr /C:"qwen2.5" "%TEMP%\jias_ollama_list.txt" >nul
if errorlevel 1 goto model_fail
del /q "%TEMP%\jias_ollama_list.txt" >nul 2>nul

echo.
echo Done. Local AI is ready.
echo Open the program, then the local readiness page, and pick the model.
echo If your computer has 16 GB or more and you want a more accurate model: open this file in a text
echo editor and change the line set "MODEL=qwen2.5:3b" to qwen2.5:7b then run it.
echo.
pause
exit /b 0

:dl_fail
echo.
echo Could not download Ollama. Check the internet connection then try again.
echo If you have no internet here, download it on another computer from one of these links:
echo    %OLLAMAURL%
echo    %OLLAMAURL2%
echo and install it on this computer, then run this file again.
echo.
pause
exit /b 1

:model_fail
echo.
echo Ollama downloaded but the model did not finish.
echo Check the internet and that Ollama is running, then run this file again.
echo If the error repeats: open a command window and type: ollama pull %MODEL%
echo.
pause
exit /b 1
