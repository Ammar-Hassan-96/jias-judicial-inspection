import numeric_audit
init_stats_db()

# ---------------- OCR: قراءة الصور والـ PDF الممسوح ضوئياً ----------------
_TESS_READY = False
_OCR_LANG = "ara+eng"
_OCR_TESSDATA_CONFIG = ""
_PDF_REVIEW_SESSIONS = {}  # temporary local review state; source bytes stay in memory only
_PDF_REVIEW_TTL_SECONDS = 60 * 60
_PDF_REVIEW_MAX_SESSIONS = 3

def _short_windows_path(path):
    """Use an 8.3 path for Tesseract builds that cannot decode Arabic temp paths."""
    if os.name != "nt" or not path:
        return path
    try:
        get_short = ctypes.WinDLL("kernel32", use_last_error=True).GetShortPathNameW
        get_short.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
        get_short.restype = ctypes.c_uint
        buffer = ctypes.create_unicode_buffer(32768)
        length = get_short(os.path.abspath(path), buffer, len(buffer))
        if length and length < len(buffer) and buffer.value.isascii():
            return buffer.value
    except Exception:
        pass
    return path


def _prepare_tesseract():
    """يجهّز Tesseract ويتأكد من وجود اللغة العربية. يرجع (pytesseract, Image)
    أو يرفع خطأ واضح بالعربي بدل ما يفشل بصمت."""
    global _TESS_READY, _OCR_LANG, _OCR_TESSDATA_CONFIG
    try:
        import pytesseract
        from PIL import Image
    except ImportError:
        raise HTTPException(status_code=503, detail="مكتبة قراءة الصور ناقصة. نفّذ الأمر: pip install pytesseract pillow")
    if not _TESS_READY:
        import shutil
        configured_tesseract = os.environ.get("TESSERACT_CMD", "").strip()
        tesseract_path = configured_tesseract if configured_tesseract and os.path.isfile(configured_tesseract) else shutil.which("tesseract")
        if tesseract_path:
            pytesseract.pytesseract.tesseract_cmd = _short_windows_path(tesseract_path)
        configured_tessdata = os.environ.get("TESSDATA_PREFIX", "").strip()
        if configured_tessdata and os.path.isdir(configured_tessdata):
            os.environ["TESSDATA_PREFIX"] = _short_windows_path(configured_tessdata)
        if not tesseract_path:
            candidates = [
                r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Tesseract-OCR", "tesseract.exe"),
            ]
            for p in candidates:
                if p and os.path.isfile(p):
                    tesseract_path = p
                    pytesseract.pytesseract.tesseract_cmd = _short_windows_path(p)
                    break
        data_candidates = []
        if configured_tessdata and os.path.isdir(configured_tessdata):
            data_candidates.append(configured_tessdata)
            nested = os.path.join(configured_tessdata, "tessdata")
            if os.path.isdir(nested):
                data_candidates.append(nested)
        if tesseract_path:
            adjacent = os.path.join(os.path.dirname(tesseract_path), "tessdata")
            if os.path.isdir(adjacent):
                data_candidates.append(adjacent)
        for data_dir in dict.fromkeys(data_candidates):
            exact_arabic = os.path.join(data_dir, "ara.traineddata")
            malformed_arabic = [name for name in os.listdir(data_dir)
                                if re.fullmatch(r"ara\s+\.traineddata", name, re.IGNORECASE)]
            if not os.path.isfile(exact_arabic) and malformed_arabic:
                # Some Windows Tesseract installs ship this language file with a
                # stray space before .traineddata. Copy to the writable vault data
                # directory with normalized names; never modify Program Files.
                normalized_dir = os.path.join(DATA_DIR, "tessdata_normalized")
                os.makedirs(normalized_dir, exist_ok=True)
                for name in os.listdir(data_dir):
                    if name.lower().endswith(".traineddata"):
                        clean_name = re.sub(r"\s+(\.traineddata)$", r"\1", name, flags=re.IGNORECASE)
                        shutil.copy2(os.path.join(data_dir, name), os.path.join(normalized_dir, clean_name))
                data_dir = normalized_dir
                exact_arabic = os.path.join(data_dir, "ara.traineddata")
            if os.path.isfile(exact_arabic):
                short_data_dir = _short_windows_path(data_dir)
                if not short_data_dir.isascii() or any(ch.isspace() for ch in short_data_dir):
                    raise HTTPException(status_code=503, detail="تعذر تجهيز مسار بيانات OCR العربي باسم Windows قصير؛ تحقق من تفعيل الأسماء القصيرة للمجلد المحلي.")
                # pytesseract uses POSIX shlex for get_languages(), where Windows
                # backslashes become escapes. Forward slashes survive both its
                # language probe and Windows Tesseract invocation.
                _OCR_TESSDATA_CONFIG = f"--tessdata-dir {short_data_dir.replace(os.sep, '/')}"
                break
        if not _OCR_TESSDATA_CONFIG:
            # حزمة العربية تُسلَّم مع البرنامج في offline_ocr، فلا يحتاج جهاز العميل إنترنت
            # ولا تثبيتًا يدويًا لقراءة صفحة ممسوحة. تُنسخ إلى مجلد بيانات قابل للكتابة.
            _cands = [os.path.join(b, "offline_ocr", "ara.traineddata") for b in jias_paths.resource_dirs()]
            bundled_ara = next((n for n in _cands if os.path.isfile(n)), "")
            if bundled_ara:
                bundled_dir = os.path.join(DATA_DIR, "tessdata_normalized")
                os.makedirs(bundled_dir, exist_ok=True)
                bundled_target = os.path.join(bundled_dir, "ara.traineddata")
                if (not os.path.isfile(bundled_target)
                        or os.path.getsize(bundled_target) != os.path.getsize(bundled_ara)):
                    shutil.copy2(bundled_ara, bundled_target)
                bundled_short = _short_windows_path(bundled_dir)
                _OCR_TESSDATA_CONFIG = f"--tessdata-dir {bundled_short.replace(os.sep, '/')}"
        try:
            langs = pytesseract.get_languages(config=_OCR_TESSDATA_CONFIG)
        except Exception:
            raise HTTPException(status_code=503, detail="برنامج Tesseract غير مثبت على الجهاز أو غير مضاف إلى PATH. ثبّته ثم أعد فتح نافذة التشغيل (cmd).")
        if "ara" not in langs:
            raise HTTPException(status_code=503, detail="حزمة اللغة العربية (ara) غير مثبتة في Tesseract. أعد تثبيته واختر Arabic من Additional language data.")
        # القراءة بالعربية وحدها أدق كثيرًا من خلط الإنجليزية: نموذج eng يقرأ
        # الحروف العربية المتصلة كحروف لاتينية فيُفسد الكلمة كلها.
        _OCR_LANG = "ara"
        _TESS_READY = True
    return pytesseract, Image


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

