# -*- coding: utf-8 -*-
"""يبني table_digit_templates.json: أشكال الأرقام العربية والهندية مضغوطة كصور صغيرة.

يُشغَّل مرة واحدة على جهاز التطوير. التطبيق لا يرسم خطوطًا ولا يحتاج خطوطًا: يقرأ
الأشكال الجاهزة من الملف. الرموز ٠-٩ و 0-9 من ثلاثة خطوط مختلفة حتى لا يتعلم القارئ
شكل خط واحد.
"""
import base64
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

GRID = 24
FONTS = [
    ("Noto Kufi Arabic", "/usr/share/fonts/truetype/noto/NotoKufiArabic-Regular.ttf"),
    ("Noto Naskh Arabic Bold", "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf"),
    ("Liberation Serif Bold", "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"),
]
SIZES = (40, 64)
AR = "٠١٢٣٤٥٦٧٨٩"
PCT = "٪%"
EN = "0123456789"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "table_digit_templates.json")


def pack(ink):
    rows = np.where(ink.any(axis=1))[0]
    cols = np.where(ink.any(axis=0))[0]
    if len(rows) == 0 or len(cols) == 0:
        return None
    c = ink[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    img = Image.fromarray((~c * 255).astype(np.uint8)).resize((GRID, GRID), Image.BILINEAR)
    bits = (np.array(img) < 128).astype(np.uint8)
    packed = np.packbits(bits.reshape(-1))
    return base64.b64encode(packed.tobytes()).decode("ascii")


def main():
    out = []
    for name, path in FONTS:
        for size in SIZES:
            try:
                font = ImageFont.truetype(path, size)
            except Exception:
                continue
            for script, chars in (("arabic", AR), ("ascii", EN), ("percent", PCT)):
                for ch in chars:
                    im = Image.new("L", (size * 2, size * 2), 255)
                    ImageDraw.Draw(im).text((size // 2, size // 3), ch, font=font, fill=0)
                    data = pack(np.array(im) < 160)
                    if data:
                        out.append({"char": ch, "script": script, "font": name, "size": size, "bits": data})
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"grid": GRID, "templates": out}, f, ensure_ascii=False)
    print("wrote", OUT, len(out), "templates,", os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
