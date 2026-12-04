# -*- coding: utf-8 -*-
"""استرجاع المقاطع من المكتبة المعتمدة فقط (محلي). يحسّن اختيار المقاطع التي يراها النموذج:
- تطبيع وتجذيع عربي أقوى (حروف الجر والعطف + ال + لواحق الجمع والضمائر)
- دمج BM25 مع تشابه مقاطع الحروف (Reciprocal Rank Fusion) لتحمّل اختلاف الصياغة
- عدد مقاطع أكبر قليلًا (4) مع حدّ أدنى للصلة، وكل مقطع يحمل مصدره."""
import re
try:
    from rank_bm25 import BM25Okapi
except ImportError:  # احتياط
    BM25Okapi = None
_DIAC = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u0640]")
_PRE = ("وال", "بال", "لل", "فال", "كال", "ال", "و", "ب", "ل", "ف")
_SUF = ("ات", "ون", "ين", "ان", "ها", "هم", "ه", "ي", "ه")

def norm(t):
    t = _DIAC.sub("", t or "")
    return t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")

def stem(w):
    for p in _PRE:
        if w.startswith(p) and len(w) - len(p) >= 3: w = w[len(p):]; break
    for s in _SUF:
        if w.endswith(s) and len(w) - len(s) >= 3: w = w[:-len(s)]; break
    return w

def tokens(text):
    return [stem(w) for w in re.sub(r"[^\w\s]", " ", norm(text)).split() if len(w) > 2]

def _grams(toks):
    out = set()
    for w in toks:
        w = f"#{w}#"
        out.update(w[i:i + 3] for i in range(len(w) - 2))
    return out

def rank(blobs, query, k=4):
    """يعيد [(index, score)] الأعلى صلة. blobs: نصوص البحث لكل مقطع."""
    toks = [tokens(b) for b in blobs]; q = tokens(query)
    if not toks or not q: return []
    if BM25Okapi is not None:
        bm = list(BM25Okapi(toks).get_scores(q))
    else:
        qs = set(q); bm = [float(len(qs & set(t))) for t in toks]
    qg = _grams(q)
    jac = []
    for t in toks:
        g = _grams(t); jac.append(len(qg & g) / (len(qg) or 1))
    r1 = sorted(range(len(blobs)), key=lambda i: -bm[i]); r2 = sorted(range(len(blobs)), key=lambda i: -jac[i])
    rrf = [0.0] * len(blobs)
    for r, i in enumerate(r1): rrf[i] += 1 / (60 + r)
    for r, i in enumerate(r2): rrf[i] += 1 / (60 + r)
    order = sorted(range(len(blobs)), key=lambda i: -rrf[i])
    best = jac[order[0]] if order else 0
    # حدّ أدنى للصلة: لا نعطي النموذج مقاطع بلا صلة فعلية
    return [(i, rrf[i]) for i in order[:k] if bm[i] > 0 or jac[i] >= max(0.08, 0.5 * best)]