def _word_boxes_from_data(data):
    """Word boxes straight from Tesseract's own data, in the order it read them."""
    boxes = []
    for index, word in enumerate(data.get("text", [])):
        word = (word or "").strip()
        if not word:
            continue
        try:
            confidence = float(data["conf"][index])
        except (KeyError, TypeError, ValueError, IndexError):
            continue
        if confidence < 0:
            continue
        try:
            left, top = int(data["left"][index]), int(data["top"][index])
            width, height = int(data["width"][index]), int(data["height"][index])
        except (KeyError, TypeError, ValueError, IndexError):
            continue
        boxes.append({"text": word, "x0": left, "x1": left + width, "y0": top, "y1": top + height})
    return boxes


def _table_digit_refiner():
    """قراءة الأرقام خليةً خلية إن كان القارئ متاحًا؛ وإلا يُبنى الجدول كما هو."""
    try:
        import table_digits
        table_digits.TESSDATA_CONFIG = globals().get("_OCR_TESSDATA_CONFIG", "") or ""
        return table_digits.refine_table
    except Exception:
        return None


def _structured_page_text(img, data):
    """Rebuild the page's structure from the word boxes.

    A ruled table comes back as a real grid and a two-column page comes back column by
    column, right to left, instead of one interleaved block of lines. If the layout
    module or OpenCV is missing, the caller keeps the plain line output.
    """
    try:
        import numpy as np
        import ocr_layout
    except Exception:
        return "", {}
    try:
        boxes = _word_boxes_from_data(data)
        if not boxes:
            return "", {}
        blocks = ocr_layout.build_blocks(np.array(img.convert("L")), boxes,
                                         refine=_table_digit_refiner())
        if not blocks:
            return "", {}
        first = blocks[0]
        if first.get("type") == "table":
            rows = first.get("rows") or []
            width = max((len(r) for r in rows), default=0)
            if len(rows) >= 2 and width >= 2:
                return ocr_layout.render_markdown(blocks), {
                    "table_reconstructed": True,
                    "table_rows": len(rows),
                    "table_columns": width,
                }
            return "", {}
        if int(first.get("columns", 1) or 1) > 1:
            return ocr_layout.render_markdown(blocks), {
                "table_reconstructed": False,
                "columns": int(first["columns"]),
            }
    except Exception:
        return "", {}
    return "", {}

