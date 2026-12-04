@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
python --version
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m pip check
  ".venv\Scripts\python.exe" -c "import fastapi, uvicorn, fitz, docx, httpx, pytesseract, PIL, rank_bm25, sqlcipher3;print('Python libraries and SQLCipher: OK')"
) else (
  echo Virtual environment not created yet. Run Install_Requirements.cmd
)
if exist "%~dp0Tesseract-OCR\tesseract.exe" (
  set "TESSERACT_CMD=%~sdp0Tesseract-OCR\tesseract.exe"
  set "TESSDATA_PREFIX=%~sdp0Tesseract-OCR\tessdata"
  "%~sdp0Tesseract-OCR\tesseract.exe" --list-langs
) else if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" (
  "C:\Program Files\Tesseract-OCR\tesseract.exe" --list-langs
) else (
  echo Tesseract not detected in expected path.
)
echo Model runner (Ollama) is OPTIONAL for opening the UI but required for AI analysis.
where ollama >nul 2>nul && ollama --version || echo Ollama command not available.
pause
