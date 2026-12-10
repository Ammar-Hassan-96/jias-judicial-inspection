import numeric_audit
import unicodedata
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
        # 1) بيانات العربية التي نسلّمها مع البرنامج أولًا، دائمًا وأيًّا كان tesseract.exe.
        #    السبب: Tesseract المثبت على الجهاز قد يكون بلا حزمة عربية صالحة، أو فيها ملف
        #    تالف. كان ترتيب البحث يبدأ بتثبيت الجهاز، فإذا وجد ملفًا اسمه ara.traineddata
        #    استخدمه ولو كان تالفًا، فيقول Tesseract: Failed loading language ara.
        #    البيانات التي نسلّمها هي المرجع، و--tessdata-dir يُمرَّر في كل نداء.
        data_candidates = []
        bundled_ara = ""
        for _base in jias_paths.resource_dirs():
            _cand = os.path.join(_base, "offline_ocr", "ara.traineddata")
            if os.path.isfile(_cand):
                bundled_ara = _cand
                break
        if bundled_ara:
            bundled_dir = os.path.join(DATA_DIR, "tessdata_normalized")
            os.makedirs(bundled_dir, exist_ok=True)
            bundled_target = os.path.join(bundled_dir, "ara.traineddata")
            if (not os.path.isfile(bundled_target)
                    or os.path.getsize(bundled_target) != os.path.getsize(bundled_ara)):
                shutil.copy2(bundled_ara, bundled_target)
            data_candidates.append(bundled_dir)
        # 2) بيانات تثبيت الجهاز بعدها، احتياطًا فقط إن لم تكن الحزمة في النسخة.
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
                if not short_data_dir.isascii():
                    raise HTTPException(status_code=503, detail="تعذر تجهيز مسار بيانات OCR العربي: المسار يحوي حروفًا غير لاتينية لا يقرأها Tesseract. انقل مجلد البيانات إلى مسار لاتيني.")
                # pytesseract uses POSIX shlex for get_languages(), where Windows
                # backslashes become escapes. Forward slashes survive both its
                # language probe and Windows Tesseract invocation. The path is quoted:
                # shlex splits on spaces, and a Windows user name like "Gigabyte HP"
                # would otherwise cut the path in half and Tesseract would find no language.
                _OCR_TESSDATA_CONFIG = '--tessdata-dir "%s"' % short_data_dir.replace(os.sep, '/')
                break
        if not _OCR_TESSDATA_CONFIG:
            raise HTTPException(status_code=503, detail="حزمة اللغة العربية غير موجودة: offline_ocr/ara.traineddata مفقود من النسخة، ولا يوجد بديل عربي صالح في Tesseract المثبت على الجهاز.")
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


_DIGITS_ONLY = re.compile(r"[\d\u0660-\u0669]+")
_ASCII_TO_ARABIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
# الحبر داخل صندوق رقم الطبقة: مقيس على هذه الصفحات، الرقم المطبوع 0.159 إلى 0.246
# ورقم طبقة لا حبر له 0.0000 (صفحة الغلاف تحمل "0" في التذييل بلا أثر على الورق).
_LAYER_INK_MIN = 0.02
_LAYER_INK_DPI = 200


def _to_arabic_indic(value):
    """الرقم كما يُطبع على الورقة، لا كما تُصدّره الطبقة بأرقام لاتينية."""
    return (value or "").translate(_ASCII_TO_ARABIC)


def _layer_number_context(page):
    """أرقام طبقة النص ومواضعها، للصفحة التي يقرؤها OCR.

    الطبقة في هذا المسح تُخطئ في الكلمات وتُصيب في الأرقام، لكنها تحمل أيضًا أرقامًا
    لا أثر لها على الورق (رقم صفحة مخفي)، فتُقاس بالحبر قبل أن تُقبل.
    """
    try:
        words = page.get_text("words") or []
    except Exception:
        return None
    items = []
    for word in words:
        try:
            text = (word[4] or "").strip()
            if not text or not _DIGITS_ONLY.fullmatch(text):
                continue
            items.append({"box": [float(word[0]), float(word[1]), float(word[2]), float(word[3])],
                          "text": text})
        except (IndexError, TypeError, ValueError):
            continue
    if not items:
        return None
    context = {"words": items}
    try:
        import numpy as _np
        from PIL import Image as _PILImage
        scale = _LAYER_INK_DPI / 72.0
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        img = _PILImage.open(io.BytesIO(pix.tobytes("png"))).convert("L")
        mask = _np.array(img) < 128
        context["mask"] = mask
        context["mask_scale"] = mask.shape[1] / float(page.rect.width or 1.0)
    except Exception:
        pass
    return context


