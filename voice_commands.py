# -*- coding: utf-8 -*-
"""تحويل ما سُمع من الميكروفون إلى أمر مفهوم، مع تصحيح مصطلحات المجال.

المبدأ: الصوت لا يعدّل شيئًا بنفسه أبدًا. هذه الوحدة تفهم الأمر وتعيده مصفوفًا
(action + target + نص) ليعرضه البرنامج على المستخدم قبل التنفيذ، وأي أمر فيه
إضافة أو تعديل يبقى needs_confirm=True دائمًا.

- أرقام منطوقة بالعربية تتحول إلى رقم (خمسة وأربعين ← 45) لأن أرقام المواد
  والقضايا لا تُترك لكلمة منطوقة.
- تصحيح المصطلحات: كلمة قريبة من مصطلح معروف في المنظومة تُستبدل به، لكن فقط
  إذا كانت المسافة صغيرة بالنسبة لطول الكلمة، ويُعاد التصحيح ظاهرًا للمستخدم.
"""
import re

ACTIONS = ("search", "open", "add", "edit")

# أفعال الأمر كما يقولها المستخدم فعلًا. الترتيب مهم: الأطول أولًا.
_VERBS = [
    ("edit", r"(?:عد[ّ]?ل|تعديل|غيّر|غير|صح[ّ]?ح|حد[ّ]?ث|بد[ّ]?ل)"),
    ("add", r"(?:ضيف|أضف|اضف|ضيّف|سج[ّ]?ل|اعمل|أنشئ|انشئ|أضافه|اضافه)"),
    ("open", r"(?:افتح|أفتح|اعرض|ور[ّ]?يني|هاتلي|هات لي)"),
    ("search", r"(?:ابحث|أبحث|بحث|دو[ّ]?ر|فت[ّ]?ش|لاقي|شوف|هات)"),
]
_TARGETS = [
    ("memo", r"(?:مذكر[هة]|مذكره)"),
    ("letter", r"(?:مكاتب[هة]|خطاب|طلب)"),
    ("case", r"(?:قضيه|قضية|ملف)"),
    ("template", r"(?:نموذج|نماذج)"),
    ("library", r"(?:مكتبه|مكتبة|مرجع|مراجع|قانون)"),
    ("stats", r"(?:احصاء|إحصاء|احصائيه|إحصائية)"),
    ("promotion", r"(?:ترقيه|ترقية|تقرير الترقي[هة])"),
    ("inspection", r"(?:تفتيش|فحص)"),
]
_STOP = r"(?:عن|في|من|على|علي|بتاع|بتاعة|الخاص ب|الخاصة ب|حول|جوه|داخل)"

_UNITS = {"صفر": 0, "واحد": 1, "واحده": 1, "اثنين": 2, "اتنين": 2, "اثنان": 2, "ثلاثه": 3, "تلاته": 3,
          "ثلاث": 3, "اربعه": 4, "أربعه": 4, "اربع": 4, "خمسه": 5, "خمس": 5, "سته": 6, "ست": 6,
          "سبعه": 7, "سبع": 7, "تمانيه": 8, "ثمانيه": 8, "ثمان": 8, "تسعه": 9, "تسع": 9}
_TENS = {"عشره": 10, "عشر": 10, "عشرين": 20, "ثلاثين": 30, "تلاتين": 30, "اربعين": 40, "أربعين": 40,
         "خمسين": 50, "ستين": 60, "سبعين": 70, "تمانين": 80, "ثمانين": 80, "تسعين": 90}
_TEENS = {"حداشر": 11, "احداشر": 11, "اتناشر": 12, "اثناشر": 12, "تلاتاشر": 13, "ثلاثتاشر": 13,
          "اربعتاشر": 14, "خمستاشر": 15, "ستاشر": 16, "سبعتاشر": 17, "تمانتاشر": 18, "تسعتاشر": 19,
          "احدعشر": 11, "اثناعشر": 12, "ثلاثةعشر": 13, "اربعةعشر": 14, "خمسةعشر": 15, "ستةعشر": 16,
          "سبعةعشر": 17, "ثمانيةعشر": 18, "تسعةعشر": 19}
_HUNDREDS = {"مئه": 100, "مائه": 100, "ميه": 100, "مئتين": 200, "ميتين": 200, "ثلاثمئه": 300, "تلتميه": 300,
             "اربعمئه": 400, "اربعميه": 400, "خمسمئه": 500, "خمسميه": 500, "ستمئه": 600, "ستميه": 600,
             "سبعمئه": 700, "سبعميه": 700, "ثمانمئه": 800, "تمانميه": 800, "تسعمئه": 900, "تسعميه": 900}


def norm(text: str) -> str:
    """تطبيع خفيف للفهم فقط: لا يغيّر النص المعروض للمستخدم."""
    t = (text or "").strip()
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")
    t = re.sub(r"[^\w\s٠-٩۰-۹]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _digits(text: str) -> str:
    return text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))


def spoken_number(words) -> int:
    """رقم منطوق: «خمسة وأربعين» 45، «مية وتسعتاشر» 119، «تسعة وأربعين» 49. يرجع 0 لو لم يفهم."""
    total, cur = 0, 0
    for w in words:
        w = norm(w)
        if w.startswith("و") and len(w) > 2:
            w = w[1:]
        if w in _TEENS:
            cur += _TEENS[w]
        elif w in _HUNDREDS:
            cur += _HUNDREDS[w]
        elif w in _TENS:
            cur += _TENS[w]
        elif w in _UNITS:
            cur += _UNITS[w]
        elif w in ("و", "واحد", ""):
            continue
        else:
            continue
    total += cur
    return total


