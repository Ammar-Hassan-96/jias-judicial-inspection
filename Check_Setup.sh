#!/usr/bin/env bash
# Quick "is my computer ready?" check for Mac/Linux.
cd "$(dirname "$0")"
ok(){ echo "[OK]   $1"; }; bad(){ echo "[MISSING] $1  ->  $2"; }
[ -x .venv/bin/python ] && ok "Python environment" || bad "Python environment" "run: bash install.sh"
command -v tesseract >/dev/null && { tesseract --list-langs 2>/dev/null | grep -q '^ara$' && ok "Tesseract + Arabic" || bad "Arabic OCR data" "install tesseract-ocr-ara (Linux) or tesseract-lang (Mac)"; } || bad "Tesseract OCR" "Mac: brew install tesseract tesseract-lang | Linux: sudo apt install tesseract-ocr tesseract-ocr-ara"
command -v ollama >/dev/null && { curl -s --max-time 2 http://127.0.0.1:11434/api/tags | grep -q "qwen2.5" && ok "Ollama + qwen2.5 model" || bad "AI model" "run: ollama pull qwen2.5:3b"; } || bad "Ollama (AI)" "free from ollama.com (the app still works without it for OCR and reading)"
echo "Free disk space: $(df -h . | awk 'NR==2{print $4}')"
echo "Vault folder: ${JIAS_DATA_DIR:-$HOME/.jias/vault}"
echo "Error log (send this to support if something fails): ${JIAS_DATA_DIR:-$HOME/.jias/vault}/jias-errors.log"
