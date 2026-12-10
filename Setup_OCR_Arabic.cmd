@echo off
rem Arabic reading setup (OCR). Runs offline when it can, and says plainly when it cannot.
rem 1) uses the Tesseract-OCR folder already in this folder, if present: nothing to download.
rem 2) otherwise copies Tesseract installed on this computer, if present: nothing to download.
rem 3) otherwise downloads and installs it: this step alone needs internet, about 50 MB.
rem 4) always copies the Arabic language data that ships in offline_ocr: never downloaded
rem    unless that file is missing.
rem 5) verifies both. Without Tesseract the program still runs: only reading scanned pages stops.
setlocal enabledelayedexpansion
cd /d "%~dp0"
chcp 65001 >nul
title Arabic reading setup (OCR)

set "HERE=%~dp0"
set "TESSDIR=%HERE%Tesseract-OCR"
set "TESSDATA=%TESSDIR%\tessdata"
set "BUNDLED=%HERE%offline_ocr\ara.traineddata"
set "SETUP=%TEMP%\jias_tesseract_setup.exe"
set "UA=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
set "TESSURL1=https://digi.bib.uni-mannheim.de/tesseract/tesseract-ocr-w64-setup-5.4.0.20240606.exe"
set "TESSURL2=https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.0.20240606/tesseract-ocr-w64-setup-5.4.0.20240606.exe"
set "ARAURL1=https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main/ara.traineddata"
set "ARAURL2=https://cdn.jsdelivr.net/gh/tesseract-ocr/tessdata_best@main/ara.traineddata"

echo ================================================
echo    Arabic reading setup
echo ================================================
echo.
if exist "%BUNDLED%" (
  echo The Arabic language data is inside this folder: offline_ocr\ara.traineddata
  echo It needs no internet. It is copied locally below.
) else (
  echo The Arabic language data is NOT in this folder ^(offline_ocr\ara.traineddata^).
  echo That file can only be fetched from the internet, and without it the program cannot
  echo read Arabic pages at all. Put it back in offline_ocr if you have a copy.
)
echo.

rem ---------- 1) Is Tesseract already in this folder? ----------
if exist "%TESSDIR%\tesseract.exe" (
  echo Tesseract is already in this folder: %TESSDIR%
  echo Nothing to download.
  goto langpack
)

rem ---------- 2) Is Tesseract installed on this computer? ----------
set "SYS="
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" set "SYS=%ProgramFiles%\Tesseract-OCR"
set "PF86=%ProgramFiles(x86)%"
if not defined SYS if exist "%PF86%\Tesseract-OCR\tesseract.exe" set "SYS=%PF86%\Tesseract-OCR"
if not defined SYS if exist "%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe" set "SYS=%LOCALAPPDATA%\Programs\Tesseract-OCR"
if not defined SYS for /f "delims=" %%P in ('where tesseract.exe 2^>nul') do if not defined SYS for %%D in ("%%~dpP") do set "SYS=%%~fD"

if defined SYS (
  echo Found Tesseract installed on this computer in:
  echo    %SYS%
  echo Copying it into this folder instead of downloading a new copy.
  xcopy /E /I /Y "%SYS%" "%TESSDIR%" >nul 2>nul
)
if exist "%TESSDIR%\tesseract.exe" goto langpack

rem ---------- 3) Nothing local: say it plainly, then download ----------
echo.
echo There is no Tesseract program on this computer and none in this folder.
echo Tesseract is a separate Windows program, about 50 MB. It is not part of this project,
echo so it cannot come from the language data in offline_ocr.
echo.
echo What stops without it: reading scanned pages and images ^(OCR^). Everything else in the
echo program works, and the build still completes; the status screen shows OCR as unavailable.
echo.
echo Downloading it NOW NEEDS INTERNET. If this computer has none, stop here and instead copy
echo a Tesseract-OCR folder from a computer that has Tesseract into:
echo    %TESSDIR%
echo.
echo Downloading the installer now, do not close this window.
echo.
if exist "%SETUP%" del /q "%SETUP%" >nul 2>nul
call :getfile "%TESSURL1%" "%SETUP%" 30000000
if not defined OK (
  echo First source failed, trying the second source...
  call :getfile "%TESSURL2%" "%SETUP%" 30000000
)
if not defined OK goto try_winget

:install_silent
echo.
echo Installing into the program folder. A Windows permission window may appear: click Yes.
set "SILENTDIR=%SystemDrive%\JIAS-tesseract"
if exist "%SILENTDIR%" rd /s /q "%SILENTDIR%" >nul 2>nul
start /wait "" "%SETUP%" /S /D=%SILENTDIR%
timeout /t 5 >nul
if not exist "%SILENTDIR%\tesseract.exe" goto manual_install
xcopy /E /I /Y "%SILENTDIR%" "%TESSDIR%" >nul
if not exist "%TESSDIR%\tesseract.exe" goto manual_install
rd /s /q "%SILENTDIR%" >nul 2>nul
echo Tesseract installed inside the program folder.
goto langpack

