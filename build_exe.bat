@echo off
rem Builds the complete JIAS folder: every library, every data file, the icon.
rem Stops at the first problem instead of finishing with a folder that looks done.
rem Output: dist\JIAS\JIAS.exe   (ship the whole dist\JIAS folder, zipped)
rem What to check afterwards: CHECK_BUILD_AR.txt
rem This file deletes dist and the PyInstaller cache first, then proves the exe it
rem produced is new: full path, size, modified time and sha256, twice at the end.
setlocal
cd /d "%~dp0"
chcp 65001 >nul

set "JIAS_PYTHON="
if exist ".venv\Scripts\python.exe" set "JIAS_PYTHON=%~dp0.venv\Scripts\python.exe"
if not defined JIAS_PYTHON if exist "runtime\Python313\python.exe" set "JIAS_PYTHON=%~dp0runtime\Python313\python.exe"
if not defined JIAS_PYTHON goto :fix_deps

echo [1/8] this is the interpreter the build uses:
"%JIAS_PYTHON%" check_wheels.py --env
echo [1/8] checking the installed libraries, one by one
"%JIAS_PYTHON%" check_deps.py
if not errorlevel 1 goto :deps_ok

:fix_deps
echo.
echo [1/8] the libraries above are missing: running Install_Requirements.cmd now, one time
call Install_Requirements.cmd /quiet
set "JIAS_PYTHON="
if exist ".venv\Scripts\python.exe" set "JIAS_PYTHON=%~dp0.venv\Scripts\python.exe"
if not defined JIAS_PYTHON if exist "runtime\Python313\python.exe" set "JIAS_PYTHON=%~dp0runtime\Python313\python.exe"
if not defined JIAS_PYTHON (
  echo [STOP] No local Python was found even after Install_Requirements.cmd ran.
  echo        Put the runtime\Python313 folder in this folder, or install free Python 3.11+ from python.org, then run this file again.
  goto :fail
)
echo [1/8] checking the interpreter and the libraries again
"%JIAS_PYTHON%" check_wheels.py --env
"%JIAS_PYTHON%" check_deps.py
if not errorlevel 1 goto :deps_ok
echo.
echo [STOP] The libraries named above are still missing, so nothing was built.
echo        Run the pip command printed above in this folder, then run this file again.
goto :fail

:deps_ok

rem Build start time: the exe must be newer than this, or the build proves nothing.
rem Written to a file by the interpreter itself, never read back through for /f: a path
rem with a space (C:\Users\Gigabyte HP\...) breaks inside a quoted for /f command.
"%JIAS_PYTHON%" -c "import time;open('jias_build_start.txt','w').write(str(int(time.time())))"
if not exist "jias_build_start.txt" (
  echo [STOP] Could not record the build start time. Nothing was built.
  goto :fail
)
echo [2/8] build started at %DATE% %TIME%
echo       building in this folder: %~dp0
echo [2/8] deleting the old dist folder and the PyInstaller cache, so no old exe can survive
if exist "dist" rd /s /q "dist"
if exist "build" rd /s /q "build"
if exist "dist" (
  echo [STOP] The old dist folder could not be deleted, so an old JIAS.exe would stay there.
  echo        Close JIAS.exe if it is running from dist\JIAS, then run this file again.
  goto :fail
)
if exist "build" (
  echo [STOP] The old build folder could not be deleted. Close JIAS.exe, then run this file again.
  goto :fail
)
echo       deleted: %~dp0dist and %~dp0build

echo [3/8] compiling the source and running the automatic checks
"%JIAS_PYTHON%" -m compileall -q .
if errorlevel 1 (
  echo [STOP] The source does not compile. Nothing was built.
  goto :fail
)
"%JIAS_PYTHON%" -m unittest discover -p "test_*.py"
if errorlevel 1 (
  echo [STOP] A check failed. Nothing was built.
  goto :fail
)

echo [4/8] checking what the build would contain
"%JIAS_PYTHON%" verify_exe_bundle.py --release
if errorlevel 1 (
  echo [STOP] The build would be incomplete. Read the lines above; nothing was built.
  goto :fail
)