def _ocr_image_with_confidence(img_bytes: bytes) -> tuple[str, dict]:
    pyt, Image = _prepare_tesseract()
    try:
        img = Image.open(io.BytesIO(img_bytes))
    except Exception:
        return "", {"mean_confidence": 0.0, "confident_word_ratio": 0.0, "word_count": 0}
    import pytesseract
    data = pyt.image_to_data(img, lang=_OCR_LANG,
        config=(f"{_OCR_TESSDATA_CONFIG} --oem 1 --psm 3").strip(),
        output_type=pytesseract.Output.DICT)
    lines, confidences, digit_boxes, word_boxes = [], [], [], []
    current_key, current_words = None, []
    for index, word in enumerate(data.get("text", [])):
        word = (word or "").strip()
        if word and any(ch.isdigit() for ch in word):
            try:
                digit_boxes.append((word, int(data["left"][index]), int(data["top"][index]),
                                    int(data["width"][index]), int(data["height"][index])))
            except (KeyError, TypeError, ValueError, IndexError):
                pass
        try:
            confidence = float(data["conf"][index])
        except (KeyError, TypeError, ValueError):
            confidence = -1
        if word and confidence >= 0:
            key = (data.get("block_num", [0])[index], data.get("par_num", [0])[index],
                   data.get("line_num", [0])[index])
            if current_key is not None and key != current_key:
                lines.append(" ".join(current_words))
                current_words = []
            current_key = key
            current_words.append(word)
            confidences.append(confidence)
            try:
                word_boxes.append((int(data["left"][index]), int(data["top"][index]),
                                   int(data["width"][index]), int(data["height"][index])))
            except (KeyError, TypeError, ValueError, IndexError):
                pass
    if current_words:
        lines.append(" ".join(current_words))
    structured_text, structure_info = _structured_page_text(img, data)
    mean_confidence = sum(confidences) / len(confidences) if confidences else 0.0
    confident_ratio = sum(value >= 50 for value in confidences) / len(confidences) if confidences else 0.0
    try:
        gray = img.convert("L")
        # قياس تغطية الحبر معاير على نحو 1500 بكسل عرضًا. الدقة العالية تُظهر
        # خطوط الجداول وحدود الخلايا كحبر إضافي، فترفع الرفض بلا سبب.
        metric_scale = min(1.0, 1500.0 / max(1, gray.width))
        if metric_scale < 1.0:
            gray = gray.resize((max(1, int(gray.width * metric_scale)),
                                max(1, int(gray.height * metric_scale))))
            word_boxes = [(int(left * metric_scale), int(top * metric_scale),
                           max(1, int(width * metric_scale)), max(1, int(height * metric_scale)))
                          for left, top, width, height in word_boxes]
        histogram = gray.histogram()
        total_dark = sum(histogram[:128])
        dark_ratio = total_dark / max(1, gray.width * gray.height)
        covered_dark = 0
        for left, top, width, height in word_boxes:
            if width <= 0 or height <= 0:
                continue
            # هامش صغير حول كل كلمة: الحروف العربية الرقيقة قد تسقط خارج الصندوق
            # عند الدقة العالية، فيبدو الحبر غير مغطى مع أن الكلمة قُرئت.
            pad = max(2, int(height * 0.15))
            box_hist = gray.crop((max(0, left - pad), max(0, top - pad),
                                  left + width + pad, top + height + pad)).histogram()
            covered_dark += sum(box_hist[:128])
        ink_coverage = min(1.0, covered_dark / total_dark) if total_dark else 1.0
        table_detected = _detect_table_grid(gray)
    except Exception:
        dark_ratio, ink_coverage, table_detected = 0.0, 1.0, False
    return (structured_text or "\n".join(lines)), {"mean_confidence": round(mean_confidence, 1),
                               "confident_word_ratio": round(confident_ratio, 3),
                               "word_count": len(confidences),
                               "dark_ratio": round(dark_ratio, 4),
                               "ink_coverage": round(ink_coverage, 3),
                               "table_detected": table_detected,
                               "_digit_boxes": digit_boxes,
                               **structure_info}

