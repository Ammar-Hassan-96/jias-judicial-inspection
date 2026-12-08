# -*- coding: utf-8 -*-
# قراءة صفحة PDF قبل OCR: طبقة النص المدمجة (هل تُقرأ، وهل هي مقطّعة) وتحضير
# صورة الصفحة (ميل، عتبة، خطوط الجدول). مأخوذة من p06 ليبقى كل جزء داخل حدّه.

def _pdf_text_has_dense_presentation_forms(text: str) -> bool:
    raw = text or ""
    visible = [ch for ch in raw if not ch.isspace()]
    count = len(_ARABIC_PRESENTATION_FORMS.findall(raw))
    return count >= 4 and bool(visible) and count / len(visible) >= 0.25

def _normalize_pdf_text(text: str) -> str:
    """Normalize Arabic presentation glyphs without rewriting words or punctuation."""
    return unicodedata.normalize("NFKC", text or "")

def _arabic_text_looks_reversed(text: str) -> bool:
    """Detect an Arabic text layer stored in visual (reversed) order, which reads as gibberish.

    Counts common words and the article 'ال' forwards versus backwards. It only flags
    the page for OCR/review; it never rewrites the text.
    """
    tokens = re.findall(r"[\u0621-\u064A]+", text or "")
    if sum(len(t) for t in tokens) < 20:
        return False
    fwd = sum(1 for t in tokens if t in _AR_FWD_WORDS or (len(t) > 3 and t.startswith("ال")))
    rev = sum(1 for t in tokens if t in _AR_REV_WORDS or (len(t) > 3 and t.endswith("لا")))
    return rev >= 3 and rev >= 2 * fwd + 1

def _pdf_text_needs_ocr(text: str) -> bool:
    """Flag suspicious PDF text before normalization can hide glyph-map problems.

    A few presentation forms can be legitimate, but a dense run often means that
    the PDF text layer exposes shaped glyphs in visual order. Treat that density
    as an OCR/review trigger, not as proof that the page is unreadable.
    """
    raw = text or ""
    if _pdf_text_has_dense_presentation_forms(raw):
        return True
    if _arabic_text_looks_reversed(raw):
        return True

    normalized = _normalize_pdf_text(raw)
    if _PRIVATE_OR_REPLACEMENT.search(normalized) or _PDF_CONTROL_CHARS.search(normalized):
        return True
    visible = [ch for ch in normalized if not ch.isspace()]
    if not visible:
        return False
    invalid = sum(1 for ch in visible if unicodedata.category(ch) in {"Co", "Cs", "Cn"})
    return invalid / len(visible) >= 0.01

def _pdf_page_is_visually_blank(page) -> bool:
    """Skip truly blank separator pages so they do not block a whole PDF import."""
    try:
        from PIL import Image
        pix = page.get_pixmap(matrix=fitz.Matrix(0.5, 0.5), colorspace=fitz.csGRAY, alpha=False)
        image = Image.open(io.BytesIO(pix.tobytes("png"))).convert("L")
        histogram = image.histogram()
        total = max(1, sum(histogram))
        dark_pixels = sum(histogram[:245])
        # Keep this deliberately strict: faint scans must be OCRed, not discarded.
        return image.getextrema() == (255, 255) or (
            sum(value * count for value, count in enumerate(histogram)) / total >= 254.8
            and dark_pixels / total <= 0.00025
        )
    except Exception:
        return False

def _pdf_page_has_substantial_image(page) -> bool:
    """Detect scanned page content even when a tiny selectable header is present."""
    try:
        page_area = max(1.0, float(page.rect.width * page.rect.height))
        images = page.get_image_info(xrefs=True)
        covered = 0.0
        for item in images:
            bbox = item.get("bbox")
            if not bbox:
                continue
            rect = fitz.Rect(bbox) & page.rect
            if not rect.is_empty:
                covered += max(0.0, rect.width * rect.height)
        # Sum can over-count overlapping images; cap it at the page area.
        return min(covered, page_area) / page_area >= 0.18
    except Exception:
        return False

def _extract_pdf_native_pages(file_bytes: bytes) -> tuple[str, dict]:
    """Extract embedded text only after flagged pages have had human review."""
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise HTTPException(status_code=422, detail="تعذر فتح ملف PDF المراجع.") from exc
    parts, unreadable = [], []
    for page_number, page in enumerate(doc, 1):
        text = page.get_text("text") or ""
        parts.append(f"[صفحة {page_number}]\n{text}\n")
        if not text.strip() or _pdf_text_needs_ocr(text):
            unreadable.append(page_number)
    return "".join(parts), {"total_pages": len(doc), "ocr_pages": [],
                             "unreadable_pages": unreadable,
                             "ocr_pages_without_arabic": []}