def _layer_word_has_ink(layer, box):
    """هل يوجد حبر في صندوق الرقم؟ بلا قياس لا تُقبل الطبقة."""
    mask = layer.get("mask")
    mask_scale = layer.get("mask_scale")
    if mask is None or not mask_scale:
        return True
    try:
        x0, y0, x1, y1 = [value * mask_scale for value in box]
    except (TypeError, ValueError):
        return False
    width, height = x1 - x0, y1 - y0
    # حواف الصندوق قد تلمس خطًا في الإطار أو قاعدة الجدول؛ الحبر المطلوب في قلبه
    x0, x1 = x0 + width * 0.15, x1 - width * 0.15
    y0, y1 = y0 + height * 0.15, y1 - height * 0.15
    crop = mask[max(0, int(y0)):int(y1) + 1, max(0, int(x0)):int(x1) + 1]
    if crop.size == 0:
        return False
    return float(crop.mean()) >= _LAYER_INK_MIN


def _layer_number_at(layer, scale, box):
    """رقم الطبقة الذي يقع في هذا الموضع وحده؛ متعدد أو بلا حبر يُرجع None."""
    hits = []
    for word in layer.get("words") or []:
        bx0, by0, bx1, by1 = word["box"]
        center_x = (bx0 + bx1) / 2.0 * scale
        center_y = (by0 + by1) / 2.0 * scale
        if box["x0"] <= center_x <= box["x1"] and box["y0"] <= center_y <= box["y1"]:
            if _layer_word_has_ink(layer, word["box"]):
                hits.append(word["text"])
    return hits[0] if len(hits) == 1 else None


def _merge_layer_numbers(boxes, layer, scale):
    """يستبدل أرقام OCR الخاطئة بأرقام الطبقة حين يقع رقم الطبقة في الموضع نفسه."""
    merged, count = [], 0
    for box in boxes:
        text = (box.get("text") or "").strip()
        if text and _DIGITS_ONLY.fullmatch(text):
            hit = _layer_number_at(layer, scale, box)
            converted = _to_arabic_indic(hit or text)
            if converted != text:
                box = dict(box, text=converted)
                if hit:
                    count += 1
        merged.append(box)
    return merged, count


def _merge_cell_number(layer, scale, cell_box, text):
    """خلية رقم: تُقرأ من الطبقة إن وُجد رقم مطابق لموضعها، وإلا يبقى ما قرأه OCR."""
    stripped = (text or "").strip()
    if stripped and not _DIGITS_ONLY.fullmatch(stripped):
        return None, ""          # خلية كلام: لا تُمسّ
    box = {"x0": cell_box[0], "y0": cell_box[1], "x1": cell_box[2], "y1": cell_box[3]}
    hit = _layer_number_at(layer, scale, box)
    if hit:
        value = _to_arabic_indic(hit)
        return (value, "layer") if value != stripped else (None, "layer")
    if not stripped:
        return None, "ocr_empty"
    # الرقم الذي قرأه OCR يبقى، ويُعرض بأرقام الورقة لا بأرقام الطبقة
    return (_to_arabic_indic(stripped) if _to_arabic_indic(stripped) != stripped else None, "ocr")