def _ocr_confidence_acceptable(metrics: dict) -> bool:
    """A confidence estimate is a failure gate, not proof of textual correctness.

    Coverage guard: on an ink-dense page, most dark pixels must sit inside
    recognized word boxes. Table grids, stamps and pictures carry ink that no word
    box covers, so a page whose ink is mostly outside recognized words is treated
    as unread even when the recognized words are confident. Font size does not
    distort this measure. Better an extra manual review than a silently partial page.
    """
    if not (float(metrics.get("mean_confidence", 0) or 0) >= 75.0 and
            float(metrics.get("confident_word_ratio", 0) or 0) >= 0.8 and
            int(metrics.get("word_count", 0) or 0) > 0):
        return False
    dark_ratio = float(metrics.get("dark_ratio", 0) or 0)
    if dark_ratio >= 0.005 and float(metrics.get("ink_coverage", 1) or 0) < 0.6:
        return False
    # A table page is no longer rejected on sight: when the grid was rebuilt with
    # rows and columns the text is usable. Only an unreconstructed table stays
    # review-gated, because its cells would arrive merged into one line.
    if metrics.get("table_detected") and not metrics.get("table_reconstructed"):
        return False
    return True

def _ocr_image(img_bytes: bytes) -> str:
    return _ocr_image_with_confidence(img_bytes)[0]

_ARABIC_PRESENTATION_FORMS = re.compile(r"[\uFB50-\uFDFF\uFE70-\uFEFF]")
_ARABIC_LETTERS = re.compile(r"[\u0621-\u064A]")
_PRIVATE_OR_REPLACEMENT = re.compile(r"[\uE000-\uF8FF\uFFFD\x00]")
_PDF_CONTROL_CHARS = re.compile(r"[\x01-\x08\x0B\x0C\x0E-\x1F]")
PDF_MAX_PAGES = int(os.environ.get("JIAS_PDF_MAX_PAGES", "3000"))
PDF_MAX_OCR_PAGES = int(os.environ.get("JIAS_PDF_MAX_OCR_PAGES", "3000"))

def _pdf_text_has_dense_presentation_forms(text: str) -> bool:
    raw = text or ""
    visible = [ch for ch in raw if not ch.isspace()]
    count = len(_ARABIC_PRESENTATION_FORMS.findall(raw))
    return count >= 4 and bool(visible) and count / len(visible) >= 0.25

def _normalize_pdf_text(text: str) -> str:
    """Normalize Arabic presentation glyphs without rewriting words or punctuation."""
    return unicodedata.normalize("NFKC", text or "")

_AR_FWD_WORDS = {"على", "إلى", "التي", "الذي", "هذا", "هذه", "ذلك", "بعد", "كان", "وقد", "الى", "عن", "مع", "قد", "تم", "لم", "أو", "في", "من", "أن", "إن"}
_AR_REV_WORDS = {w[::-1] for w in _AR_FWD_WORDS}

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