_NUM_WORD_RE = re.compile("|".join(sorted([re.escape(k) for k in list(_UNITS) + list(_TENS) + list(_HUNDREDS) + list(_TEENS)],
                                          key=len, reverse=True)))
def _is_num_word(w):
    n = norm(w)
    if n.startswith("و") and len(n) > 2:
        n = n[1:]
    return bool(_NUM_WORD_RE.fullmatch(n))


def numbers_to_digits(text: str) -> str:
    """يستبدل كل سلسلة أرقام منطوقة برقمها، ويحفظ بقية النص كما هو."""
    out, i, words = [], 0, text.split()
    while i < len(words):
        w = norm(words[i])
        if _is_num_word(w) or w == "و":
            j, group = i, []
            while j < len(words) and (_is_num_word(words[j]) or norm(words[j]) == "و"):
                group.append(words[j]); j += 1
            value = spoken_number(group)
            if value:
                out.append(str(value)); i = j; continue
        out.append(words[i]); i += 1
    return " ".join(out)


def _similar(a: str, b: str) -> float:
    """تشابه بسيط (نسبة الحروف المشتركة بالترتيب) بدون مكتبات."""
    if not a or not b:
        return 0.0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return 1 - prev[-1] / max(len(a), len(b))


def _threshold(word: str) -> float:
    """حدّ القبول يقلّ للكلمات القصيرة: خطأ حرفين في كلمة من خمسة حروف وارد جدًا."""
    return 0.70 if len(word) >= 6 else 0.62


def correct_terms(text: str, vocabulary, min_len=4, threshold=None):
    """يصحح كلمات قريبة من مصطلحات المنظومة. يعيد (النص المصحح، قائمة التصحيحات)."""
    vocab = {norm(v): v for v in (vocabulary or []) if v and len(norm(v)) >= min_len}
    if not vocab:
        return text, []
    fixed, changes = [], []
    for word in text.split():
        n = norm(word)
        if len(n) < min_len or n.isdigit():
            fixed.append(word); continue
        best, score = None, 0.0
        for key in vocab:
            if key[:2] != n[:2]:      # لا نستبدل كلمة بكلمة لا تشبهها من أولها
                continue
            s = _similar(n, key)
            if s > score:
                best, score = key, s
        limit = threshold if threshold is not None else _threshold(n)
        if best and score >= limit and best != n:
            fixed.append(vocab[best])
            changes.append({"heard": word, "used": vocab[best], "score": round(score, 2)})
        else:
            fixed.append(word)
    return " ".join(fixed), changes


def parse(transcript: str, vocabulary=None) -> dict:
    """يفهم الأمر. لا ينفّذ شيئًا. كل أمر إضافة أو تعديل يحتاج تأكيدًا صريحًا."""
    spoken = (transcript or "").strip()
    text = _digits(numbers_to_digits(spoken))
    flat = norm(text)
    action, verb_span = "unknown", ""
    for name, pattern in _VERBS:
        m = re.search(pattern, flat)
        if m:
            action, verb_span = name, m.group(0)
            break
    target = ""
    for name, pattern in _TARGETS:
        if re.search(pattern, flat):
            target = name
            break
    # النص المطلوب البحث عنه: ما بعد الفعل/حرف الجر، بعد إزالة الفعل نفسه
    query = text
    if verb_span:
        query = re.sub(r"^\s*" + re.escape(verb_span) + r"\b", "", query, flags=re.I)
    for _ in range(2):
        query = re.sub(r"^\s*" + _STOP + r"\s+", "", query).strip(" ،.")
    fixed, changes = correct_terms(query, vocabulary)
    number = None
    m = re.search(r"(?:الماده|المادة|ماده|البند|القضيه|القضية|رقم|ملف)\s*(?:رقم\s*)?(\d{1,5})", _digits(text))
    if m:
        number = m.group(1)
    elif re.search(r"\d", _digits(text)):
        number = re.search(r"\d{1,5}", _digits(text)).group(0)
    if action == "unknown":
        # سؤال عادي يُعرض للمساعد لا أمرًا
        return {"action": "ask", "target": target, "query": fixed, "number": number,
                "spoken": spoken, "corrected": changes, "needs_confirm": False,
                "label_ar": "سؤال للمساعد"}
    labels = {"search": "بحث", "open": "فتح", "add": "إضافة", "edit": "تعديل"}
    return {
        "action": action, "target": target, "query": fixed, "number": number,
        "spoken": spoken, "corrected": changes,
        "needs_confirm": action in ("add", "edit"),
        "label_ar": labels.get(action, action),
    }


def describe(parsed: dict) -> str:
    """جملة عربية تُعرض للمستخدم: «فهمت: بحث عن ...» مع أي تصحيح حدث."""
    if not parsed:
        return "لم أفهم الأمر."
    bits = [f"فهمت: {parsed.get('label_ar', 'أمر')}"]
    if parsed.get("target"):
        names = {"memo": "مذكرة", "letter": "مكاتبة", "case": "قضية", "template": "نموذج",
                 "library": "مكتبة", "stats": "إحصاء", "promotion": "ترقية", "inspection": "تفتيش"}
        bits.append("— " + names.get(parsed["target"], parsed["target"]))
    if parsed.get("query"):
        bits.append(f"«{parsed['query']}»")
    if parsed.get("number"):
        bits.append(f"رقم {parsed['number']}")
    line = " ".join(bits)
    for c in parsed.get("corrected") or []:
        line += f" | صححت «{c['heard']}» إلى «{c['used']}»"
    if parsed.get("needs_confirm"):
        line += " | لن يُنفّذ شيء قبل موافقتك."
    return line