def _structured_page_text(img, data, layer=None, page_width_pt=None):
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
        scale = None
        if layer and page_width_pt:
            try:
                scale = float(img.width) / float(page_width_pt)
            except (TypeError, ValueError, ZeroDivisionError):
                scale = None
        merged_count = 0
        gray = np.array(img.convert("L"))
        grid_is_table = False
        try:
            grid_xs, grid_ys = ocr_layout.table_grid(gray)
            if not ocr_layout.grid_explains_page(boxes, grid_xs, grid_ys):
                grid_xs = []          # إطار لا جدول: تُقرأ الصفحة نصًا، فلا قارئ خانات
            else:
                grid_is_table = True
        except Exception:
            grid_xs = []
        # صفحة جدول: الأرقام تُقرأ بعد القراءة الثانية للخانات (refine)، فدمج الكلمات
        # قبلها كان يُبطلها. صفحة نص: الكلمات وحدها هي المتاحة، فتُدمج قبل البناء.
        reader = None
        if layer and scale:
            if grid_xs:
                def reader(row, column, cell_box, text):
                    return _merge_cell_number(layer, scale, cell_box, text)
            else:
                boxes, merged_count = _merge_layer_numbers(boxes, layer, scale)
        blocks = ocr_layout.build_blocks(gray, boxes,
                                         refine=_table_digit_refiner(), cell_reader=reader)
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
                    "table_marked_cells": len(first.get("marked") or []),
                    "table_marked_boxes": first.get("marked_boxes") or [],
                    "numbers_from_layer": merged_count + sum(
                        1 for source in (first.get("cell_sources") or []) if source[2] == "layer"),
                }
            return "", {"grid_is_table": grid_is_table}
        if int(first.get("columns", 1) or 1) > 1:
            return ocr_layout.render_markdown(blocks), {
                "table_reconstructed": False,
                "grid_is_table": grid_is_table,
                "columns": int(first["columns"]),
                "numbers_from_layer": merged_count,
            }
    except Exception:
        return "", {}
    return "", {}

def _normalize_ocr_arabic(text: str) -> str:
    """نص OCR يُخزَّن عربيًا عاديًا: NFKC يفكّ الليغاتورات وأشكال الكلمات، وما تبقّى من
    محارف العرض يُحذف، والتطويل يُزال. محرك على ويندوز قد يخرج «ﻻ» و«ﷲ» وأشكالًا موضعية؛
    تخزينها كما هي يعني أن البحث لا يجد كلمة واحدة في صفحة ممسوحة."""
    text = unicodedata.normalize("NFKC", str(text or ""))
    return _ARABIC_PRESENTATION_FORMS.sub("", text).replace("\u0640", "")


def _ocr_image_with_confidence(img_bytes: bytes, layer=None, page_width_pt=None) -> tuple[str, dict]:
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
            # الثقة تُحسب على الكلمات وحدها: نقاط الحقول وسطّر الترقيم ليست كلمات،
            # وكانت تُسقط ثقة النماذج السليمة (صفحة 138: 22 كلمة وثقة 58.6).
            if _has_letter(word):
                confidences.append(confidence)
            try:
                word_boxes.append((int(data["left"][index]), int(data["top"][index]),
                                   int(data["width"][index]), int(data["height"][index])))
            except (KeyError, TypeError, ValueError, IndexError):
                pass
    if current_words:
        lines.append(" ".join(current_words))
    structured_text, structure_info = _structured_page_text(img, data, layer=layer,
                                                           page_width_pt=page_width_pt)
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
    metrics = {"mean_confidence": round(mean_confidence, 1),
               "confident_word_ratio": round(confident_ratio, 3),
               "word_count": len(confidences),
               "dark_ratio": round(dark_ratio, 4),
               "ink_coverage": round(ink_coverage, 3),
               "table_detected": table_detected,
               "_digit_boxes": digit_boxes,
               **structure_info}
    metrics["maybe_incomplete"] = _page_text_maybe_incomplete(metrics)
    return _normalize_ocr_arabic(structured_text or "\n".join(lines)), metrics

_INK_INSIDE_WORDS_MIN = 0.05
# أقل من هذا العدد من الكلمات: صفحة قصيرة، تُقاس بعدد الكلمات الواثقة لا بنسبتها.
_SHORT_PAGE_WORDS = 30
_SHORT_PAGE_CONFIDENT_MIN = 3
# صفحة طويلة: عدد كبير من الكلمات الواثقة يغني عن نسبة الكلمات.
_LONG_PAGE_CONFIDENT_WORDS = 100
_LONG_PAGE_CONFIDENCE_MIN = 70.0
# نموذج متناثر النص: يُحكم بحبره لا بثقته، لأن نقاط الحقول تُسقط الثقة وحدها.
_SPARSE_PAGE_WORDS = 100
_SPARSE_PAGE_CONFIDENT_MIN = 5
_SPARSE_PAGE_CONFIDENCE_MIN = 50.0
_SPARSE_PAGE_INK_MIN = 0.10

