# -*- coding: utf-8 -*-
"""استخراج مادة بعينها من نص مرجع: نصّها، ورقم صفحتها إن كان النص يحمل علامات صفحات.

يُستخدم حين يسأل المستخدم عن «المادة 16»: يُرجع نص المادة نفسها لا أقرب مقطع شبهها.
"""
import re

_PAGE_RE = re.compile(r"\[صفحة\s*(\d+)\]")
_NEXT_HEAD_RE = re.compile(
    r"(?:^|\n)\s*(?:المادة|مادة)\s*(?:رقم\s*)?[\(\[]?\s*\d{1,4}\s*[\)\]]?\s*[:：]")


def _heading_re(number):
    # «المادة 16»، «مادة (16)»، «مادة رقم 16»؛ ولا تُطابق 160.
    return re.compile(
        r"(?:المادة|مادة|الماد[ةه]|ماد[ةه])\s*(?:رقم\s*)?[\(\[]?\s*"
        + re.escape(str(number)) + r"\s*[\)\]]?(?!\d)")


def _page_before(text: str, position: int):
    page = None
    for match in _PAGE_RE.finditer(text, 0, position):
        page = match.group(1)
    return page


def find_article(content, number, max_chars: int = 2000):
    """يعيد {"text":..., "page":..., "label":...} أو None."""
    text = str(content or "")
    if not text.strip():
        return None
    match = _heading_re(number).search(text)
    if not match:
        return None
    start = match.start()
    following = _NEXT_HEAD_RE.search(text, match.end())
    end = min(len(text), match.end() + max_chars)
    if following and following.start() > match.end():
        end = min(end, following.start())
    body = text[start:end].strip()
    if len(body) < 20:
        return None
    return {"text": body, "page": _page_before(text, start), "label": f"المادة {number}"}
