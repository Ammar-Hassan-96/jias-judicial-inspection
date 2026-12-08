@echo off
rem Builds the single-file JIAS.exe from source. Needs Python and the libraries installed, see Install_Requirements.cmd.
rem Output: dist\JIAS.exe
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "JIAS_PYTHON="
if exist ".venv\Scripts\python.exe" set "JIAS_PYTHON=%~dp0.venv\Scripts\python.exe"
if not defined JIAS_PYTHON if exist "runtime\Python313\python.exe" set "JIAS_PYTHON=%~dp0runtime\Python313\python.exe"
if not defined JIAS_PYTHON (
  echo Local Python was not found. Run Install_Requirements.cmd first.
  pause
  exit /b 1
)
"%JIAS_PYTHON%" -m pip install --upgrade pyinstaller
if errorlevel 1 (
  echo Could not install PyInstaller. Check the internet connection and try again.
  pause
  exit /b 1
)
"%JIAS_PYTHON%" -m PyInstaller --noconfirm --clean jias.spec
if errorlevel 1 (
  echo Build failed. Take a screenshot of this window.
  pause
  exit /b 1
)
echo.
echo Done. The file is: dist\JIAS.exe
echo Put it in a folder of its own, and beside it (if you want them):
echo   Tesseract-OCR\  for scanned pages
echo   ollama\         for the generative analysis
pause
endlocal