def _page_text_maybe_incomplete(metrics: dict) -> bool:
    """صفحة فيها حبر ظاهر لم تقع عليه الكلمات المقروءة: النص ناقص ولو بدا نصًا.

    المقيس على مسح التفتيش (صفحات مقروءة كصور، الطبقة مستبعدة): الحبر الواقع داخل
    كلمات مقروءة من 0.109 (صفحة شبه خالية) إلى 0.792، وصفحة 147 سليمة 0.49،
    وصفحة 140 نموذج 0.40، وصفحة العنوان 0.298. الصفحة نفسها (147) بعد إضاءة غير
    متساوية وضجيج نسخ تسقط إلى 0.008 مع 12 كلمة من 157. العتبة 0.05 تفصل
    الحالتين بفارق يزيد على عشر مرات من الجهتين، ولا تطلق على أي صفحة سليمة قيست.
    """
    if int(metrics.get("word_count", 0) or 0) <= 0:
        return False
    if float(metrics.get("dark_ratio", 0) or 0) < 0.005:
        return False
    return float(metrics.get("ink_coverage", 1) or 0) < _INK_INSIDE_WORDS_MIN

def _ocr_confidence_acceptable(metrics: dict) -> bool:
    """A confidence estimate is a failure gate, not proof of textual correctness.

    Coverage guard: on an ink-dense page, most dark pixels must sit inside
    recognized word boxes. Table grids, stamps and pictures carry ink that no word
    box covers, so a page whose ink is mostly outside recognized words is treated
    as unread even when the recognized words are confident. Font size does not
    distort this measure. Better an extra manual review than a silently partial page.
    """
    confidence = float(metrics.get("mean_confidence", 0) or 0)
    ratio = float(metrics.get("confident_word_ratio", 0) or 0)
    words = int(metrics.get("word_count", 0) or 0)
    if words <= 0:
        return False
    confident_words = int(round(ratio * words))
    # صفحة طويلة فيها عدد كبير من الكلمات الواثقة تُقرأ ولو أسقطت كلمات رديئة
    # نسبتها تحت 0.8 أو خفضت الثقة تحت 75: صفحة 6 (فهرس) 164 كلمة، 130 واثقة،
    # ثقة 74.7، ونسبتها 0.793. ما يُرفض يبقى مرفوضًا: صفحتان خاليتان، وثلاث
    # قراءات توقيع قصيرة، وصفحة 147 المضطربة (0.008 حبر)، وصفحة كلمتين.
    long_page_ok = confident_words >= _LONG_PAGE_CONFIDENT_WORDS and confidence >= _LONG_PAGE_CONFIDENCE_MIN
    # نموذج متناثر النص: قليل الكلمات، لكن حبره داخل كلماته كما في أي صفحة سليمة.
    # العتبة على الحبر لا على الثقة: الصفحة السليمة 0.167 و0.181 و0.26، والصفحة
    # المضطربة 0.008، وصفحات المسح الخالية 0.0. ولأن قراءة التوقيع في المسح فيها
    # حبر 0.156 إلى 0.171، لا يكفي الحبر وحده: يُشترط خمس كلمات واثقة وثقة 50،
    # وقراءات التوقيع 2 و4 كلمات بثقة 28 و59.5 وكلمتان واثقتان.
    sparse_form_ok = (words < _SPARSE_PAGE_WORDS
                      and confident_words >= _SPARSE_PAGE_CONFIDENT_MIN
                      and confidence >= _SPARSE_PAGE_CONFIDENCE_MIN
                      and float(metrics.get("ink_coverage", 0) or 0) >= _SPARSE_PAGE_INK_MIN)
    if confidence < 75.0 and not (long_page_ok or sparse_form_ok):
        return False
    if words < _SHORT_PAGE_WORDS:
        # صفحة قصيرة (صفحة باب، أو صفحة أخيرة بخاتم): كلمة واحدة مردودة تُسقط النسبة
        # تحت 0.8 فتُعلَّم الصفحة غير مقروءة وهي مقروءة. تُقاس بعدد الكلمات الواثقة
        # المطلق بدل النسبة، فلا تمرّ قراءة قصيرة رديئة: صفحة 137 فيها 11 كلمة
        # واثقة من 14، وصفحة 161 أربع كلمات واثقة، وقراءات التوقيع القصيرة في المسح
        # (1 و5 و7 كلمات) ثقتها 53.0 و72.2 و54.3 فتبقى مردودة بشرط الثقة.
        if int(round(ratio * words)) < _SHORT_PAGE_CONFIDENT_MIN:
            return False
    elif ratio < 0.8 and not long_page_ok:
        return False
    dark_ratio = float(metrics.get("dark_ratio", 0) or 0)
    # خطوط الجدول حبر لا يغطيه صندوق كلمة، فصفحة جدول سليمة تفشل هذا الشرط دائمًا.
    # الشرط غايته كشف قراءة ناقصة للنص، لا بنية الجدول: يُستثنى الجدول المبني.
    # العتبة 0.6 كانت تُسقط صفحات سليمة: في مسح التفتيش الحبر داخل الكلمات 0.105
    # إلى 0.797، وصفحة 147 السليمة 0.505، ونموذج 140 0.514، وصفحة العنوان 0.298.
    # ما يميّز القراءة الساقطة فعلًا هو أن الحبر لم تقع عليه الكلمات أصلًا: الصفحة
    # نفسها بعد إضاءة غير متساوية وضجيج 0.008 مع 12 كلمة من 157. العتبة 0.05 تفصل
    # الحالتين بفارق يزيد على عشر مرات، فلا تُعلَّم صفحة سليمة ولا تمرّ صفحة ساقطة.
    table_ok = bool(metrics.get("table_reconstructed"))
    if (not table_ok) and dark_ratio >= 0.005 and float(metrics.get("ink_coverage", 1) or 0) < _INK_INSIDE_WORDS_MIN:
        return False
    # A table page is no longer rejected on sight: when the grid was rebuilt with
    # rows and columns the text is usable. Only an unreconstructed table stays
    # review-gated, because its cells would arrive merged into one line.
    # إطار الصفحة والنماذج يُقرأ شبكةً في كاشف الحدود، فكان كل نموذج في مسح التفتيش
    # يُعلَّم «غير مقروء» بلا سبب. الشرط يخصّ جدولًا حقيقيًا فشل بناؤه: الشبكة تُقبل
    # طاولةً إذا كانت تُفسّر الصفحة (grid_is_table)، وحينها فقط يُشترط بناؤها.
    if metrics.get("grid_is_table") and not metrics.get("table_reconstructed"):
        return False
    return True

