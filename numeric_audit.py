import fitz
"""Numbers, dates and amounts: second reading + "needs human check" list.

Rule (user instruction): every date, amount and number read from a scanned page
is "needs_check" until a person confirms it. Nothing here proves a number is right.
"""
import io
import re
from PIL import Image
import digit_reader as dr

_DATE = re.compile(r"^(\d{1,4})[/\-.](\d{1,2})[/\-.](\d{1,4})$")
_CLEAN = re.compile(r"[^\d/\-.,:٠-٩۰-۹]")
MARK = "⚠ أرقام وتواريخ تحتاج تأكيدًا بشريًا قبل الاعتماد: "

def _kind(western: str) -> str:
    if _DATE.match(western):
        return "date"
    digits = re.sub(r"\D", "", western)
    if len(digits) >= 4 or re.search(r"\d[.,]\d", western):
        return "amount_or_number"
    return "number"

def _date_valid(western: str) -> bool:
    m = _DATE.match(western)
    if not m:
        return False
    a, b, c = (int(x) for x in m.groups())
    if a > 31:  # year first
        a, c = c, a
    return 1 <= a <= 31 and 1 <= b <= 12 and 1900 <= c <= 2100

def classify_value(western: str) -> dict:
    kind = _kind(western)
    return {"kind": kind, "date_valid": _date_valid(western) if kind == "date" else None}

_ASCII_TO_ARABIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def second_pass_page(page, page_no: int, text: str, boxes, scale: float, layer_lookup=None):
    """Return (text_with_second_reading, items). Words tesseract tagged as digits get re-read.

    layer_lookup(box_px) -> رقم أو None: رقمٌ من طبقة نص الصفحة يقع في هذا الموضع.
    الطبقة هنا تُصيب في الأرقام حيث تُخطئ قراءة الشكل، فحين يوجد رقم طبقة في الموضع
    نفسه لا تُستبدل قيمته بقراءة ثانية.
    """
    if not boxes:
        return text, []
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    return _second_pass(img, page_no, text, boxes, layer_lookup=layer_lookup)

def second_pass_image(img_bytes: bytes, page_no: int, text: str, boxes):
    """نفس القراءة الثانية لصورة مستند Word: صورة داخل ملف .docx ليست صفحة PDF،
    وكانت تمرّ بقراءة واحدة فتخرج أرقامها «١7١» و«7018» بدل ١٢٥ و٢٠١٨."""
    if not boxes:
        return text, []
    try:
        img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    except Exception:
        return text, []
    return _second_pass(img, page_no, text, boxes)

def _second_pass(img, page_no: int, text: str, boxes, layer_lookup=None):
    items, new_text, shown = [], text, []
    for idx, (word, x, y, w, h) in enumerate(boxes, 1):
        if layer_lookup is not None:
            try:
                from_layer = layer_lookup((x, y, w, h))
            except Exception:
                from_layer = None
            if from_layer:
                # لا يُعاد كتابة النص هنا: الخانة تحمل رقم الطبقة أصلًا من دمج الخلايا،
                # والاستبدال بالنص يجد أول ظهور للكلمة فيغيّر خانة أخرى تحمل الرقم نفسه
                shown_word = from_layer.translate(_ASCII_TO_ARABIC)
                info = classify_value(dr.to_western(from_layer))
                items.append({
                    "id": f"p{page_no}-n{idx}", "page": page_no,
                    "first_read": word, "second_read": from_layer, "used": shown_word,
                    "agree": False, "replaced": False,
                    "margin": 1.0, "status": "needs_check", "confirmed": False,
                    "reason": "رقم من طبقة نص الصفحة في الموضع نفسه",
                    "box": [x, y, w, h], **info})
                shown.append(shown_word)
                continue
        first_clean = _CLEAN.sub("", word)
        first_w = dr.to_western(first_clean).strip("/-.,:")
        if not first_w or h < 8:
            continue
        pad = max(4, int(h * 0.25))
        crop = img.crop((max(0, x - pad), max(0, y - pad), min(img.width, x + w + pad), min(img.height, y + h + pad)))
        try:
            res = dr.read_digit_run(crop)
        except Exception:
            res = {"text": "", "glyphs": 0, "min_margin": 0.0}
        second_w = dr.to_western(res["text"])
        digits_first = re.sub(r"\D", "", first_w)
        digits_second = re.sub(r"\D", "", second_w)
        usable = bool(second_w) and res["glyphs"] >= 1 and bool(digits_second)
        agree = usable and second_w == first_w
        final_w = first_w
        replaced = False
        if usable:
            res["text"] = res["text"].strip("/-.,:٫٬ ")
            # a stray colon/dot before a date is sometimes read as an extra leading zero
            res["text"] = re.sub(r"^٠(?=[٠-٩]{2}/[٠-٩]{1,2}/[٠-٩]{4}$)", "", res["text"])
            second_w = dr.to_western(res["text"])
            digits_second = re.sub(r"\D", "", second_w)
            agree = second_w == first_w
        if usable and not agree:
            # The shape-matching second reading is more reliable for Arabic-Indic
            # digits than Tesseract's. Use it when its length is close to the first
            # reading (or the first is a malformed date); otherwise keep the first
            # reading and let the person decide.
            second_ok = bool(_DATE.match(second_w)) and _date_valid(second_w)
            first_ok = bool(_DATE.match(first_w)) and _date_valid(first_w)
            # الاستبدال يشترط عدد أرقام مطابقًا: قيمة بعدد أرقام مختلف ليست تصحيحًا
            # بل قراءة ثانية لموضع آخر. السماح بفارق رقم واحد هو ما حوّل «1» إلى
            # «٥٧» و«8» إلى «٥٨» في جدول صفحة 5، و«(٤٧» إلى «٤٨١» في صفحة 89.
            # عند الاختلاف لا يُستبدل الرقم؛ يبقى كما قرأته الصفحة ويُعلَّم للمراجعة.
            close = len(digits_second) == len(digits_first)
            if (second_ok and not first_ok) or (close and digits_second and not first_ok) or \
               (close and digits_second and not _DATE.match(first_w)):
                replaced = True
        if replaced:
            # الكلمة نفسها قد تتكرر في الصفحة (خانات جدول متطابقة)، والاستبدال بالنص
            # يأخذ أول ظهور فيغيّر خانة أخرى. حين لا يكون للكلمة موضع واحد في النص
            # لا يُستبدل شيء ويُعلَّم الموضع للمراجعة.
            if new_text.count(word) == 1:
                final_w = second_w
                shown_word = res["text"]
                new_text = new_text.replace(word, shown_word, 1)
            else:
                replaced = False
                final_w = first_w
                shown_word = word
        else:
            shown_word = word
        info = classify_value(final_w)
        items.append({
            "id": f"p{page_no}-n{idx}", "page": page_no,
            "first_read": word, "second_read": res["text"], "used": shown_word,
            "agree": bool(agree), "replaced": replaced,
            "margin": res["min_margin"], "status": "needs_check", "confirmed": False,
            "reason": ("القراءتان متطابقتان" if agree else
                       "القراءتان مختلفتان" if usable else "تعذرت القراءة الثانية"),
            "box": [x, y, w, h], **info})
        shown.append(f"{shown_word}")
    if shown:
        new_text = new_text.rstrip("\n") + "\n" + MARK + " | ".join(shown)
    return new_text, items

def summarize(items) -> dict:
    pending = [i for i in items if not i.get("confirmed")]
    return {"total": len(items), "pending_check": len(pending),
            "disagree": sum(1 for i in items if not i["agree"]),
            "replaced_by_second_pass": sum(1 for i in items if i.get("replaced"))}
