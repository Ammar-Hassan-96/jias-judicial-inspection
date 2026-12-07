# -*- coding: utf-8 -*-
"""office_text.py — read Excel and PowerPoint without new dependencies.

XLSX and PPTX are zip archives of XML. Reading them with the standard library keeps the
offline installer small, and keeps the structure that matters: a sheet comes out as a
table with its rows and columns, not as a line of cells glued together.
"""
import io
import re
import zipfile
import xml.etree.ElementTree as ET

NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NS_PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"
NS_DRAW = "{http://schemas.openxmlformats.org/drawingml/2006/main}"

_AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"
_FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_TO_ASCII = {**{c: str(i) for i, c in enumerate(_AR_DIGITS)},
             **{c: str(i) for i, c in enumerate(_FA_DIGITS)}}


def _ascii_digits(text):
    """الأرقام العربية الهندية تُوحَّد إلى ASCII: المراجع والتدقيق يبحثان بالأرقام اللاتينية."""
    return "".join(_TO_ASCII.get(c, c) for c in (text or ""))


def _column_index(ref):
    """'C12' -> 2 (zero-based column)."""
    letters = re.match(r"([A-Z]+)", ref or "")
    if not letters:
        return None
    index = 0
    for ch in letters.group(1):
        index = index * 26 + (ord(ch) - 64)
    return index - 1


def _shared_strings(archive):
    try:
        root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    except KeyError:
        return []
    values = []
    for item in root.findall(NS_MAIN + "si"):
        values.append("".join(node.text or "" for node in item.iter(NS_MAIN + "t")))
    return values


def _sheet_names(archive):
    """Sheet name and its file inside the archive, in workbook order."""
    try:
        book = ET.fromstring(archive.read("xl/workbook.xml"))
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    except KeyError:
        return []
    targets = {}
    for rel in rels.findall(NS_PKG + "Relationship"):
        target = rel.get("Target") or ""
        targets[rel.get("Id")] = target.lstrip("/").replace("xl/", "", 1) if target.startswith("/xl/") else target
    names = []
    for sheet in book.iter(NS_MAIN + "sheet"):
        rel_id = sheet.get(NS_REL + "id")
        target = targets.get(rel_id, "")
        if not target:
            continue
        path = target if target.startswith("xl/") else "xl/" + target
        names.append((sheet.get("name") or "ورقة", path.replace("xl//", "xl/")))
    return names


def xlsx_text(file_bytes):
    """Every sheet as a markdown table, sheet by sheet."""
    with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
        shared = _shared_strings(archive)
        parts = []
        for name, path in _sheet_names(archive):
            try:
                root = ET.fromstring(archive.read(path))
            except KeyError:
                continue
            rows = []
            for row in root.iter(NS_MAIN + "row"):
                cells = {}
                for cell in row.findall(NS_MAIN + "c"):
                    index = _column_index(cell.get("r"))
                    if index is None:
                        continue
                    kind = cell.get("t")
                    if kind == "s":
                        value = cell.find(NS_MAIN + "v")
                        try:
                            text = shared[int(value.text)]
                        except (AttributeError, TypeError, ValueError, IndexError):
                            text = ""
                    elif kind == "inlineStr":
                        text = "".join(node.text or "" for node in cell.iter(NS_MAIN + "t"))
                    else:
                        value = cell.find(NS_MAIN + "v")
                        text = (value.text or "") if value is not None else ""
                    if text.strip():
                        cells[index] = text.strip()
                if cells:
                    width = max(cells) + 1
                    rows.append([cells.get(i, "") for i in range(width)])
            if not rows:
                continue
            parts.append("### " + name)
            width = max(len(r) for r in rows)
            for i, row in enumerate(rows):
                padded = row + [""] * (width - len(row))
                parts.append("| " + " | ".join(padded) + " |")
                if i == 0:
                    parts.append("|" + "|".join([" --- "] * width) + "|")
        return _ascii_digits("\n".join(parts))


def pptx_text(file_bytes):
    """Slide text in slide order, one block per slide."""
    with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
        names = [n for n in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        names.sort(key=lambda n: int(re.search(r"(\d+)", n).group(1)))
        parts = []
        for number, name in enumerate(names, 1):
            root = ET.fromstring(archive.read(name))
            paragraphs = []
            for para in root.iter(NS_DRAW + "p"):
                text = "".join(node.text or "" for node in para.iter(NS_DRAW + "t"))
                if text.strip():
                    paragraphs.append(text.strip())
            if paragraphs:
                parts.append("### شريحة %d" % number)
                parts.extend(paragraphs)
        return _ascii_digits("\n".join(parts))


def office_text(file_bytes, filename):
    """Dispatch by extension; returns '' when the format is not handled here."""
    ext = (filename or "").lower().rsplit(".", 1)[-1]
    if ext in ("xlsx", "xlsm"):
        return xlsx_text(file_bytes)
    if ext == "pptx":
        return pptx_text(file_bytes)
    return ""