def _ocr_image(img_bytes: bytes) -> str:
    return _ocr_image_with_confidence(img_bytes)[0]

_ARABIC_PRESENTATION_FORMS = re.compile(r"[\uFB50-\uFDFF\uFE70-\uFEFF]")
_ARABIC_LETTERS = re.compile(r"[\u0621-\u064A]")
def _has_letter(word: str) -> bool:
    """هل في الكلمة حرف؟ النقاط والشرطات والأرقام وحدها ليست كلمة تُقاس ثقتها.

    النقاط التي تقود إلى رقم صفحة في النماذج كانت تُسقط ثقة الصفحة السليمة، فتُحسب
    الثقة على ما فيه حرف فقط. الأرقام وحدها ليست حروفًا، فسطر أرقام لا يُعدّ كلمة.
    """
    return any(ch.isalpha() for ch in (word or ""))
_PRIVATE_OR_REPLACEMENT = re.compile(r"[\uE000-\uF8FF\uFFFD\x00]")
_PDF_CONTROL_CHARS = re.compile(r"[\x01-\x08\x0B\x0C\x0E-\x1F]")
PDF_MAX_PAGES = int(os.environ.get("JIAS_PDF_MAX_PAGES", "3000"))
PDF_MAX_OCR_PAGES = int(os.environ.get("JIAS_PDF_MAX_OCR_PAGES", "3000"))

