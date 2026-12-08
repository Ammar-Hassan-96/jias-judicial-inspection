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

class MarkedRows(list):
    """صفوف الجدول مع مواضع الخانات المعلَّمة، بلا علامة داخل النص.

    العلامة «؟» إشارة مراجعة على الشاشة، ولا يجوز أن تكون محرفًا في نص الصفحة: النص
    يُخزَّن ويُصدَّر إلى Word، وعلامة في النص تسافر معه. هنا النص يبقى نظيفًا، والموضع
    يُحمَل في marked فيرسمه العرض ويقرأه عدّاد المراجعة، ولا يكتبه مُصدِّر أبدًا.
    """
    marked = ()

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
            # خط الجدول يُطمس من الصورة نفسها لا من الحدود وحدها: بقاؤه داخل القصّة
            # يُقرأ «00» بعد كل رقم، فيصير المسلسل ١٠٠ و٢٠٠ بدل ١ و٢
            cleared = c.copy()
            cleared[rows_ink >= 0.6, :] = 255
            cleared[:, cols_ink >= 0.6] = 255
            c = cleared[keep_r[0]:keep_r[-1] + 1, keep_c[0]:keep_c[-1] + 1]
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
    # بقايا خطوط الجدول داخل القصّ: خط رأسي رفيع يمتد بارتفاع القصّة كلها ليس محرفًا.
    # بلا حذفه يُقرأ الخط علامة نسبة ٪ أو صفرًا ٠، فيصير كل رقم في الخلية «0٪».
    full_h = ink.shape[0]
    comps = [c for c in comps
             if not ((c[3] - c[1]) >= 0.8 * full_h and (c[2] - c[0]) <= max(6, 0.3 * (c[3] - c[1])))]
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
        pct_dist = _percent_dist(v, pools.get("percent", []))
        # «٥» العربية الهندية دائرة مثل علامة النسبة، فتُقرأ ٪ بلا تمييز: لا تُعدّ
        # العلامة نسبةً إلا إذا كانت أشبه بها منها بالرقم
        if _is_mark(comp, maxh, best_dist) or (pct_dist <= PCT_BAND and pct_dist < best_dist - 0.05):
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
_DASH_ONLY = re.compile(r"^[\-–—ـ_\s]+$")
_LONE_ZERO = re.compile(r"^[0٠Oo]$")


