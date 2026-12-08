# -*- coding: utf-8 -*-
"""ocr_layout.py — structure-aware OCR for JIAS.

Turns OCR word boxes into a page the reviewer can read: tables as tables, columns in
reading order (right to left), no wall of text.

Dependencies: numpy and Pillow only. The image analysis here is projection profiles and
run lengths over a binary image, which numpy does directly; no OpenCV in the installer.

Public API:
    to_gray(image)                      -> uint8 2-D array
    page_quality(gray)                  -> {"contrast", "gradient", "ink", "skew"}
    choose_preprocess(quality)          -> "bin" | "none"
    preprocess_page(gray, mode)         -> uint8 array
    table_grid(gray)                    -> (xs, ys) or (None, None)
    gutter_split(gray)                  -> [(x0, x1), ...]
    build_blocks(gray, boxes)           -> [{"type": "table"|"text", ...}]
    render_markdown(blocks) / render_html(blocks)
"""
import numpy as np
from PIL import Image

STRUCTURE_WIDTH = 1200


def to_gray(image):
    """PIL image or array in, uint8 2-D array out."""
    if isinstance(image, Image.Image):
        return np.array(image.convert("L"))
    arr = np.asarray(image)
    if arr.ndim == 3:
        arr = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    return arr.astype(np.uint8)


def _downscale(gray, target_width=STRUCTURE_WIDTH):
    h, w = gray.shape
    if w <= target_width:
        return gray, 1.0
    scale = target_width / float(w)
    img = Image.fromarray(gray).resize((target_width, max(1, int(h * scale))), Image.BILINEAR)
    return np.array(img), scale


