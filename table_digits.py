# -*- coding: utf-8 -*-
"""قراءة أرقام خلايا الجدول خليةً خلية بدل الاعتماد على قراءة الصفحة كاملة.

قراءة الصفحة كاملة تفشل في الأرقام المفردة: الرقم في مسح عادي ارتفاعه تسع بكسلات،
وقارئ النص العربي في Tesseract مدرَّب على كلام متصل لا على «١٠٠» وحده. هنا تُقرأ كل
خلية رقمية على حدة: يُقطع إطار الجدول، ويُقصّ الحبر على حدوده، ويُكبَّر إلى ارتفاع
~٦٤ بكسل، ثم تُقرأ بقائمة محارف رقمية فقط. وقارئ ثانٍ يطابق أشكال الحبر مع أشكال
أرقام مرسومة مسبقًا، لأن Tesseract يقرأ «٤٥» المفردة صفرًا في كل مقياس.

القاعدة: لا يُكتب رقم لم يتفق عليه القارئان إلا إذا كان الشكل مطابقًا بدرجة موثوقة،
وما لم يُحسم يُعلَّم بعلامة تأكيد بدل أن يُخمَّن.
"""
import base64
import json
import os
import re

import numpy as np
from PIL import Image

_HERE = os.path.dirname(os.path.abspath(__file__))
_TPL_PATH = os.path.join(_HERE, "table_digit_templates.json")

AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"
ASCII_DIGITS = "0123456789"
_AR2EN = {ord(a): e for a, e in zip(AR_DIGITS, ASCII_DIGITS)}
_EN2AR = {ord(e): a for a, e in zip(AR_DIGITS, ASCII_DIGITS)}
NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
# لا مسافة في القائمة: مسافة في القائمة تسمح بـ«1 05» حيث تقول الصفحة ١٠٥
WHITELIST = ASCII_DIGITS + AR_DIGITS + "٪%.,+-=/"
TEMPLATE_CONFIDENT = 0.18   # حدّ المسافة الذي قِيس عنده أن مطابقة الشكل موثوقة
MARK = "؟"

_TEMPLATES = None
# مسار حزمة Tesseract العربية يمرّره البرنامج (p06) قبل أول قراءة؛ بلا هذا المسار
# لا يجد tesseract اللغة العربية ويصمت، فيبقى قارئ الأشكال وحده
TESSDATA_CONFIG = ""


def to_ascii_digits(text):
    return (text or "").translate(_AR2EN)


def to_arabic_digits(text):
    return (text or "").translate(_EN2AR)


def numbers_in(text):
    """الأرقام داخل نص خلية، بعد توحيد العربية الهندية على ASCII وحذف الأصفار البادئة."""
    if not text:
        return []
    t = to_ascii_digits(text).replace("٫", ".").replace("٬", ",")
    out = []
    for n in NUM_RE.findall(t):
        if len(n) > 1 and n[0] == "0" and n[1] != ".":
            n = n.lstrip("0") or "0"
        out.append(n)
    return out


def _load_templates():
    global _TEMPLATES
    if _TEMPLATES is None:
        try:
            with open(_TPL_PATH, encoding="utf-8") as f:
                raw = json.load(f)
            grid = int(raw.get("grid", 24))
            pools = {"ascii": [], "arabic": []}
            for t in raw.get("templates", []):
                bits = np.unpackbits(np.frombuffer(base64.b64decode(t["bits"]), dtype=np.uint8))
                if bits.size != grid * grid:
                    continue
                pools.setdefault(t["script"], []).append((t["char"], bits.reshape(grid, grid).astype(np.float32)))
            _TEMPLATES = (grid, pools)
        except Exception:
            _TEMPLATES = (24, {"ascii": [], "arabic": []})
    return _TEMPLATES


