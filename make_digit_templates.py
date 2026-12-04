"""Developer script: builds digit_templates.json from free fonts (run once)."""
import json, glob, sys
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, ".")
import digit_reader as dr
FONTS = [p for p in glob.glob("/usr/share/fonts/truetype/noto/*.ttf")
         if any(k in p for k in ("NotoNaskhArabic-", "NotoSansArabic-Regular", "NotoSansArabic-Medium", "NotoSansArabic-SemiBold", "NotoKufiArabic-Regular", "NotoKufiArabic-Medium", "NotoNaskhArabicUI-Regular"))]
FONTS += ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
CHARS = [(c, c) for c in dr.AR_DIGITS] + [(c, dr.AR_DIGITS[int(w)]) for c, w in zip(dr.FA_DIGITS, "0123456789") if c in "۴۵۶"]
CHARS += [(str(i), str(i)) for i in range(10)] + [("/", "/"), ("-", "-"), (".", "."), (":", ":"), (",", ",")]
tpls = []
for fp in FONTS:
    for size in (64,):
        font = ImageFont.truetype(fp, size)
        ref = None
        # reference digit height from the one-glyph digit
        def glyph(ch):
            im = Image.new("L", (size * 3, size * 3), 255); ImageDraw.Draw(im).text((size, size), ch, font=font, fill=0)
            w, h, bits = dr.binarize(im)
            comps = dr.components(w, h, bits)
            return comps
        r = glyph("١")
        if not r: continue
        c1 = max(r, key=lambda c: c["area"]); x0, y0, x1, y1 = c1["box"]
        ref_h = y1 - y0; top = y0
        for ch, val in CHARS:
            comps = glyph(ch)
            if not comps or len(comps) != 1 and ch not in ":": 
                if not comps: continue
            if ch == ":":
                comps = [dict(box=(min(c["box"][0] for c in comps), min(c["box"][1] for c in comps), max(c["box"][2] for c in comps), max(c["box"][3] for c in comps)), pts=[p for c in comps for p in c["pts"]], area=sum(c["area"] for c in comps))]
            c = max(comps, key=lambda c: c["area"])
            bx0, by0, bx1, by1 = c["box"]
            vec, aspect = dr._glyph_vector(c)
            tpls.append({"ch": val, "bits": vec, "aspect": round(aspect, 3),
                         "rel_h": round((by1 - by0) / ref_h, 3), "rel_cy": round(((by0 + by1) / 2 - top) / ref_h, 3)})
json.dump(tpls, open("digit_templates.json", "w"), ensure_ascii=False, separators=(",", ":"))
print(len(tpls), "templates from", len(FONTS), "fonts")
