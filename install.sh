#!/usr/bin/env bash
# JIAS install for Mac/Linux. Free tools only. Run once: bash install.sh
set -e
cd "$(dirname "$0")"
PY=$(command -v python3 || true)
[ -z "$PY" ] && { echo "Python 3.10+ not found. Install free Python from python.org"; exit 1; }
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
if [ -d offline_wheels ]; then
  .venv/bin/python -m pip install --no-index --find-links offline_wheels -r requirements.txt
else
  .venv/bin/python -m pip install -r requirements.txt
fi
.venv/bin/python -m pip check
.venv/bin/python -c "import fastapi,uvicorn,fitz,docx,httpx,pytesseract,PIL,rank_bm25,sqlcipher3;print('Dependencies and SQLCipher: OK')"
command -v tesseract >/dev/null || echo "NOTE: Tesseract OCR not found. Mac: brew install tesseract tesseract-lang | Linux: sudo apt install tesseract-ocr tesseract-ocr-ara"
command -v ollama >/dev/null || echo "NOTE: Ollama not found (needed only for AI). Free from ollama.com, then: ollama pull qwen2.5:3b"
.venv/bin/python check_device.py
echo "Done. Start with: bash run.sh"
