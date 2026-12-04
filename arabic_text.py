# -*- coding: utf-8 -*-
"""تطبيع وتقطيع النص العربي (منقول من main.py دون تغيير في السلوك)."""
import re

_AR_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u0640]")

def normalize_ar(text: str) -> str:
    text = _AR_DIACRITICS.sub("", text or "")
    text = (text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
                .replace("ى", "ي").replace("ة", "ه"))
    return text

def tokenize_ar(text: str):
    text = re.sub(r"[^\w\s]", " ", normalize_ar(text))
    tokens = []
    for w in text.split():
        if len(w) > 4 and w.startswith("ال"):
            w = w[2:]
        if len(w) > 2:
            tokens.append(w)
    return tokens