def dash_shape(gray, box, min_aspect=2.0):
    """هل حبر الخلية شرطة لا صفر؟ يُقاس بالشكل لا بالنص.

    قِيس على المسح كله (١٦١ صفحة): كل صفر حقيقي في المستند (٤٩ صفرًا) عرضه إلى ارتفاعه
    ٠.٤٦-١.٧٣، وكل شرطة (٤٢٦ شرطة) ١.٦٧-٧.٦٧ ولا واحدة منها مغلقة كالحلقة. فشرط
    «كتلة واحدة، بلا فجوة داخلية، ونسبة العرض إلى الارتفاع ٢ فأكثر» لا يلمس صفرًا واحدًا
    ويمسك ٣٩٢ من ٤٢٦ شرطة.
    """
    # حبر الخلية وحده: clean_crop يطمس خطوط الجدول ويكبّر الحبر، فلا يُقاس الإطار
    cleaned = clean_crop(gray, box, target_h=64)
    if cleaned is None:
        return False
    ink = np.array(cleaned) < 160
    if not ink.any():
        return False
    rows = np.where(ink.any(axis=1))[0]
    cols = np.where(ink.any(axis=0))[0]
    h = int(rows[-1] - rows[0] + 1)
    w = int(cols[-1] - cols[0] + 1)
    if h <= 0 or w / float(h) < min_aspect:
        return False
    body = ink[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    # كتلة واحدة متصلة
    seen = np.zeros_like(body, dtype=bool)
    blobs = 0
    for y in range(body.shape[0]):
        for x in range(body.shape[1]):
            if body[y, x] and not seen[y, x]:
                blobs += 1
                if blobs > 1:
                    return False
                stack = [(y, x)]
                seen[y, x] = True
                while stack:
                    cy, cx = stack.pop()
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < body.shape[0] and 0 <= nx < body.shape[1] \
                                    and body[ny, nx] and not seen[ny, nx]:
                                seen[ny, nx] = True
                                stack.append((ny, nx))
    # فجوة داخلية = حلقة = صفر، لا شرطة
    inner = body[max(1, h // 3):h - max(1, h // 3), max(1, w // 3):w - max(1, w // 3)]
    if inner.size and (~inner).mean() > 0.25:
        return False
    return True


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
        # عمود رقمي = أكثر خلاياه أرقام، لا خليتان فيه: بعمود من ٢٢ صفًا كانت خليتان
        # رقميتان تكفيان لوصف عمود الموضوع بأنه رقمي، فيُرسل كل نصه إلى قارئ الأرقام
        needed = max(min_votes, (len(rows) - 1) // 2 + 1)
        votes[c] = count >= needed
    return votes


def _sequence_direction(values, share=0.9):
    """اتجاه عمود متسلسل: 1 تصاعدي، -1 تنازلي، 0 ليس متسلسلًا.

    يشترط أغلبية ساحقة من الأزواج المتتالية في اتجاه واحد، فعمود مبالغ أو تواريخ
    متفرقة لا يُعتبر تسلسلًا، ولا يُقبل رقم على شهادته.
    """
    if len(values) < 6:
        return 0
    pairs = list(zip(values, values[1:]))
    up = sum(1 for a, b in pairs if b > a) / float(len(pairs))
    down = sum(1 for a, b in pairs if b < a) / float(len(pairs))
    if up >= share:
        return 1
    if down >= share:
        return -1
    return 0

def _out_of_order(values, direction):
    """فهارس القيم الخارجة عن أطول سلسلة مرتبة في اتجاه العمود."""
    n = len(values)
    if n < 3:
        return set()
    best = [1] * n
    prev = [-1] * n
    for i in range(n):
        for j in range(i):
            ok = values[i] >= values[j] if direction > 0 else values[i] <= values[j]
            if ok and best[j] + 1 > best[i]:
                best[i] = best[j] + 1
                prev[i] = j
    end = max(range(n), key=lambda k: best[k])
    chain = set()
    while end != -1:
        chain.add(end)
        end = prev[end]
    return set(range(n)) - chain

def refine_table(gray, rows, xs, ys):
    """يعيد كتابة الخلايا الرقمية في جدول مُبنى: رقم محسوم يُكتب، وغير المحسوم يُعلَّم.

    الخلية الرقمية هي: خلية في عمود رقمي، أو خلية فيها رقم، أو خلية فيها علامة نسبة،
    أو خلية شكل حبرها شكل رقم. ما عدا ذلك نص ويبقى كما هو.
    """
    out = []
    marks = []
    confident = {}      # عمود -> [(صف, قيمة)] للخلايا المحسومة المفردة
    candidates = {}     # (صف, عمود) -> أرقام القارئ غير المحسومة، للتحقق من الترتيب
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
            if not text and not _looks_numeric(gray, box):
                # خلية بلا نص وحبرها ليس شكل رقم: لا يُخترع لها صفر، وتُعلَّم للمراجعة
                # إن كانت في عمود رقمي. العلامة إشارة على الشاشة لا قيمة تُكتب.
                ink = int((gray[box[1]:box[3], box[0]:box[2]] < 160).sum()) if (box[3] > box[1] and box[2] > box[0]) else 0
                if in_numeric_column and ink >= 12:
                    marks.append((r, c))     # تُعلَّم للمراجعة، والنص يبقى فارغًا
                new_row.append(cell)
                continue
            if text and not has_digit and not has_percent and _DASH_ONLY.match(text):
                new_row.append("-")    # شرطة «لا صفحة» ليست صفرًا، ولا تُقرأ رقمًا
                continue

            # القارئ العام يقرأ الشرطة صفرًا في أكثر المسوح (أو لا يقرأها)؛ إن كان حبر
            # الخلية شرطة فعلًا يبقى «-» ولا يصير رقمًا. القرار على الشكل وحده، والقاعدة
            # مقيسة على المسح كله: لا تصيب صفرًا حقيقيًا واحدًا.
            if not has_percent and (not text or _LONE_ZERO.match(text)) and dash_shape(gray, box):
                new_row.append("-")
                continue
            if _formula_like(text) and not has_percent:
                new_row.append(cell)   # معادلة مقروءة، لا تُمرَّر على قارئ الأرقام
                continue
            # خلية فيها كلمتان عربيتان أو أكثر بلا رقم ليست خلية رقمية مهما قال العمود:
            # النص المقروء يبقى، والخلية تُعلَّم للمراجعة.
            if (not has_digit and not has_percent and not in_numeric_column
                    and len(re.findall(r"[\u0621-\u064A]", text)) >= 2):
                new_row.append(text)   # نص مقروء: يبقى كما هو، لا يُمرَّر على قارئ الأرقام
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
                if len(res["numbers"]) == 1 and not res["percent"]:
                    try:
                        confident.setdefault(c, []).append((r, int(to_ascii_digits(res["numbers"][0]))))
                    except (TypeError, ValueError):
                        pass
            elif res["numbers"] or res["formula"] or has_digit or has_percent or in_numeric_column:
                # لم تُحسم القراءة: يُبقى النص المقروء كما هو ويُعلَّم موضعه للمراجعة،
                # ولا يُكتب الرقم غير المحسوم. العلامة موضع لا محرف، فلا تُصدَّر مع النص.
                marks.append((r, c))
                if res["numbers"] and not res["formula"]:
                    candidates[(r, c)] = list(res["numbers"])
                if has_digit or has_percent or not _looks_numeric(gray, box):
                    new_row.append(text)
                else:
                    # حبر الخلية شكل رقم والنص ليس رقمًا («جم .ص» في خانة صفحة):
                    # لا يُترك محرف غريب مكان الرقم. تُعلَّم الخلية وتبقى فارغة،
                    # ورقمها الصحيح يأتي من التحقق من ترتيب العمود بعده.
                    new_row.append("")
            else:
                new_row.append(cell)
        out.append(new_row)
    # التحقق الثاني: عمود متسلسل (صفحات فهرس، مسلسل) يشهد لخلية لم يحسمها
    # قارئ الأشكال: رقمها المقروء يجب أن يقع بين جارتها المحسومة فوقها وأقرب
    # قيمة محسومة تحتها تحفظ الترتيب. شاهدان مستقلان: الشكل والترتيب.
    accepted = []
    for c, entries in confident.items():
        direction = _sequence_direction([v for _r, v in entries])
        if not direction:
            continue
        # قيمة محسومة تخالف ترتيب عمودها: القارئان اتفقا على رقم يخالف شهادة العمود.
        # تُعلَّم الخلية وتُفرَّغ، فلا يُعرض رقم يعرف العمود أنه خطأ. يُختار الخارج
        # عن أطول سلسلة مرتبة، لا كل من خالف جاره، حتى لا يوقع رقم واحد خاطئ
        # جاريه الصحيحين في العلم نفسه.
        bad_idx = _out_of_order([v for _r, v in entries], direction)
        keep = []
        for idx, (r, v) in enumerate(entries):
            if idx in bad_idx and r < len(out) and c < len(out[r]):
                marks.append((r, c))
                out[r][c] = ""
            else:
                keep.append((r, v))
        confident[c] = keep
        for (r, cc), cand in candidates.items():
            if cc != c or len(cand) != 1:
                continue
            try:
                value = int(to_ascii_digits(cand[0]))
            except (TypeError, ValueError):
                continue
            above = [v for rr, v in entries if rr < r]
            below = [v for rr, v in entries if rr > r]
            prev = above[-1] if above else None
            nxt = None
            for v in below:
                if prev is None or (v > prev if direction > 0 else v < prev):
                    nxt = v
                    break
            if direction > 0:
                ok = (prev is None or value > prev) and (nxt is None or value < nxt)
            else:
                ok = (prev is None or value < prev) and (nxt is None or value > nxt)
            if ok and r < len(out) and cc < len(out[r]):
                out[r][cc] = cand[0]
                accepted.append((r, cc))
    if accepted:
        marks = [m for m in marks if m not in accepted]
    result = MarkedRows(out)
    result.marked = tuple(marks)
    return result