def extract_text_from_pdf_checked(file_bytes: bytes, *, inspection_case: bool = False) -> tuple[str, dict]:
    """Reject partial PDF text before it can become evidence, a reference, or a template."""
    extracted, diagnostics = extract_pdf_text_with_quality(file_bytes)
    if diagnostics["total_pages"] == 0:
        raise HTTPException(status_code=422, detail="تعذر فتح ملف PDF أو لم يحتوِ صفحات قابلة للقراءة.")
    unreadable = diagnostics.get("unreadable_pages", [])
    if unreadable:
        pages = ", ".join(map(str, unreadable))
        raise HTTPException(status_code=422, detail=(
            f"لم أستطع قراءة صفحات PDF التالية قراءة موثوقة: {pages}. "
            "الملف محفوظ ولم يُفقد؛ افتح مراجعة الصفحات واحدة واحدة واعتمد نصها أو استبعدها، ثم أعد التحليل."
        ))
    if inspection_case and diagnostics.get("ocr_pages_without_arabic"):
        pages = ", ".join(map(str, diagnostics["ocr_pages_without_arabic"]))
        raise HTTPException(status_code=422, detail=(
            f"لم ينتج OCR نصًا عربيًا كافيًا في صفحات القضية التالية: {pages}. "
            "لم يبدأ التحليل؛ راجع الصفحة أو أعد رفع نسخة أوضح."
        ))
    return extracted, diagnostics

def pdf_diagnostic_message(diagnostics: dict) -> str:
    warnings = []
    unreadable = diagnostics.get("unreadable_pages", [])
    if unreadable:
        warnings.append("صفحات تحتاج مقابلة الأصل: " + ", ".join(map(str, unreadable)))
    blank = diagnostics.get("blank_pages", [])
    if blank:
        warnings.append("صفحات خالية تم تجاوز OCR لها: " + ", ".join(map(str, blank)))
    incomplete = diagnostics.get("incomplete_pages", [])
    if incomplete:
        warnings.append("صفحات نصها قد يكون ناقصًا: حبرها لم تقع عليه الكلمات المقروءة؛ "
                        "راجع صورة الصفحة قبل الاعتماد: " + ", ".join(map(str, incomplete)))
    return "؛ ".join(warnings)

_DOT_LEADERS = re.compile(r"\.{4,}")

def _pdf_text_layer_fragmented(text: str) -> bool:
    """طبقة نص مقطّعة: كلمات من حرف أو حرفين بنسبة 25% أو أكثر.

    مقيسة على مسح التفتيش هذا: الصفحات المقطّعة 0.31 إلى 0.65، وقراءة OCR لها
    0.10 إلى 0.20، ومتوسط المسح 0.59. الصفحات النموذجية (138-160) تُستثنى لأن
    طبقتها تحمل حقول النموذج («رقم القضية ... لسنة ... نيابة ...») التي يسقطها
    OCR: لها ثلاثة مقاطع نقاط أو أكثر، فتبقى طبقتها ويُعلَّم أنها مقطّعة.
    """
    words = (text or "").split()
    if len(words) < 20:
        return False
    short = sum(1 for w in words if len(w) <= 2)
    if short / float(len(words)) < 0.25:
        return False
    return len(_DOT_LEADERS.findall(text or "")) < 3

def _scan_pdf_pages(file_bytes: bytes) -> dict:
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise HTTPException(status_code=422, detail="تعذر فتح PDF. تحقق من سلامة الملف ثم أعد اختياره.") from exc
    if len(doc) < 1 or len(doc) > PDF_MAX_PAGES:
        raise HTTPException(status_code=413, detail=f"عدد صفحات PDF خارج النطاق المدعوم للمراجعة (1–{PDF_MAX_PAGES} صفحة).")
    rows, candidates, fragments = [], [], []
    for page_number, page in enumerate(doc, 1):
        text = page.get_text("text") or ""
        stripped = text.strip()
        reasons = []
        if not stripped:
            reasons.append("لا يوجد نص رقمي مستخرج")
        elif len(stripped) < 30:
            reasons.append("النص المستخرج قصير")
        broken = _pdf_text_needs_ocr(text)
        bad_count = len(re.findall(r"[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFD\uE000-\uF8FF\uFB50-\uFDFF\uFE70-\uFEFF]", text))
        visible_count = sum(not ch.isspace() for ch in text)
        symbol_count = sum(unicodedata.category(ch).startswith(("S", "C"))
                           and not ch.isspace() for ch in text)
        if broken or bad_count:
            reasons.append("محارف أو ترميز خط مشتبه به")
        if visible_count >= 20 and symbol_count / visible_count >= 0.18:
            reasons.append("نسبة مرتفعة من الرموز غير النصية")
        if len(stripped) < 80 and _pdf_page_has_substantial_image(page):
            reasons.append("صورة ممسوحة مع طبقة نص قصيرة؛ يلزم التحقق من اكتمال الاستخراج")
        # الصفحة المقطّعة لا تُقرأ جماعةً عند فتح الملف: تُقرأ حين يفتحها المراجع،
        # فلا يبدأ الملف بمهمة OCR طويلة من غير طلبه.
        fragment = _pdf_text_layer_fragmented(text)
        row = {"page": page_number, "native_chars": len(stripped), "native_text": text,
               "candidate": bool(reasons), "reasons": reasons, "fragment_layer": fragment}
        rows.append(row)
        if reasons:
            candidates.append(row)
        if fragment:
            fragments.append(page_number)
    return {"total_pages": len(doc), "pages": rows, "candidates": candidates,
            "fragment_pages": fragments}

