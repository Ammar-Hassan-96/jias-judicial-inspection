#!/usr/bin/env bash
# JIAS start for Mac/Linux. Local only (127.0.0.1).
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Run: bash install.sh first"; exit 1; }
# Do NOT force OLLAMA_MODEL here: the app picks the model itself (readiness page, manual or automatic).
export OLLAMA_NUM_CTX="${OLLAMA_NUM_CTX:-8192}"
# Opt-in: key stored as a protected file (needs full-disk encryption: FileVault / LUKS).
export JIAS_KEY_STORAGE="${JIAS_KEY_STORAGE:-file}"
export JIAS_DATA_DIR="${JIAS_DATA_DIR:-$HOME/.jias/vault}"
if ! curl -s --max-time 1 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  command -v ollama >/dev/null && (ollama serve >/dev/null 2>&1 &)
fi
exec .venv/bin/python start_local.py