def _norm_glyph(ink, grid):
    rows = np.where(ink.any(axis=1))[0]
    cols = np.where(ink.any(axis=0))[0]
    if len(rows) == 0 or len(cols) == 0:
        return None
    c = ink[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    img = Image.fromarray((~c * 255).astype(np.uint8)).resize((grid, grid), Image.BILINEAR)
    return (np.array(img) < 128).astype(np.float32)


def clean_crop(gray, box, trim_frac=0.14, target_h=64, pad=20):
    """باطن الخلية فقط: يُحذف إطار الجدول، ويُقصّ الحبر على حدوده، ويُكبَّر الرقم."""
    x0, y0, x1, y1 = box
    dx = max(1, int((x1 - x0) * trim_frac))
    dy = max(2, int((y1 - y0) * trim_frac))
    c = gray[y0 + dy:y1 - dy, x0 + dx:x1 - dx]
    if c.size == 0:
        return None
    # خطوط الجدول السميكة تبقى في القصّ فتختلط بالأرقام: تُحذف الصفوف والأعمدة التي
    # معظمها حبر قبل البحث عن حدود الرقم
    ink = c < 160
    if ink.any():
        rows_ink = ink.mean(axis=1)
        cols_ink = ink.mean(axis=0)
        keep_r = np.where(rows_ink < 0.6)[0]
        keep_c = np.where(cols_ink < 0.6)[0]
        if len(keep_r) > 2 and len(keep_c) > 2:
            c = c[keep_r[0]:keep_r[-1] + 1, keep_c[0]:keep_c[-1] + 1]
    rows = np.where(ink.any(axis=1))[0]
    cols = np.where(ink.any(axis=0))[0]
    if len(rows) == 0 or len(cols) == 0:
        return None
    c = c[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    h, w = c.shape
    sc = max(1.0, target_h / float(h))
    img = Image.fromarray(c).resize((max(1, int(w * sc)), max(1, int(h * sc))), Image.LANCZOS)
    canvas = Image.new("L", (img.width + 2 * pad, img.height + 2 * pad), 255)
    canvas.paste(img, (pad, pad))
    return canvas


def _components(ink, min_px=10, min_h_frac=0.22):
    """مكوّنات الحبر المتصلة، وتُدمج المتقاطعة أفقيًا لأن الرمز الواحد قد ينكسر."""
    h, w = ink.shape
    seen = np.zeros_like(ink, dtype=bool)
    comps = []
    for y in range(h):
        for x in range(w):
            if ink[y, x] and not seen[y, x]:
                stack = [(y, x)]
                seen[y, x] = True
                pts = []
                while stack:
                    cy, cx = stack.pop()
                    pts.append((cy, cx))
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < h and 0 <= nx < w and ink[ny, nx] and not seen[ny, nx]:
                                seen[ny, nx] = True
                                stack.append((ny, nx))
                ys = [p[0] for p in pts]
                xs = [p[1] for p in pts]
                comps.append([min(xs), min(ys), max(xs) + 1, max(ys) + 1, len(pts)])
    comps = [c for c in comps if c[4] >= min_px]
    if not comps:
        return []
    maxh = max(c[3] - c[1] for c in comps)
    comps = [c for c in comps if (c[3] - c[1]) >= min_h_frac * maxh]
    comps.sort(key=lambda c: c[0])
    merged = []
    for c in comps:
        if merged and c[0] < merged[-1][2] - 2 and c[3] > merged[-1][3]:
            merged[-1][2] = max(merged[-1][2], c[2])
            merged[-1][3] = max(merged[-1][3], c[3])
        else:
            merged.append(list(c))
    return merged


def _percent_component(comps, ink_h):
    """علامة النسبة المئوية شكل لا محرف: دائرة صغيرة عالية فوق الأرقام.

    القياس على الشكل يفصلها عن الرقم ٦ الذي يشبهها، وعن الصفر ٠ الذي هو نقطة صغيرة
    لكنها في أسفل السطر لا أعلاه.
    """
    if not comps:
        return None
    maxh = max(c[3] - c[1] for c in comps)
    for c in comps:
        h = c[3] - c[1]
        if h <= 0.6 * maxh and c[1] <= 0.45 * ink_h:
            return c
    return None


PCT_BAND = 0.12


def _percent_dist(v, pool):
    """أقرب شكل ٪ في القوالب لهذا المكوّن. الشكل وحده لا يكفي: يُقاس بالمطابقة."""
    if not pool:
        return 1.0
    return min(float(np.abs(t[1] - v).mean()) for _c, t in pool)


def _is_mark(comp, maxh, dist):
    """علامة ليست رقمًا: خط رفيع بطول الأرقام لا يشبه أي رقم.

    في مسح عادي تُقرأ علامة النسبة ٪ كخط رفيع عالي يشبه ٦ بشكل سيئ (مسافة 0.32)
    بينما الأرقام الحقيقية تطابق أشكالها بمسافة 0.07-0.20. الصفر ٠ نقطة صغيرة
    أيضًا، لكنها تطابق شكلها جيدًا، وهذا هو الفرق الذي يفصل العلامة عن الرقم.
    """
    h = comp[3] - comp[1]
    w = comp[2] - comp[0]
    return h > 0.8 * maxh and dist > 0.28 and w <= 0.8 * h


def template_read(img):
    """قراءة الخلية بمطابقة الأشكال. تُرجع (أرقام، مسافة، هل فيها علامة نسبة)."""
    grid, pools = _load_templates()
    a = np.array(img)
    ink = a < 160
    comps = _components(ink)
    if not comps:
        return [], 1.0, False
    maxh = max(c[3] - c[1] for c in comps)
    per, percent = [], False
    for comp in comps:
        x0, y0, x1, y1, _n = comp
        v = _norm_glyph(a[y0:y1, x0:x1] < 160, grid)
        if v is None:
            continue
        scores = {}
        for script in ("arabic", "ascii"):
            pool = pools.get(script) or []
            if not pool:
                continue
            best = min(pool, key=lambda t: float(np.abs(t[1] - v).mean()))
            scores[script] = (float(np.abs(best[1] - v).mean()), best[0])
        if not scores:
            continue
        best_dist = min(s[0] for s in scores.values())
        if _is_mark(comp, maxh, best_dist) or _percent_dist(v, pools.get("percent", [])) <= PCT_BAND:
            percent = True
            continue
        per.append(scores)
    if not per:
        return [], 1.0, percent
    totals = {sc: sum(p[sc][0] for p in per) / len(per) for sc in per[0]}
    script = min(totals, key=lambda sc: totals[sc])
    digits = "".join(p[script][1] for p in per)
    return numbers_in(digits), round(totals[script], 3), percent


def _tess(img, config):
    try:
        import pytesseract
    except Exception:
        return ""
    if TESSDATA_CONFIG and "--tessdata-dir" not in config:
        config = (config + " " + TESSDATA_CONFIG).strip()
    try:
        txt = pytesseract.image_to_string(img, lang="ara", config=config)
    except Exception:
        return ""
    return (txt or "").strip().replace("\n", " ")


def tesseract_read(gray, box):
    """قراءة الخلية بقائمة محارف رقمية فقط، على ثلاثة مقاييس."""
    wl = " -c tessedit_char_whitelist=" + WHITELIST
    out = []
    for th, psm in ((64, 7), (48, 7), (96, 8)):
        cc = clean_crop(gray, box, target_h=th)
        if cc is None:
            continue
        txt = _tess(cc, "--oem 1 --psm %d%s" % (psm, wl))
        if txt:
            out.append({"src": "p%d/%d" % (psm, th), "text": txt, "nums": numbers_in(txt)})
    if not out:
        return [], 0.0
    tally, order = {}, {}
    for i, c in enumerate(out):
        key = tuple(c["nums"])
        if not key:
            continue
        tally[key] = tally.get(key, 0) + 1
        order.setdefault(key, i)
    if not tally:
        return [], 0.0
    best = sorted(tally, key=lambda k: (-tally[k], order[k]))[0]
    return list(best), tally[best] / float(len(out))


def read_cell(gray, box, expected_count=None):
    """قراءة خلية رقمية واحدة.

    تُرجع dict فيه: numbers (قائمة نصوص)، confident (bool)، source، percent (bool)،
    formula (bool). الخلية التي لم تُحسم تعود confident=False مع رقمها الأول إن وُجد،
    وعلى المستدعي أن يعلّمها لا أن يعتمدها.
    """
    t_nums, t_conf = tesseract_read(gray, box)
    cc = clean_crop(gray, box, target_h=64)
    tp_nums, dist, pct = template_read(cc) if cc is not None else ([], 1.0, False)
    # صيغة حسابية لا رقم: «١٠٥ = ٥ + ١٠٠» تُعلَّم ولا يُكتب منها رقم مخمَّن
    raw = _tess(cc, "--oem 1 --psm 7") if cc is not None else ""
    # صيغة حسابية = عملية حسابية بين رقمين على الأقل. رمز واحد لا يكفي: «٤٠» تُقرأ «+»
    # في القراءة الخام، ولو اعتُبرت صيغة لضاع الرقم بلا سبب
    found = max(len(tp_nums), len(t_nums))
    formula = bool(re.search(r"[=+]", raw)) and found >= 2
    if expected_count:
        if len(tp_nums) != expected_count:
            tp_nums = []
        if len(t_nums) != expected_count:
            t_nums = []
    if formula:
        return {"numbers": tp_nums or t_nums, "confident": False, "source": "formula",
                "percent": pct, "formula": True}
    if t_nums and tp_nums and t_nums == tp_nums:
        return {"numbers": t_nums, "confident": True, "source": "both", "percent": pct, "formula": False}
    if tp_nums and dist <= TEMPLATE_CONFIDENT:
        return {"numbers": tp_nums, "confident": True, "source": "templates", "percent": pct, "formula": False}
    if t_nums and t_conf >= 0.6:
        return {"numbers": t_nums, "confident": True, "source": "tesseract", "percent": pct, "formula": False}
    if tp_nums and dist <= TEMPLATE_CONFIDENT + 0.06:
        return {"numbers": tp_nums, "confident": False, "source": "templates?", "percent": pct, "formula": False}
    return {"numbers": tp_nums or t_nums, "confident": False, "source": "unsure", "percent": pct, "formula": False}


def count_marks(text):
    """عدد الخانات المعلَّمة بعلامة «؟» في نص صفحة، داخل صفوف الجداول وحدها.

    علامة الاستفهام في جملة عربية عادية ليست فشل قراءة، ولا يجوز أن تُحاكم الصفحة
    عليها؛ تُحسب العلامة فقط في سطر جدول (سطر فيه |) خرج من قارئ الأرقام.
    """
    n = 0
    for line in (text or "").splitlines():
        if "|" in line:
            n += line.count(MARK)
    return n


def _looks_numeric(gray, box, max_distance=0.18, min_px=12):
    """هل شكل الحبر في الخلية شكل رقم؟ يُسأل القارئ الشكلي وحده، بلا قراءة.

    خلية بيضاء لا تُعلَّم، وخلية فيها كلام (رأس جدول مثلًا) لا تُعلَّم، وخلية فيها
    أرقام لم تُقرأ تُعلَّم حتى يراها المراجع.
    """
    x0, y0, x1, y1 = box
    if int((gray[y0:y1, x0:x1] < 160).sum()) < min_px:
        return False
    cc = clean_crop(gray, box, target_h=64)
    if cc is None:
        return False
    nums, dist, _pct = template_read(cc)
    return bool(nums) and dist <= max_distance


_FIG_RE = re.compile(r"^[\s\d٠-٩۰-۹٪%.,+\-/=]+$")


def resolves_as_figure(text):
    """هل القراءة الأولى خرجت رقمًا فعلًا؟ رقم واحد على الأقل وبلا حروف.

    «آم» ليست رقمًا، و«1م» ليست رقمًا، و«105 5 0» رقم (خلية معادلة). الخلية التي
    ليست رقمًا في عمود رقمي تُرسل لقارئ الأرقام، فإن لم يحسمها تُعلَّم ولا تُطبع.
    """
    t = (text or "").strip()
    if not t or not re.search(r"[\d٠-٩۰-۹]", t):
        return False
    return bool(_FIG_RE.match(t))


_OP_RE = re.compile(r"[+\-*/=×÷]")


def _formula_like(text):
    """خلية معادلة: عامل حسابي ورقمان على الأقل. هذه تُترك كما قرأها القارئ العام."""
    t = (text or "").strip()
    return bool(_OP_RE.search(t)) and len(numbers_in(t)) >= 2


def _numeric_columns(gray, rows, xs, ys, min_votes=2):
    """أي أعمدة الجدول رقمية؟ يُحكم من الخلايا الأخرى في العمود نفسه.

    عمود معظم خلاياه أرقام هو عمود رقمي، وأي خلية فيه خرجت حروفًا هي فشل لا نص:
    القراءة الأولى تُخرج «آم» مكان ٨٦٪، وبلا هذا الحكم تبقى «آم» في الجدول.
    """
    ncols = len(xs) - 1
    votes = {}
    for c in range(ncols):
        gcol = ncols - 1 - c
        count = 0
        for r in range(1, len(rows)):
            if r + 1 >= len(ys) or c >= len(rows[r]):
                continue
            text = (rows[r][c] or "").strip()
            if re.search(r"[\d٠-٩۰-۹]", text) or re.search(r"[٪%]", text):
                count += 1
            elif _looks_numeric(gray, (xs[gcol], ys[r], xs[gcol + 1], ys[r + 1])):
                count += 1
        votes[c] = count >= min_votes
    return votes


def refine_table(gray, rows, xs, ys):
    """يعيد كتابة الخلايا الرقمية في جدول مُبنى: رقم محسوم يُكتب، وغير المحسوم يُعلَّم.

    الخلية الرقمية هي: خلية في عمود رقمي، أو خلية فيها رقم، أو خلية فيها علامة نسبة،
    أو خلية شكل حبرها شكل رقم. ما عدا ذلك نص ويبقى كما هو.
    """
    out = []
    ncols = len(xs) - 1
    numeric_col = _numeric_columns(gray, rows, xs, ys)
    for r, row in enumerate(rows):
        new_row = []
        for c, cell in enumerate(row):
            if r + 1 >= len(ys) or c + 1 >= len(xs):
                new_row.append(cell)
                continue
            # صف الجدول يبدأ من العمود الأيمن لأن القراءة عربية، وشبكة الصورة تبدأ من
            # اليسار: بلا هذا الانعكاس تُقرأ خلية بحدود خلية أخرى
            gcol = ncols - 1 - c
            box = (xs[gcol], ys[r], xs[gcol + 1], ys[r + 1])
            text = (cell or "").strip()
            has_digit = bool(re.search(r"[\d٠-٩۰-۹]", text))
            has_percent = bool(re.search(r"[٪%]", text))
            in_numeric_column = numeric_col.get(c, False) and r > 0
            if _formula_like(text) and not has_percent:
                new_row.append(cell)   # معادلة مقروءة، لا تُمرَّر على قارئ الأرقام
                continue
            if not (has_digit or has_percent or in_numeric_column or _looks_numeric(gray, box)):
                new_row.append(cell)   # نص، أو خلية بيضاء
                continue
            expected = len(numbers_in(text)) or None
            res = read_cell(gray, box, expected_count=expected)
            if res["numbers"] and res["confident"]:
                joined = " ".join(res["numbers"])
                if res["percent"]:
                    joined += "٪"
                new_row.append(joined)
            elif res["numbers"] or res["formula"] or has_digit or has_percent or in_numeric_column:
                base = " ".join(res["numbers"]) if res["numbers"] else ("" if not has_digit else text)
                new_row.append((base + " " + MARK).strip())
            else:
                new_row.append(cell)
        out.append(new_row)
    return out