def _ocr_page_best_effort(page) -> tuple[str, dict]:
    """Try a readable local render first, then a sharper/higher-DPI retry if needed."""
    attempts = []
    max_ocr_pixels = 18_000_000
    page_area = max(1.0, float(page.rect.width * page.rect.height))
    # 300 نقطة/بوصة هو الحد الأدنى المقبول للخط العربي المطبوع؛ 180 كانت تُسقط
    # نقاط الحروف وتخلط الكلمات. تُجرّب الصفحة كما هي، ثم بعد تحسين الصورة،
    # ثم بدقة أعلى، ويُختار أفضل ناتج بالثقة والتغطية.
    for dpi, enhance in ((300, False), (400, False), (300, True)):
        try:
            scale = dpi / 72.0
            if page_area * scale * scale > max_ocr_pixels:
                scale = (max_ocr_pixels / page_area) ** 0.5
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            image_bytes = pix.tobytes("png")
            if enhance:
                try:
                    from PIL import Image as _PILImage
                    prepared = _preprocess_for_ocr(_PILImage.open(io.BytesIO(image_bytes)))
                    buffer = io.BytesIO()
                    prepared.save(buffer, format="PNG")
                    image_bytes = buffer.getvalue()
                except Exception:
                    pass
            recognized, confidence = _ocr_image_with_confidence(image_bytes)
            confidence["_scale"] = scale
            attempts.append((recognized, confidence))
            if _ocr_confidence_acceptable(confidence):
                break
        except HTTPException:
            raise
        except Exception:
            continue
    if not attempts:
        return "", {"mean_confidence": 0.0, "confident_word_ratio": 0.0, "word_count": 0}
    # Select a candidate by confidence and coverage; this is only an OCR aid, not
    # a legal-quality decision. Low-confidence text remains review-gated below.
    def score(item):
        text, metrics = item
        return (float(metrics.get("mean_confidence", 0) or 0) * 0.6
                + float(metrics.get("confident_word_ratio", 0) or 0) * 35
                + min(int(metrics.get("word_count", 0) or 0), 100) * 0.05
                + (0.01 if text.strip() else 0))
    return max(attempts, key=score)