def otsu_threshold(gray):
    hist = np.bincount(gray.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    if total == 0:
        return 128
    omega = np.cumsum(hist) / total
    mu = np.cumsum(hist * np.arange(256)) / total
    mu_t = mu[-1]
    denom = omega * (1.0 - omega)
    denom[denom == 0] = 1e-9
    sigma = (mu_t * omega - mu) ** 2 / denom
    return int(np.argmax(sigma))


def binarise(gray):
    """True where the page carries ink."""
    return gray <= otsu_threshold(gray)


def _runs(mask_row, min_len):
    """Start/end indices of runs of True at least min_len long, in one 1-D array."""
    if not mask_row.any():
        return []
    padded = np.concatenate(([False], mask_row, [False]))
    edges = np.flatnonzero(padded[1:] != padded[:-1])
    starts, ends = edges[0::2], edges[1::2]
    keep = (ends - starts) >= min_len
    return list(zip(starts[keep], ends[keep]))


def _line_mask(ink, min_len, axis):
    """Pixels belonging to long straight runs along one axis (0 = rows, 1 = columns)."""
    out = np.zeros_like(ink, dtype=bool)
    if axis == 0:
        for y in range(ink.shape[0]):
            for start, end in _runs(ink[y], min_len):
                out[y, start:end] = True
    else:
        t = ink.T
        for x in range(t.shape[0]):
            for start, end in _runs(t[x], min_len):
                out[start:end, x] = True
    return out


def _cluster_positions(profile, min_gap=3, threshold=0.5):
    """Group consecutive positions whose profile value clears the threshold."""
    idx = np.flatnonzero(profile >= threshold)
    if idx.size == 0:
        return []
    groups, current = [], [idx[0]]
    for value in idx[1:]:
        if value - current[-1] <= min_gap:
            current.append(value)
        else:
            groups.append(current)
            current = [value]
    groups.append(current)
    return [int(np.mean(g)) for g in groups]


def illumination_gradient(gray):
    """Left-vs-right brightness gap: the signature of an uneven photocopy or a phone photo."""
    gray = to_gray(gray)
    w = gray.shape[1]
    left = float(np.median(gray[:, :max(1, w // 4)]))
    right = float(np.median(gray[:, -max(1, w // 4):]))
    return round(abs(left - right) / 255.0, 3)


def estimate_skew(gray, angles=np.arange(-4.0, 4.01, 0.5)):
    """Skew by projection variance: the angle whose row profile is sharpest is the baseline."""
    small, _ = _downscale(to_gray(gray), 700)
    ink = (binarise(small) * 255).astype(np.uint8)
    best_angle, best_score = 0.0, -1.0
    for angle in angles:
        rotated = np.array(Image.fromarray(ink).rotate(float(angle), resample=Image.BILINEAR, fillcolor=0))
        profile = rotated.sum(axis=1).astype(np.float64)
        score = float(np.var(np.diff(profile)))
        if score > best_score:
            best_angle, best_score = float(angle), score
    return round(best_angle, 2)


def page_quality(gray):
    """Measured page statistics used to pick preprocessing, not guessed from file names."""
    gray = to_gray(gray)
    small, _ = _downscale(gray, 600)
    low, high = np.percentile(small, 2), np.percentile(small, 98)
    return {"contrast": round(float((high - low) / 255.0), 3),
            "ink": round(float((small < 128).mean()), 3),
            "gradient": illumination_gradient(gray),
            "skew": estimate_skew(gray)}


def choose_preprocess(quality):
    """Measured on the benchmark, not guessed.

    Binarise only pages with uneven light or faded ink: on a photocopy that is the
    difference between 40% and 8% character error. Everywhere else the raw page wins,
    and on a noisy page binarising is catastrophic, so the router leaves it alone.
    """
    if quality.get("gradient", 0) > 0.12 or quality.get("contrast", 1) < 0.45:
        return "bin"
    return "none"


def _median3(gray):
    """3x3 median by shifting, cheaper than a full sort at these sizes."""
    padded = np.pad(gray, 1, mode="edge")
    stack = np.stack([padded[dy:dy + gray.shape[0], dx:dx + gray.shape[1]]
                      for dy in range(3) for dx in range(3)])
    return np.median(stack, axis=0).astype(np.uint8)


def preprocess_page(gray, mode="bin", deskew=True):
    """Return a page prepared for the engine, using numpy and Pillow only."""
    gray = to_gray(gray)
    if mode == "bin":
        low, high = np.percentile(gray, 2), np.percentile(gray, 98)
        if high - low < 5:
            high = min(255, low + 5)
        stretched = np.clip((gray.astype(np.float32) - low) * (255.0 / (high - low)), 0, 255).astype(np.uint8)
        out = np.where(stretched <= otsu_threshold(stretched), 0, 255).astype(np.uint8)
    else:
        out = _median3(gray)
    if deskew:
        angle = estimate_skew(out)
        if abs(angle) >= 0.5:
            out = np.array(Image.fromarray(out).rotate(angle, resample=Image.BICUBIC, fillcolor=255))
    return out


def ruling_lines(gray, min_len_frac=0.25):
    """Masks of the long horizontal and vertical rulings of a table, plus the scale used."""
    small, scale = _downscale(to_gray(gray))
    ink = binarise(small)
    h, w = ink.shape
    horizontal = _line_mask(ink, max(20, int(w * min_len_frac)), axis=0)
    vertical = _line_mask(ink, max(20, int(h * min_len_frac * 0.25)), axis=1)
    return horizontal, vertical, scale


def _line_groups(ys, max_gap, min_lines=3):
    """Split horizontal-rule positions into groups of consecutive, closely spaced rules."""
    if not ys:
        return []
    groups = [[ys[0]]]
    for y in ys[1:]:
        if y - groups[-1][-1] <= max_gap:
            groups[-1].append(y)
        else:
            groups.append([y])
    return [g for g in groups if len(g) >= min_lines]


def table_grid(gray):
    """Grid coordinates of a ruled table, or (None, None). xs and ys ascending."""
    small, scale = _downscale(to_gray(gray))
    ink = binarise(small)
    h, w = ink.shape
    horizontal = _line_mask(ink, max(20, int(w * 0.25)), axis=0)
    ys = _cluster_positions(horizontal.sum(axis=1) / float(max(1, w)), threshold=0.30)
    if len(ys) < 3:
        return None, None
    # A page holds several sets of horizontal rules: footnote separators, header rules.
    # Only a group of closely spaced rules bounds a table, and the vertical rules are
    # measured inside that band - normalising them by page height is what made real
    # scanned tables come back with rows and no columns. Row heights differ from page to
    # page, so the grouping distance is widened until a group also shows vertical rules.
    best = None
    for frac in (0.05, 0.10, 0.16, 0.25):
        for group in _line_groups(ys, max(20, int(h * frac))):
            top, bottom = max(0, group[0] - 2), min(h, group[-1] + 3)
            band = ink[top:bottom]
            band_h = max(1, band.shape[0])
            # الأعمدة تُقاس بتغطية العمود للحبر، لا بطول خط متصل: في مسح حقيقي تنكسر
            # خطوط الأعمدة عند كل خط صف، فلا يبقى متصلًا إلا الإطار الخارجي، فتخرج
            # الطاولة ثلاثة أعمدة وهمية بعرض الصفحة وكل نصها في خلية واحدة.
            cover = band.mean(axis=0)
            xs = _cluster_positions(cover, threshold=0.5)
            if len(xs) >= 2 and (best is None or len(group) > len(best[1])):
                best = (xs, group)
        if best is not None:
            break
    if best is None:
        return None, None
    xs, group = best
    xs = [int(round(x / scale)) for x in xs]
    ys = [int(round(y / scale)) for y in group]
    if len(xs) >= 4:
        # الإطار المزدوج يرسم خطين متقاربين؛ ليسا عمودًا فارغًا في الطاولة
        min_col = max(8, int((xs[-1] - xs[0]) * 0.04))
        trimmed = [xs[0]]
        for x in xs[1:]:
            if x - trimmed[-1] >= min_col:
                trimmed.append(x)
            else:
                trimmed[-1] = x          # يُبقى الخط الداخلي من الزوج
        xs = trimmed
    return xs, ys


def grid_explains_page(boxes, xs, ys, min_cover=0.5):
    """هل هذه الشبكة جدولٌ فعلًا، أم إطار زخرفي يشبه الجدول؟

    حدود الصفحة والزخارف تُنتج خطوطًا طويلة متقاطعة، فيقرأها كاشف الجدول شبكةً، ثم
    يُبنى منها «جدول» لا علاقة له بالصفحة: خانتان أو ثلاث بخانتين من الحروف، وبقية
    كلمات الصفحة خارجها. الطاولة الحقيقية تُفسّر الصفحة: ثلاث دور فأكثر، وقلب كلماتها
    داخل الشبكة. الشبكة التي لا تُفسّر الصفحة تُرفض، فتُقرأ الصفحة نصًا كما هي.
    """
    if not boxes or not xs or not ys:
        return False
    if len(ys) < 4 or len(xs) < 3:
        return False
    x0, x1, y0, y1 = xs[0], xs[-1], ys[0], ys[-1]
    inside = 0
    for box in boxes:
        cx = (box["x0"] + box["x1"]) / 2.0
        cy = (box["y0"] + box["y1"]) / 2.0
        if x0 <= cx <= x1 and y0 <= cy <= y1:
            inside += 1
    return inside >= min_cover * len(boxes)


def gutter_split(gray, min_frac=0.06):
    """Wide vertical whitespace bands that separate columns."""
    small, scale = _downscale(to_gray(gray))
    ink = binarise(small)
    h, w = ink.shape
    blank = (ink.sum(axis=0) / float(max(1, h))) < 0.004
    bands, start = [], None
    for x in range(w):
        if blank[x] and start is None:
            start = x
        elif not blank[x] and start is not None:
            if (x - start) >= max(6, int(w * min_frac * 0.25)):
                bands.append((start, x))
            start = None
    if start is not None and (w - start) >= 6:
        bands.append((start, w))
    inner = [(a, b) for a, b in bands if a > w * 0.2 and b < w * 0.8]
    return [(int(a / scale), int(b / scale)) for a, b in inner]


def rows_from_boxes(boxes, y_tol_frac=0.55):
    """Cluster word boxes into text lines by vertical overlap."""
    if not boxes:
        return []
    ordered = sorted(boxes, key=lambda b: (b["y0"] + b["y1"]) / 2)
    lines, current, current_mid = [], [], None
    for box in ordered:
        mid = (box["y0"] + box["y1"]) / 2
        height = max(1.0, box["y1"] - box["y0"])
        if current_mid is None or abs(mid - current_mid) <= height * y_tol_frac:
            current.append(box)
            current_mid = float(np.mean([(c["y0"] + c["y1"]) / 2 for c in current]))
        else:
            lines.append(current)
            current = [box]
            current_mid = mid
    if current:
        lines.append(current)
    return lines


def order_rtl(line_boxes):
    """Words inside one visual line, right to left."""
    return sorted(line_boxes, key=lambda b: -b["x0"])


def reading_order(boxes, gutters=None):
    """Group boxes into columns, rightmost first, then lines top-down."""
    if not boxes:
        return []
    if gutters:
        columns = {}
        for box in boxes:
            cx = (box["x0"] + box["x1"]) / 2
            index = 0
            for left_edge, right_edge in gutters:
                if cx < left_edge:
                    index += 1
            columns.setdefault(index, []).append(box)
        ordered = []
        for index in sorted(columns):
            for line in rows_from_boxes(columns[index]):
                ordered.append(order_rtl(line))
        return ordered
    return [order_rtl(line) for line in rows_from_boxes(boxes)]


def table_from_boxes(boxes, xs, ys):
    """Assign words to grid cells; returns rows of cell strings in RTL column order."""
    xs_sorted = sorted(xs)          # ascending left->right
    ys_sorted = sorted(ys)          # ascending top->bottom
    ncols, nrows = len(xs_sorted) - 1, len(ys_sorted) - 1
    cells = [[[] for _ in range(ncols)] for _ in range(nrows)]
    for b in boxes:
        cx, cy = (b["x0"] + b["x1"]) / 2, (b["y0"] + b["y1"]) / 2
        ci = ri = None
        for i in range(ncols):
            if xs_sorted[i] <= cx <= xs_sorted[i + 1]: ci = i; break
        for j in range(nrows):
            if ys_sorted[j] <= cy <= ys_sorted[j + 1]: ri = j; break
        if ci is not None and ri is not None:
            cells[ri][ci].append(b)
    out = []
    for row in cells:
        texts = []
        for c in reversed(row):      # RTL: rightmost cell first
            words = order_rtl(c)
            texts.append(" ".join(w["text"] for w in words).strip())
        out.append(texts)
    return out


def to_markdown(rows):
    if not rows: return ""
    width = max(len(r) for r in rows)
    lines = []
    for i, r in enumerate(rows):
        cells = [c.replace("|", "/") for c in r] + [""] * (width - len(r))
        lines.append("| " + " | ".join(cells) + " |")
        if i == 0:
            lines.append("|" + "|".join([" --- "] * width) + "|")
    return "\n".join(lines)


def to_html(rows):
    if not rows: return ""
    out = ["<table dir=\"rtl\">"]
    for i, r in enumerate(rows):
        tag = "th" if i == 0 else "td"
        out.append("<tr>" + "".join("<%s>%s</%s>" % (tag, c, tag) for c in r) + "</tr>")
    out.append("</table>")
    return "\n".join(out)


def column_edges_from_boxes(boxes, tol_frac=0.03, page_w=None):
    """Cluster left/right edges of word boxes into column boundaries (for tables without ruling lines)."""
    if not boxes: return []
    page_w = page_w or max(b["x1"] for b in boxes)
    tol = max(12, int(page_w * tol_frac))
    xs = sorted(b["x0"] for b in boxes)
    clusters, cur = [], [xs[0]]
    for x in xs[1:]:
        if x - cur[-1] <= tol: cur.append(x)
        else: clusters.append(cur); cur = [x]
    clusters.append(cur)
    # keep clusters that hold at least two words (a real column start, not a one-off)
    edges = [int(np.median(c)) for c in clusters if len(c) >= 2]
    return sorted(set(edges))


def table_nogrid(boxes, page_w):
    """Rebuild rows/columns from box geometry when the table has no ruling lines."""
    lines = rows_from_boxes(boxes)
    if not lines: return []
    # column boundaries from the most common right edges across lines
    starts = column_edges_from_boxes(boxes, page_w=page_w)
    if len(starts) < 2: return [[" ".join(w["text"] for w in order_rtl(l))] for l in lines]
    bounds = [0] + starts[1:] + [page_w + 1]
    rows = []
    for ln in lines:
        cells = [[] for _ in range(len(bounds) - 1)]
        for b in ln:
            cx = (b["x0"] + b["x1"]) / 2
            ci = 0
            for i in range(len(bounds) - 1):
                if bounds[i] <= cx < bounds[i + 1]: ci = i; break
            cells[ci].append(b)
        rows.append([" ".join(w["text"] for w in order_rtl(c)).strip() for c in reversed(cells)])
    return rows


def _snap_box_to_rules(gray, box, max_frac=0.30):
    """يضيّق مستطيل خانة طرفية إلى ما بين قاعدتها والحد الداخلي للجدول.

    الجدول محاط بإطار مزدوج، فحدّه الخارجي يبعد عن قاعدة العمود الطرفي عشرات
    البكسلات؛ بلا هذا القصّ يرسم العرض مستطيلًا في الهامش الأبيض خارج الجدول
    فيقرأه المراجع إشارة إلى لا شيء. يُؤخذ أبعد خط حبر ممتد داخل النافذة، لا
    أقربها، لأن أقربها هو الإطار نفسه.
    """
    x0, y0, x1, y1 = [int(v) for v in box]
    if x1 - x0 < 16 or y1 - y0 < 8:
        return box
    band = gray[y0:y1, :] < 160
    if band.size == 0:
        return box
    frac = band.mean(axis=0)
    limit = max(8, int((x1 - x0) * max_frac))
    left_rule = None
    for x in range(x0, min(x1, x0 + limit)):
        if frac[x] > 0.6:
            left_rule = x            # أبعد خط إلى الداخل، لا أقربه
    right_rule = None
    for x in range(max(x0, x1 - limit), x1):
        if frac[x] > 0.6:
            right_rule = x if right_rule is None else right_rule
    new_x0 = (left_rule + 1) if left_rule is not None else x0
    new_x1 = right_rule if right_rule is not None else x1
    if new_x1 - new_x0 < 12:
        return box
    return [new_x0, y0, new_x1, y1]

def build_blocks(gray, boxes, refine=None, cell_reader=None):
    """Blocks of a page. refine(gray, rows, xs, ys) is an optional second reading of the
    table's numeric cells; the table is still built when it fails or returns nothing.

    cell_reader(row, column, box, text) -> (new_text, source) runs after refine, on the
    cell rectangle in image pixels, so a number can be replaced by one read from the
    page's own text layer at the same place without moving it to another cell."""
    xs, ys = table_grid(gray)
    blocks = []
    if xs and not grid_explains_page(boxes, xs, ys):
        xs, ys = None, None          # إطار أو زخرفة: الصفحة نص، لا طاولة
    if xs:
        rows = table_from_boxes(boxes, xs, ys)
        # صف بلا كلمة واحدة ليس صفًا في الطاولة: بقاؤه يزيح كل رقم عن موضوعه، فيُقرأ
        # رقم صفحة صفٍّ بجانب موضوع الصف الذي قبله. يُدمج في الصف التالي بحدوده.
        if len(rows) > 1:
            keep = [i for i, r in enumerate(rows) if any((c or "").strip() for c in r)]
            if keep and len(keep) < len(rows):
                rows = [rows[i] for i in keep]
                ys = [ys[i] for i in keep] + [ys[-1]]
        if rows and refine is not None:
            try:
                rows = refine(gray, rows, xs, ys) or rows
            except Exception:
                pass
        sources = []
        if rows and cell_reader is not None:
            ncols = len(xs) - 1
            for ri in range(len(rows)):
                if ri + 1 >= len(ys):
                    break
                for ci in range(len(rows[ri])):
                    gcol = ncols - 1 - ci        # القراءة عربية: العمود الأول يمينًا
                    if gcol < 0 or gcol + 1 >= len(xs):
                        continue
                    box = [int(xs[gcol]), int(ys[ri]), int(xs[gcol + 1]), int(ys[ri + 1])]
                    try:
                        new_text, source = cell_reader(ri, ci, box, rows[ri][ci])
                    except Exception:
                        continue
                    if new_text is not None and new_text != rows[ri][ci]:
                        rows[ri][ci] = new_text
                    if source:
                        sources.append([ri, ci, source])
        if rows:
            block = {"type": "table", "rows": rows}
            if sources:
                block["cell_sources"] = sources
            marked = list(getattr(rows, "marked", ()) or ())
            if marked:
                block["marked"] = [list(m) for m in marked]
                # مستطيل الخلية ببكسلات الصورة، ليرسمه العرض فوق الصفحة نفسها:
                # رقم الصف والعمود وحدهما يجعل المراجع يفتش عن الخانة بيده
                ncols = len(xs) - 1
                boxes = []
                for r, c in marked:
                    if r + 1 >= len(ys) or c >= ncols:
                        continue
                    gcol = ncols - 1 - c        # القراءة عربية: العمود الأول يمينًا
                    cell = [int(xs[gcol]), int(ys[r]), int(xs[gcol + 1]), int(ys[r + 1])]
                    if gcol in (0, ncols - 1):
                        # العمودان الطرفيان وحدهما يلمسان الإطار المزدوج
                        cell = _snap_box_to_rules(gray, cell)
                    boxes.append(cell)
                if boxes:
                    block["marked_boxes"] = boxes
            blocks.append(block)
            return blocks
    gutters = gutter_split(gray)
    lines = reading_order(boxes, gutters=gutters)
    blocks.append({"type": "text", "lines": [" ".join(b["text"] for b in ln) for ln in lines],
                   "columns": len(gutters) + 1})
    return blocks


def render_markdown(blocks):
    out = []
    for b in blocks:
        if b["type"] == "table":
            out.append(to_markdown(b["rows"]))
        else:
            out.append("\n".join(b["lines"]))
    return "\n\n".join(out)


def render_html(blocks):
    out = []
    for b in blocks:
        if b["type"] == "table":
            out.append(to_html(b["rows"]))
        else:
            out.append("<p>" + "<br>".join(b["lines"]) + "</p>")
    return "\n".join(out)