_AR_FWD_WORDS = {"على", "إلى", "التي", "الذي", "هذا", "هذه", "ذلك", "بعد", "كان", "وقد", "الى", "عن", "مع", "قد", "تم", "لم", "أو", "في", "من", "أن", "إن"}
_AR_REV_WORDS = {w[::-1] for w in _AR_FWD_WORDS}

def _ocr_page_best_effort(page) -> tuple[str, dict]:
    """Try a readable local render first, then a sharper/higher-DPI retry if needed."""
    attempts = []
    max_ocr_pixels = 18_000_000
    page_area = max(1.0, float(page.rect.width * page.rect.height))
    # أرقام الطبقة تُجمع مرة واحدة للصفحة: لا تتغير بتغير محاولة القراءة
    layer = _layer_number_context(page)
    page_width_pt = float(page.rect.width or 0) or None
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
            recognized, confidence = _ocr_image_with_confidence(image_bytes, layer=layer,
                                                                page_width_pt=page_width_pt)
            confidence["_scale"] = scale
            # مقاس الصورة التي قُرئت فعلًا: شاشة المراجعة ترسم مستطيلات الخانات
            # فوق صورة أخرى، فبلا هذا المقاس لا تعرف كيف تُحاذيها
            confidence["_image_size"] = [int(pix.width), int(pix.height)]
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
        # صفوف الجدول جزء من النتيجة: محاولة تُسقط صفوفًا ليست أفضل لمجرد أن ثقتها أعلى
        rows = int(metrics.get("table_rows", 0) or 0)
        return (float(metrics.get("mean_confidence", 0) or 0) * 0.6
                + float(metrics.get("confident_word_ratio", 0) or 0) * 35
                + min(int(metrics.get("word_count", 0) or 0), 100) * 0.05
                + min(rows, 40) * 0.8
                + (0.01 if text.strip() else 0))
    best = max(attempts, key=score)
    # القراءة الثانية للأرقام تُجرى بعد بناء النص؛ تحتاج طبقة الصفحة نفسها لتُبقي
    # رقم الطبقة ولا تستبدله بقراءة شكل خاطئة
    best[1]["_layer_context"] = layer
    return best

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
    incomplete_pages = []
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
                layer_context = confidence.pop("_layer_context", None)
                layer_lookup = None
                if layer_context and digit_scale:
                    def layer_lookup(box_px, _layer=layer_context, _scale=float(digit_scale)):
                        x, y, w, h = box_px
                        box_pt = {"x0": x / _scale, "y0": y / _scale,
                                  "x1": (x + w) / _scale, "y1": (y + h) / _scale}
                        return _layer_number_at(_layer, 1.0, box_pt)
                if confidence.get("table_detected"):
                    table_pages.append(page_no)
                ocr_confidence[page_no] = confidence
                if confidence.get("maybe_incomplete"):
                    incomplete_pages.append(page_no)
                try:
                    recognized, page_numeric = numeric_audit.second_pass_page(
                        page, page_no, recognized, digit_boxes, digit_scale,
                        layer_lookup=layer_lookup)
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
        # العلامة صارت موضعًا لا محرفًا: تُقرأ من البلوك، ويبقى العدّ من النص
        # احتياطًا لسجلات قديمة كُتبت فيها العلامة محرفًا
        _marks = int((ocr_confidence.get(page_no) or {}).get("table_marked_cells") or 0) \
            or _count_table_marks(page_text)
        if _marks:
            marked_cells[page_no] = _marks
        parts.append(f"[صفحة {page_no}]\n{page_text}")
    return _normalize_ocr_arabic("\n".join(parts)), {
        "total_pages": len(doc), "ocr_pages": ocr_pages,
        "unreadable_pages": unreadable_pages,
        "blank_pages": blank_pages,
        "ocr_pages_without_arabic": ocr_pages_without_arabic,
        "low_confidence_ocr_pages": low_confidence_ocr_pages,
        "incomplete_pages": incomplete_pages,
        "ocr_confidence": ocr_confidence,
        "table_pages": table_pages,
        "numeric_items": numeric_items,
        "marked_cells": marked_cells,
    }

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