def extract_pdf_text_with_quality(file_bytes: bytes) -> tuple[str, dict]:
    """Extract each page, OCR suspicious text pages, and report unreadable pages.

    OCR output is still only a reading aid; callers must preserve a human source check.
    A page with obvious glyph-map corruption and failed OCR is left empty, never passed
    to legal analysis as if its malformed characters were reliable source wording.
    """
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise HTTPException(status_code=422, detail=(
            "تعذر فتح ملف PDF؛ قد يكون تالفًا أو ليس PDF حقيقيًا. أعد حفظه من مصدره ثم حاول مرة أخرى."
        )) from exc
    if doc.needs_pass:
        raise HTTPException(status_code=422, detail="ملف PDF محمي بكلمة مرور. أزل الحماية من نسخة تملك حق استخدامها ثم أعد الإيداع.")
    if not doc.page_count:
        raise HTTPException(status_code=422, detail="ملف PDF لا يحتوي صفحات قابلة للقراءة.")
    if doc.page_count > PDF_MAX_PAGES:
        raise HTTPException(status_code=413, detail=f"ملف PDF يتجاوز الحد المدعوم ({PDF_MAX_PAGES} صفحة). قسّمه إلى ملفات أصغر.")
    parts, ocr_pages, unreadable_pages, ocr_pages_without_arabic, blank_pages = [], [], [], [], []
    low_confidence_ocr_pages, ocr_confidence, table_pages = [], {}, []
    numeric_items = []
    marked_cells = {}
    for page_no, page in enumerate(doc, 1):
        try:
            raw_native_text = page.get_text("text") or ""
        except Exception:
            raw_native_text = ""
        suspicious_native = _pdf_text_needs_ocr(raw_native_text)
        presentation_suspect_native = _pdf_text_has_dense_presentation_forms(raw_native_text)
        native_text = _normalize_pdf_text(raw_native_text)
        image_backed = _pdf_page_has_substantial_image(page)
        # A scanned page can have a selectable page number/header. OCR it when
        # the embedded text is too sparse to represent the actual page content.
        sparse_image_text = image_backed and len(re.sub(r"\s+", "", native_text)) < 80
        needs_ocr = not native_text.strip() or suspicious_native or sparse_image_text
        page_text = native_text
        if needs_ocr:
            if not native_text.strip() and _pdf_page_is_visually_blank(page):
                blank_pages.append(page_no)
                parts.append(f"[صفحة {page_no}]\n[صفحة خالية]\n")
                continue
            if len(ocr_pages) + len(unreadable_pages) >= PDF_MAX_OCR_PAGES:
                page_text = "[تعذر تشغيل OCR لهذه الصفحة بسبب بلوغ الحد الآمن لعدد صفحات OCR]"
                unreadable_pages.append(page_no)
                parts.append(f"[صفحة {page_no}]\n{page_text}\n")
                continue
            try:
                recognized, confidence = _ocr_page_best_effort(page)
                digit_boxes = confidence.pop("_digit_boxes", [])
                digit_scale = confidence.pop("_scale", 260 / 72.0)
                if confidence.get("table_detected"):
                    table_pages.append(page_no)
                ocr_confidence[page_no] = confidence
                try:
                    recognized, page_numeric = numeric_audit.second_pass_page(
                        page, page_no, recognized, digit_boxes, digit_scale)
                    if page_numeric:
                        numeric_items.extend(page_numeric)
                except Exception:
                    pass
                arabic_expected = bool(_ARABIC_LETTERS.search(native_text) or
                                       _ARABIC_PRESENTATION_FORMS.search(native_text))
                arabic_recognized = len(_ARABIC_LETTERS.findall(recognized))
                arabic_reading_failed = arabic_expected and arabic_recognized < 3
                if (recognized.strip() and _ocr_confidence_acceptable(confidence)
                        and not _pdf_text_needs_ocr(recognized)
                        and not presentation_suspect_native
                        and not arabic_reading_failed):
                    page_text = recognized
                    ocr_pages.append(page_no)
                    if arabic_recognized < 3:
                        ocr_pages_without_arabic.append(page_no)
                else:
                    # Retain a candidate only for the deposit-review screen. Strict
                    # analysis callers still reject this page via unreadable_pages.
                    page_text = native_text.strip()
                    if recognized.strip():
                        page_text += ("\n" if page_text else "") + "[مقترح OCR غير معتمد للمراجعة]\n" + recognized.strip()
                    unreadable_pages.append(page_no)
                    if recognized.strip() and not _ocr_confidence_acceptable(confidence):
                        low_confidence_ocr_pages.append(page_no)
            except HTTPException:
                page_text = native_text.strip()
                unreadable_pages.append(page_no)
            except Exception:
                page_text = native_text.strip()
                unreadable_pages.append(page_no)
        if not page_text.strip() and page_no in unreadable_pages:
            page_text = "[تعذر استخراج نص موثوق؛ راجع صورة الصفحة قبل الاعتماد]"
        _marks = _count_table_marks(page_text)
        if _marks:
            marked_cells[page_no] = _marks
        parts.append(f"[صفحة {page_no}]\n{page_text}")
    return "\n".join(parts), {
        "total_pages": len(doc), "ocr_pages": ocr_pages,
        "unreadable_pages": unreadable_pages,
        "blank_pages": blank_pages,
        "ocr_pages_without_arabic": ocr_pages_without_arabic,
        "low_confidence_ocr_pages": low_confidence_ocr_pages,
        "ocr_confidence": ocr_confidence,
        "table_pages": table_pages,
        "numeric_items": numeric_items,
        "marked_cells": marked_cells,
    }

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