:try_winget
echo.
echo The direct download did not work. Trying the Windows package manager if available.
where winget >nul 2>nul
if errorlevel 1 goto dl_fail
winget install --id UB-Mannheim.TesseractOCR --exact --silent --accept-package-agreements --accept-source-agreements
timeout /t 5 >nul
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" (
  xcopy /E /I /Y "%ProgramFiles%\Tesseract-OCR" "%TESSDIR%" >nul 2>nul
  if exist "%TESSDIR%\tesseract.exe" (
    echo Tesseract installed from the package manager.
    goto langpack
  )
)
goto dl_fail

:manual_install
echo.
echo The silent install did not work on this computer.
echo Opening the normal installer now. In the folder screen choose this path:
echo    %TESSDIR%
echo then click Next until the end.
echo.
start /wait "" "%SETUP%"
if exist "%TESSDIR%\tesseract.exe" goto langpack
echo.
echo I did not find Tesseract after the install in: %TESSDIR%
echo Run this file again, or install it by hand in exactly this path.
echo.
echo The program and the build still work without it; only reading scanned pages stops.
pause
exit /b 1

:langpack
if not exist "%TESSDATA%" mkdir "%TESSDATA%" >nul 2>nul
"%TESSDIR%\tesseract.exe" --list-langs > "%TEMP%\jias_langs.txt" 2>nul
findstr /i /c:"ara" "%TEMP%\jias_langs.txt" >nul
if not errorlevel 1 goto verify

rem The Arabic data ships inside the program in offline_ocr: copied locally, no internet.
if exist "%BUNDLED%" (
  echo Copying the Arabic language data from inside the program, no internet...
  copy /Y "%BUNDLED%" "%TESSDATA%\ara.traineddata" >nul 2>nul
  "%TESSDIR%\tesseract.exe" --list-langs > "%TEMP%\jias_langs.txt" 2>nul
  findstr /i /c:"ara" "%TEMP%\jias_langs.txt" >nul
  if not errorlevel 1 goto verify
  echo The local copy did not take, so the download is the only way left.
)

echo.
echo The Arabic language data is missing and offline_ocr\ara.traineddata is not here.
echo DOWNLOADING IT NEEDS INTERNET, about 12 MB. Without it the program cannot read Arabic pages.
set "OK="
call :getfile "%ARAURL1%" "%TESSDATA%\ara.traineddata" 1000000
if not defined OK (
  echo First source failed, trying the second source...
  call :getfile "%ARAURL2%" "%TESSDATA%\ara.traineddata" 1000000
)
if not defined OK goto ara_fail

:verify
echo.
echo Final verification...
"%TESSDIR%\tesseract.exe" --version >nul 2>nul
if errorlevel 1 goto verify_fail
"%TESSDIR%\tesseract.exe" --list-langs > "%TEMP%\jias_langs.txt" 2>nul
findstr /i /c:"ara" "%TEMP%\jias_langs.txt" >nul
if errorlevel 1 goto verify_fail
del /q "%TEMP%\jias_langs.txt" >nul 2>nul
echo.
echo Done. Arabic reading is ready inside the program. Nothing was downloaded.
echo Go back to START_HERE.cmd and choose 4 to confirm.
echo.
pause
exit /b 0

:getfile
rem :getfile <url> <dest> <min size>
set "OK="
curl.exe -L --fail --retry 3 --retry-delay 2 --connect-timeout 20 -A "%UA%" -o "%~2" "%~1"
if not exist "%~2" exit /b 1
for %%A in ("%~2") do if %%~zA LSS %~3 exit /b 1
set "OK=1"
exit /b 0

:dl_fail
echo.
echo Could not download Tesseract from any source. Check the internet connection, or that
echo the work network does not block download sites, then try again.
echo If you have no internet here, download the file on another computer from one of these links:
echo    %TESSURL1%
echo    %TESSURL2%
echo then put it next to this file as jias_tesseract_setup.exe, or copy a Tesseract-OCR
echo folder from a computer that has Tesseract into: %TESSDIR%
echo.
echo This is not a broken build: the program and the build both work without Tesseract.
echo Only reading scanned pages and images stops, and the status screen says so.
echo.
pause
exit /b 1

:ara_fail
echo.
echo Could not download the Arabic language data, and offline_ocr\ara.traineddata is missing.
echo The needed file ^(ara.traineddata^) is here:
echo    %ARAURL1%
echo and it goes in: %TESSDATA%\ara.traineddata
echo.
echo This one DOES block Arabic reading completely: the language data is the reading model
echo itself, not an optional extra. Restore offline_ocr\ara.traineddata from the project copy.
echo.
pause
exit /b 1

:verify_fail
echo.
echo Tesseract installed but the final check did not pass, or the Arabic data is unreadable.
echo Try restarting the computer then run this file again.
echo.
pause
exit /b 1
