#!/usr/bin/env bash
# One command to check everything (Mac/Linux). Synthetic data only. Exit code 0 = all good.
set -e
cd "$(dirname "$0")"
PY=${PY:-.venv/bin/python}; [ -x "$PY" ] || PY=python3
export JIAS_KEY_STORAGE=file
export JIAS_DATA_DIR="$(mktemp -d)"
echo "== 1/4 syntax =="; "$PY" -m compileall -q .
if command -v node >/dev/null; then for j in js/*.js js/parts/*.js; do node --check "$j" || exit 1; done; else echo "(node not installed: JS syntax check skipped)"; fi
echo "== 2/4 code mistakes (pyflakes) =="; "$PY" -m pyflakes $(ls *.py | grep -v '^test_') 2>/dev/null || "$PY" -m pip install -q pyflakes && "$PY" -m pyflakes $(ls *.py | grep -v '^test_')
echo "== 3/4 tests =="; "$PY" -m unittest discover -p 'test_*.py'
echo "== 4/4 package contents =="; for f in index.html js/parts/s01_vault_health_and_core.js style.css main.py manifest.webmanifest sw.js icon-192.png icon-512.png requirements.txt; do [ -f "$f" ] || { echo "MISSING: $f"; exit 1; }; done
echo "ALL CHECKS PASSED"
