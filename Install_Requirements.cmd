@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
rem /quiet : no key press and no question, so build_exe.bat can call this file and continue.
set "QUIET="
if /i "%~1"=="/quiet" set "QUIET=1"
set "BASEPY="
if exist "runtime\Python313\python.exe" set "BASEPY=runtime\Python313\python.exe"
if not defined BASEPY where python >nul 2>nul && set "BASEPY=python"
if not defined BASEPY (
  echo No Python found. Put the bundled runtime\Python313 folder here, or install free Python 3.11+ from python.org.
  if not defined QUIET pause
  exit /b 1
)

:make_venv
if exist ".venv\Scripts\python.exe" goto :have_venv
echo Creating the local .venv folder, one time...
"%BASEPY%" -m venv ".venv"
if errorlevel 1 goto error

:have_venv
echo.
echo This is the interpreter the program will run on:
".venv\Scripts\python.exe" check_wheels.py --env
echo.
echo Checking that interpreter against the offline wheels...
".venv\Scripts\python.exe" check_wheels.py --dir "offline_wheels" --requirements requirements.txt
if errorlevel 3 goto :wrong_python
if errorlevel 2 goto :online_install
goto :offline_install

:offline_install
echo.
echo Installing from the offline_wheels folder only, no internet needed...
".venv\Scripts\python.exe" -m pip install --only-binary numpy,PyMuPDF,Pillow,cryptography,pydantic-core,sqlcipher3 --no-index --find-links "offline_wheels" -r requirements.txt
if errorlevel 1 goto :online_install
goto :check

:online_install
echo.
echo Installing what is missing from the internet. Local wheels are used where they match.
echo Compiled packages are taken as prebuilt wheels only: this project never compiles them.
".venv\Scripts\python.exe" -m pip install --only-binary numpy,PyMuPDF,Pillow,cryptography,pydantic-core,sqlcipher3 --find-links "offline_wheels" -r requirements.txt
if errorlevel 1 goto error
goto :check

:check
echo.
echo Checking that nothing is broken in the installed set...
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto error
echo.
echo Checking the libraries one by one...
".venv\Scripts\python.exe" check_deps.py
if errorlevel 1 goto error
".venv\Scripts\python.exe" check_device.py
echo.
echo Installation completed. Start the system with run.bat.
if not defined QUIET pause
exit /b 0

:wrong_python
echo.
if defined QUIET (
  echo A build cannot answer a question, so the internet install runs now.
  goto :online_install
)
choice /c 12 /n /m "Press 1 to install from the internet now, or 2 to rebuild the .venv with Python 3.13: "
if errorlevel 2 goto :rebuild_313
goto :online_install

:rebuild_313
echo.
echo Rebuilding the .venv with Python 3.13. The old .venv is deleted first, and every
echo library is installed again after that.
if exist "runtime\Python313\python.exe" (
  rd /s /q ".venv"
  "runtime\Python313\python.exe" -m venv ".venv"
  if errorlevel 1 goto error
  goto :have_venv
)
py -3.13 -c "import sys" >nul 2>nul
if errorlevel 1 goto :no_py313
rd /s /q ".venv"
py -3.13 -m venv ".venv"
if errorlevel 1 goto error
goto :have_venv

:no_py313
echo.
echo [STOP] Python 3.13 is not on this computer: there is no runtime\Python313 folder here,
echo        and no py launcher for 3.13. Put the bundled runtime\Python313 folder next to
echo        this file, or install Python 3.13 64-bit from python.org, then run this file again.
echo        Nothing was deleted: your .venv is exactly as it was.
if not defined QUIET pause
exit /b 1

:error
echo.
echo Installation failed. Here is what stopped it:
if exist ".venv\Scripts\python.exe" ".venv\Scripts\python.exe" check_wheels.py --diagnose
echo.
echo Nothing else was changed, and you can run this file again at any time.
if not defined QUIET pause
exit /b 1
