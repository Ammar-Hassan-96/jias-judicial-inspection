"""Second-pass digit reader for JIAS (pure Pillow, free, offline).

Tesseract reads printed Arabic words well but often mis-reads Arabic-Indic digits
and dates. This module re-reads only the digit/date areas by cutting the image
into single glyphs and matching each one to digit shapes (digit_templates.json).
It is a SECOND OPINION, never proof: every number stays "needs human check"
until a person confirms it.
"""
import json, os
from PIL import Image

_HERE = os.path.dirname(os.path.abspath(__file__))
_TPL_PATH = os.path.join(_HERE, "digit_templates.json")
_GRID = 16
_TEMPLATES = None

AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"
FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_TO_WESTERN = {**{c: str(i) for i, c in enumerate(AR_DIGITS)}, **{c: str(i) for i, c in enumerate(FA_DIGITS)}}
_TO_WESTERN.update({"٫": ".", "٬": ",", "‏": "", "‎": ""})

def to_western(text: str) -> str:
    return "".join(_TO_WESTERN.get(c, c) for c in (text or ""))

def to_arabic_indic(text: str) -> str:
    return "".join(AR_DIGITS[int(c)] if c.isdigit() and c.isascii() else c for c in (text or ""))

def _load_templates():
    global _TEMPLATES
    if _TEMPLATES is None:
        try:
            with open(_TPL_PATH, encoding="utf-8") as f:
                _TEMPLATES = json.load(f)
        except Exception:
            _TEMPLATES = []
    return _TEMPLATES

def _otsu(pixels):
    hist = [0] * 256
    for p in pixels:
        hist[p] += 1
    total = len(pixels); sum_all = sum(i * h for i, h in enumerate(hist))
    best, thr, wb, sb = -1.0, 128, 0, 0
    for t in range(256):
        wb += hist[t]
        if not wb: continue
        wf = total - wb
        if not wf: break
        sb += t * hist[t]
        mb, mf = sb / wb, (sum_all - sb) / wf
        v = wb * wf * (mb - mf) ** 2
        if v > best: best, thr = v, t
    return thr

def binarize(img: Image.Image):
    g = img.convert("L")
    w, h = g.size
    px = list(g.getdata())
    thr = _otsu(px)
    return w, h, [1 if p <= thr else 0 for p in px]

def components(w, h, bits):
    seen = bytearray(w * h); comps = []
    for start in range(w * h):
        if not bits[start] or seen[start]: continue
        stack = [start]; seen[start] = 1
        x0 = y0 = 10**9; x1 = y1 = -1; pts = []
        while stack:
            i = stack.pop(); y, x = divmod(i, w); pts.append((x, y))
            x0 = min(x0, x); x1 = max(x1, x); y0 = min(y0, y); y1 = max(y1, y)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h:
                        j = ny * w + nx
                        if bits[j] and not seen[j]:
                            seen[j] = 1; stack.append(j)
        comps.append({"box": (x0, y0, x1 + 1, y1 + 1), "pts": pts, "area": len(pts)})
    return comps

def _glyph_vector(comp):
    x0, y0, x1, y1 = comp["box"]; gw, gh = x1 - x0, y1 - y0
    im = Image.new("L", (gw, gh), 0)
    im.putdata([0] * (gw * gh))
    px = im.load()
    for x, y in comp["pts"]: px[x - x0, y - y0] = 255
    s = im.resize((_GRID, _GRID), Image.BILINEAR)
    return [1 if v > 100 else 0 for v in s.getdata()], gw / max(1, gh)

def _classify(vec, aspect, rel_h, rel_cy):
    best = (1e9, "?"); second = (1e9, "?")
    for t in _load_templates():
        d = sum(a != b for a, b in zip(vec, t["bits"])) / (_GRID * _GRID)
        d += abs(aspect - t["aspect"]) * 0.25 + abs(rel_h - t["rel_h"]) * 0.8 + abs(rel_cy - t["rel_cy"]) * 0.5
        if d < best[0]:
            second = best; best = (d, t["ch"])
        elif d < second[0] and t["ch"] != best[1]:
            second = (d, t["ch"])
    return best, second

def read_digit_run(img: Image.Image, scale_to: int = 120) -> dict:
    """Read one line crop of digits/dates. Returns {"text","glyphs","min_margin"}."""
    if not _load_templates():
        return {"text": "", "glyphs": 0, "min_margin": 0.0}
    if img.height < scale_to:
        f = scale_to / img.height
        img = img.resize((max(1, int(img.width * f)), scale_to), Image.LANCZOS)
    w, h, bits = binarize(img)
    comps = [c for c in components(w, h, bits) if c["area"] >= max(6, h * h // 900)]
    if not comps: return {"text": "", "glyphs": 0, "min_margin": 0.0}
    tall = sorted(c["box"][3] - c["box"][1] for c in comps)
    line_h = max(tall[-1], 1)
    # the digit line height: the tallest "normal" glyph (slashes are taller than digits)
    digit_h = tall[int(len(tall) * 0.6)] if len(tall) > 2 else line_h
    base_y = max(c["box"][3] for c in comps if (c["box"][3] - c["box"][1]) >= digit_h * 0.7)
    top_y = min(c["box"][1] for c in comps if (c["box"][3] - c["box"][1]) >= digit_h * 0.7)
    ref_h = max(1, base_y - top_y)
    out, margins = [], []
    for c in sorted(comps, key=lambda c: -(c["box"][0] + c["box"][2])):  # right-to-left in the image
        x0, y0, x1, y1 = c["box"]
        vec, aspect = _glyph_vector(c)
        rel_h = (y1 - y0) / ref_h
        rel_cy = ((y0 + y1) / 2 - top_y) / ref_h
        (d, ch), (d2, _) = _classify(vec, aspect, rel_h, rel_cy)
        out.append(ch); margins.append(round(d2 - d, 3))
    # Image order was right-to-left, so reverse to get visual left-to-right.
    ordered = "".join(reversed(out))
    return {"text": ordered, "glyphs": len(out), "min_margin": min(margins) if margins else 0.0}