echo [5/8] installing PyInstaller
"%JIAS_PYTHON%" -m pip install --upgrade pyinstaller
if errorlevel 1 (
  echo [STOP] Could not install PyInstaller. Check the internet connection.
  goto :fail
)

echo [6/8] building, 3 to 10 minutes, do not close this window
"%JIAS_PYTHON%" -m PyInstaller --noconfirm --clean jias.spec
if errorlevel 1 (
  echo [STOP] The build failed. Take a screenshot of this window.
  goto :fail
)
if not exist "dist\JIAS\JIAS.exe" (
  echo [STOP] PyInstaller finished but there is no dist\JIAS\JIAS.exe. Nothing was shipped.
  goto :fail
)

echo [7/8] adding the voice engine and the local AI bundle when they are here
if exist "voice_engine" (
  echo       voice_engine: copying the engine and the 574 MB model, a few minutes
  robocopy "voice_engine" "dist\JIAS\voice_engine" /E /NFL /NDL /NJH /NJS /NP >nul
  if errorlevel 8 (
    echo [STOP] Could not copy voice_engine into the build.
    goto :fail
  )
) else (
  echo       voice_engine: not in this folder, so voice search stays off in this build
)
if exist "offline_ai\ollama\ollama.exe" (
  echo       offline_ai: copying the offline AI bundle, several gigabytes
  robocopy "offline_ai" "dist\JIAS\offline_ai" /E /NFL /NDL /NJH /NJS /NP >nul
  if errorlevel 8 (
    echo [STOP] Could not copy offline_ai into the build.
    goto :fail
  )
) else (
  echo       offline_ai: not in this folder, so the AI bundle travels separately
)

echo [7/8] putting the icons next to JIAS.exe and proving they are there
copy /y "icon.ico" "dist\JIAS\icon.ico" >nul
copy /y "icon-192.png" "dist\JIAS\icon-192.png" >nul
copy /y "icon-512.png" "dist\JIAS\icon-512.png" >nul
if not exist "dist\JIAS\icon.ico" (
  echo [STOP] icon.ico did not reach dist\JIAS. Nothing was shipped.
  goto :fail
)
if not exist "dist\JIAS\icon-192.png" (
  echo [STOP] icon-192.png did not reach dist\JIAS. Nothing was shipped.
  goto :fail
)
if not exist "dist\JIAS\icon-512.png" (
  echo [STOP] icon-512.png did not reach dist\JIAS. Nothing was shipped.
  goto :fail
)
for %%I in ("dist\JIAS\icon.ico") do echo       icon.ico in dist\JIAS: %%~zI bytes
"%JIAS_PYTHON%" -c "import hashlib;print('      icon.ico sha256 in dist:', hashlib.sha256(open(r'dist\JIAS\icon.ico','rb').read()).hexdigest())"

echo [7/8] proving the exe in dist is the one this build wrote
"%JIAS_PYTHON%" verify_build_output.py "dist\JIAS\JIAS.exe"
if errorlevel 1 (
  echo [STOP] The exe in dist is missing or older than this build. Do not ship it.
  goto :fail
)

echo [8/8] checking the built program itself
"dist\JIAS\JIAS.exe" --self-check
if errorlevel 1 (
  echo [STOP] The built program reports a missing library or file. Do not ship it.
  goto :fail
)

echo.
echo [8/8] final proof of the file you are shipping:
"%JIAS_PYTHON%" verify_build_output.py "dist\JIAS\JIAS.exe"
if errorlevel 1 (
  echo [STOP] The final proof failed. Do not ship this folder.
  goto :fail
)
echo DONE. The build is complete: dist\JIAS\
echo Ship the whole dist\JIAS folder as a ZIP, not JIAS.exe alone.
echo If Explorer shows a JIAS.exe with an older date, you are looking at another folder:
echo this build wrote only %~dp0dist\JIAS\JIAS.exe
echo Next: the five checks in CHECK_BUILD_AR.txt, on a computer that never had Python.
pause
exit /b 0

:fail
echo.
echo BUILD STOPPED. Nothing that can be shipped was produced.
pause
exit /b 1