def extract_pdf_for_deposit(file_bytes: bytes) -> tuple[str, dict]:
    """Return PDF text for a human-review queue; never mark it legally approved."""
    extracted, diagnostics = extract_pdf_text_with_quality(file_bytes)
    pages_with_text = [
        line for line in extracted.splitlines()
        if line.strip() and not line.startswith("[صفحة ")
        and not line.startswith("[تعذر ") and line.strip() != "[صفحة خالية]"
    ]
    if not pages_with_text:
        raise HTTPException(status_code=422, detail=(
            "لم يُستخرج نص قابل للمراجعة من ملف PDF. تحقق من أنه غير محمي، "
            "وجرب نسخة أوضح أو ارفع الصفحات كصور واضحة."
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
    return "؛ ".join(warnings)

def _purge_pdf_review_sessions():
    cutoff = time.time() - _PDF_REVIEW_TTL_SECONDS
    for sid in [sid for sid, row in _PDF_REVIEW_SESSIONS.items() if row.get("created", 0) < cutoff]:
        _PDF_REVIEW_SESSIONS.pop(sid, None)

def _get_pdf_review_session(session_id: str, owner: str) -> dict:
    _purge_pdf_review_sessions()
    row = _PDF_REVIEW_SESSIONS.get(session_id)
    if not row or not owner or not hmac.compare_digest(row.get("owner", ""), owner):
        raise HTTPException(status_code=404, detail="انتهت جلسة مراجعة PDF أو لا تخص جلسة الخزنة الحالية. أعد اختيار الملف.")
    return row

def _load_saved_pdf_reviews(source_sha256: str, source_name: str) -> dict:
    with closing(sqlite3.connect(DB_NAME)) as conn:
        rows = conn.execute("""SELECT page_number, decision, reviewed_text FROM pdf_page_reviews
                              WHERE source_sha256=? AND source_name=? ORDER BY page_number""",
                            (source_sha256, source_name)).fetchall()
    return {int(page): {"page": int(page), "decision": decision, "text": text,
                        "source": source_name, "persisted": True}
            for page, decision, text in rows}

def _persist_pdf_page_review(source_sha256: str, source_name: str, page_number: int,
                             decision: str, reviewed_text: str = "") -> None:
    if decision == "pending":
        with closing(sqlite3.connect(DB_NAME)) as conn, conn:
            conn.execute("DELETE FROM pdf_page_reviews WHERE source_sha256=? AND source_name=? AND page_number=?",
                         (source_sha256, source_name, page_number))
        return
    with closing(sqlite3.connect(DB_NAME)) as conn, conn:
        conn.execute("""INSERT INTO pdf_page_reviews
            (source_sha256,source_name,page_number,decision,reviewed_text,updated_at)
            VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)
            ON CONFLICT(source_sha256,source_name,page_number) DO UPDATE SET
            decision=excluded.decision, reviewed_text=excluded.reviewed_text,
            updated_at=CURRENT_TIMESTAMP""",
            (source_sha256, source_name, page_number, decision, reviewed_text))

def _count_table_marks(text: str) -> int:
    """عدد الخانات التي علّمها قارئ الأرقام «؟» في نص الصفحة (صفوف الجداول فقط)."""
    try:
        import table_digits
        return table_digits.count_marks(text)
    except Exception:
        n = 0
        for line in (text or "").splitlines():
            if "|" in line:
                n += line.count("؟")
        return n


def _scan_pdf_pages(file_bytes: bytes) -> dict:
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise HTTPException(status_code=422, detail="تعذر فتح PDF. تحقق من سلامة الملف ثم أعد اختياره.") from exc
    if len(doc) < 1 or len(doc) > PDF_MAX_PAGES:
        raise HTTPException(status_code=413, detail=f"عدد صفحات PDF خارج النطاق المدعوم للمراجعة (1–{PDF_MAX_PAGES} صفحة).")
    rows, candidates = [], []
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
        row = {"page": page_number, "native_chars": len(stripped), "native_text": text,
               "candidate": bool(reasons), "reasons": reasons}
        rows.append(row)
        if reasons:
            candidates.append(row)
    return {"total_pages": len(doc), "pages": rows, "candidates": candidates}

def _native_pdf_text_usable(text: str) -> bool:
    text = text or ""
    bad_count = len(re.findall(r"[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFD\uE000-\uF8FF\uFB50-\uFDFF\uFE70-\uFEFF]", text))
    visible_count = sum(not ch.isspace() for ch in text)
    symbol_count = sum(unicodedata.category(ch).startswith(("S", "C")) and not ch.isspace() for ch in text)
    return bool(text.strip()) and not _pdf_text_needs_ocr(text) and not bad_count and not (
        visible_count >= 20 and symbol_count / visible_count >= 0.18)
