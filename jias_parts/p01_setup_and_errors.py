from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from pydantic import BaseModel, ValidationError
try:
    from rank_bm25 import BM25Okapi
except ImportError:
    # Fallback only for diagnostics; install requirements for production BM25 ranking.
    class BM25Okapi:
        def __init__(self, corpus):
            self.corpus = [set(doc) for doc in corpus]
        def get_scores(self, query):
            return [sum(1.0 for word in query if word in doc) for doc in self.corpus]
    print("[WARN] rank_bm25 is not installed; using basic local keyword matching.")
import secure_database as sqlite3
import asyncio
import fitz  # PyMuPDF لقراءة PDF
import docx  # python-docx لقراءة وتصدير Word
import docx.enum.text
from docx.shared import Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
import httpx
import hashlib
import hmac
import secrets
import ctypes
import time
import unicodedata
import zipfile
import io
import math
import os
import jias_paths
import lan_access
import re
import json
import mimetypes
from contextlib import closing
from datetime import datetime
from urllib.parse import urlparse, quote

app = FastAPI(title="المرجع في التفتيش القضائي - Backend")



BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Keep mutable data OUTSIDE the application folder so updating code never overwrites work.
# The rule lives in ONE place (jias_paths) so run.bat, the built JIAS.exe and the vault tools
# cannot disagree about where the vault is: a machine with a D: drive keeps using
# D:\JIAS\vault, and the rest use the user's local AppData. JIAS_DATA_DIR still overrides.
APP_DIR = jias_paths.app_dir()          # folder with JIAS.exe (Tesseract-OCR, voice_engine, ollama)
DATA_DIR = jias_paths.data_dir()
DB_NAME = os.path.join(DATA_DIR, "database.db")

# Support/diagnostics: errors (never request contents or client text) go to a local log file in the vault folder.
import logging as _logging
import traceback as _traceback
from logging.handlers import RotatingFileHandler as _RFH
_ERR_LOG = _logging.getLogger("jias.errors")
try:
    _h = _RFH(os.path.join(DATA_DIR, "jias-errors.log"), maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    _h.setFormatter(_logging.Formatter("%(asctime)s %(message)s"))
    _ERR_LOG.addHandler(_h); _ERR_LOG.setLevel(_logging.ERROR)
except OSError:
    pass

@app.exception_handler(Exception)
async def _unhandled_error(request: Request, exc: Exception):
    # Log only the error type, the endpoint path and the code location. Never the body or the text of the case.
    tb = _traceback.extract_tb(exc.__traceback__)[-1:] 
    where = f"{os.path.basename(tb[0].filename)}:{tb[0].lineno}" if tb else "?"
    _ERR_LOG.error("%s on %s %s at %s", type(exc).__name__, request.method, request.url.path, where)
    return JSONResponse(status_code=500, content={"detail": "حدث خطأ غير متوقع داخل البرنامج. لم تُفقد بياناتك. أعد المحاولة، وإن تكرر أرسل ملف jias-errors.log من مجلد الخزنة للدعم."})
_OLD_DB_NAME = os.path.join(APP_DIR, "database.db")
if os.path.isfile(_OLD_DB_NAME) and not os.path.isfile(DB_NAME):
    print("[IMPORTANT] Previous database.db detected beside the app. It has NOT been migrated or deleted.")
    print("[IMPORTANT] Back it up and request a reviewed migration before entering new data.")

# إعدادات المحرك المحلي (يمكن تغييرها بمتغيرات البيئة دون تعديل الكود)
OLLAMA_CHAT_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")
NUM_CTX = int(os.environ.get("OLLAMA_NUM_CTX", "8192"))
# الحد الأقصى للملف الواحد. كان 60 ميجابايت ثابتاً في الكود؛ صار إعداداً يمكن تغييره
# بمتغير البيئة JIAS_MAX_UPLOAD_MB (الافتراضي 4096 = 4 جيجابايت، لأن مكتبة العميل أرشيف 1338 ميجابايت).
# الحد الفعلي الآمن تحدده ذاكرة الجهاز: يُفحص حجم الملف قبل قراءته ويُرفض إن لم تكفِ الذاكرة المتاحة.
MAX_UPLOAD_MB = max(1, int(float(os.environ.get("JIAS_MAX_UPLOAD_MB", "4096"))))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024


def limit_text(mb):
    """الحد كما يُقال للمستخدم: «4 جيجابايت» لا «4096 ميجابايت»."""
    mb = int(mb)
    if mb >= 1024 and mb % 1024 == 0:
        return f"{mb // 1024} جيجابايت"
    if mb > 1024:
        return f"{mb / 1024:.1f} جيجابايت"
    return f"{mb} ميجابايت"
MAX_INSPECTION_CHARS = int(os.environ.get("MAX_INSPECTION_CHARS", "6500"))          # max model input; user is warned of truncation
# No cloud endpoint is permitted in this test build, even if a proxy/system variable is set.
class ConfigRefused(RuntimeError):
    """إعداد يخالف وعد «لا شيء يخرج من الجهاز»: لا يُستكمل الإقلاع به، وparts_loader يرفعه."""


_ollama_url = urlparse(OLLAMA_CHAT_URL)
if _ollama_url.scheme != "http" or _ollama_url.hostname not in ("127.0.0.1", "localhost", "::1"):
    raise ConfigRefused("OLLAMA_URL must point to local Ollama on 127.0.0.1 or localhost.")

# الواجهة تُقدَّم من نفس السيرفر (نفس الأصل) فلا حاجة لفتح CORS للجميع
ALLOWED_ORIGINS = [
    o.strip() for o in os.environ.get(
        "ALLOWED_ORIGINS",
        "http://127.0.0.1:8000,http://localhost:8000"
    ).split(",") if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