def _native_pdf_text_usable(text: str) -> bool:
    text = text or ""
    bad_count = len(re.findall(r"[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFD\uE000-\uF8FF\uFB50-\uFDFF\uFE70-\uFEFF]", text))
    visible_count = sum(not ch.isspace() for ch in text)
    symbol_count = sum(unicodedata.category(ch).startswith(("S", "C")) and not ch.isspace() for ch in text)
    return bool(text.strip()) and not _pdf_text_needs_ocr(text) and not bad_count and not (
        visible_count >= 20 and symbol_count / visible_count >= 0.18)


def _thin_line_clusters(binary, min_run: int, max_thick: int = 8) -> int:
    """Count thin straight lines (ruling lines) as clusters of consecutive rows/columns
    whose longest dark run reaches min_run. Thick clusters are bands, not lines."""
    import re as _re
    w, h = binary.size
    data = binary.tobytes()
    lines, run = 0, 0
    for y in range(h):
        row = data[y * w:(y + 1) * w]
        longest = 0
        for m in _re.finditer(rb"\xff+", row):
            n = m.end() - m.start()
            if n > longest:
                longest = n
        if longest >= min_run:
            run += 1
        else:
            if 0 < run <= max_thick:
                lines += 1
            run = 0
    if 0 < run <= max_thick:
        lines += 1
    return lines

def _detect_table_grid(gray) -> bool:
    """Detect tables that word confidence cannot see: ruling-line grids and light
    row-separator tables. A garbled table inside an otherwise fine page must still
    force human review. Notice boxes (2 lines) and colored bands (thick clusters)
    deliberately do not count. Rotated grids more than ~1 degree can be missed."""
    try:
        from PIL import Image as _PILImage
        w, h = gray.size
        if w < 200 or h < 200:
            return False
        transpose = getattr(getattr(_PILImage, "Transpose", _PILImage), "TRANSPOSE")
        dark = gray.point(lambda v: 255 if v < 128 else 0)
        h_lines = _thin_line_clusters(dark, int(w * 0.35))
        v_lines = _thin_line_clusters(dark.transpose(transpose), int(h * 0.08))
        if (h_lines >= 3 and v_lines >= 2) or (h_lines >= 2 and v_lines >= 3):
            return True
        light = gray.point(lambda v: 255 if v < 215 else 0)
        return _thin_line_clusters(light, int(w * 0.55)) >= 3
    except Exception:
        return False

def _otsu_threshold(gray) -> int:
    """يحسب حد الفصل بين الحبر والورق من توزيع الإضاءة (طريقة Otsu)."""
    histogram = gray.histogram()
    total = sum(histogram)
    if not total:
        return 200
    total_sum = sum(level * count for level, count in enumerate(histogram))
    sum_back, weight_back, best, threshold = 0.0, 0, -1.0, 200
    for level in range(256):
        weight_back += histogram[level]
        if weight_back == 0:
            continue
        weight_fore = total - weight_back
        if weight_fore == 0:
            break
        sum_back += level * histogram[level]
        mean_back = sum_back / weight_back
        mean_fore = (total_sum - sum_back) / weight_fore
        between = weight_back * weight_fore * (mean_back - mean_fore) ** 2
        if between > best:
            best, threshold = between, level
    return threshold


def _estimate_skew_angle(gray) -> float:
    """يقدّر ميل الصفحة بالدرجات من نسخة مصغّرة، بتكلفة منخفضة على الصفحات الكبيرة."""
    try:
        from PIL import Image as _PILImage
        sample = gray.copy()
        sample.thumbnail((700, 1000))
        ink = sample.point(lambda v: 0 if v < 160 else 255)
        best_angle, best_score = 0.0, -1.0
        for step in range(-6, 7):
            angle = step * 0.5
            rotated = ink.rotate(angle, resample=_PILImage.BILINEAR, fillcolor=255)
            rotated = rotated.point(lambda v: 0 if v < 128 else 255)
            width = rotated.width
            data = rotated.tobytes()
            counts = [data[row * width:(row + 1) * width].count(0) for row in range(rotated.height)]
            score = sum(count * count for count in counts) / max(1, rotated.height)
            if score > best_score:
                best_score, best_angle = score, angle
        return best_angle
    except Exception:
        return 0.0


def _preprocess_for_ocr(image):
    """يهيّئ صورة الصفحة قبل القراءة: تباين، إزالة ضوضاء، تعديل ميل، وضوح، ثم فصل الحبر عن الورق."""
    from PIL import Image as _PILImage
    from PIL import ImageFilter, ImageOps
    gray = image.convert("L") if image.mode != "L" else image
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray = gray.filter(ImageFilter.MedianFilter(3))
    angle = _estimate_skew_angle(gray)
    if abs(angle) >= 0.5:
        gray = gray.rotate(angle, resample=_PILImage.BICUBIC, fillcolor=255)
    gray = gray.filter(ImageFilter.UnsharpMask(radius=1.2, percent=140, threshold=3))
    threshold = _otsu_threshold(gray)
    return gray.point(lambda value: 255 if value > threshold else 0)
