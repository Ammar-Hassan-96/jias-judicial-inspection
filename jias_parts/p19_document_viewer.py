# -*- coding: utf-8 -*-
"""عارض المستند الأصلي: الملف المحفوظ نفسه يُعرض كما هو، أوفلاين وبلا أي خدمة خارجية.

PDF: كل صفحة تُرسم صورة بجودة القراءة، مع عدد الصفحات والتنقل.
Word (.docx): صفحة HTML منسّقة (عناوين، عريض، جداول، محاذاة، اتجاه يمين لليسار) من نفس الملف.
صور وسكانر: تُعرض كما هي.
لا شيء هنا يعدّل الملف أو يشتق نصًا: العرض فقط من البايتات المحفوظة.
"""
VIEWER_PDF_SCALE = max(1.0, min(float(os.environ.get("JIAS_VIEWER_PDF_SCALE", "2.0")), 3.0))
_VIEWER_KINDS = {".pdf": "pdf", ".docx": "word", ".doc": "word_legacy",
                 ".xlsx": "sheet", ".xlsm": "sheet", ".pptx": "slides", ".txt": "text",
                 ".png": "image", ".jpg": "image", ".jpeg": "image",
                 ".tif": "image", ".tiff": "image", ".bmp": "image", ".webp": "image"}


def _reference_source_row(ref_id: int):
    with closing(sqlite3.connect(DB_NAME)) as conn:
        row = conn.execute(
            "SELECT id, COALESCE(filename,''), COALESCE(mime_type,''), file_bytes "
            "FROM reference_sources WHERE reference_id=? ORDER BY id LIMIT 1", (ref_id,)).fetchone()
    if not row or not row[3]:
        raise HTTPException(status_code=404, detail="الملف الأصلي لهذا السجل غير محفوظ في المنظومة.")
    return row


def _viewer_kind(filename: str, mime: str) -> str:
    ext = os.path.splitext(str(filename or ""))[1].lower()
    kind = _VIEWER_KINDS.get(ext, "")
    if not kind:
        if str(mime or "").startswith("image/"):
            kind = "image"
        elif mime == "application/pdf":
            kind = "pdf"
    return kind or "other"


@app.get("/api/references/{ref_id}/document")
def reference_document_info(ref_id: int):
    """نوع المستند المحفوظ وحجمه وعدد صفحاته، حتى تعرف الواجهة كيف تعرضه."""
    source_id, filename, mime, payload = _reference_source_row(ref_id)
    kind = _viewer_kind(filename, mime)
    pages = 0
    note = ""
    if kind == "pdf":
        try:
            with fitz.open(stream=bytes(payload), filetype="pdf") as document:
                pages = int(document.page_count)
        except Exception as exc:
            note = f"تعذر فتح ملف PDF: {exc}"
    elif kind in ("sheet", "slides", "text"):
        pass
    elif kind == "word_legacy":
        note = "صيغة .doc القديمة لا تُعرض منسّقة. ارفع نسخة .docx أو PDF لنفس المستند."
    elif kind == "other":
        note = "هذه الصيغة لا تُعرض داخل البرنامج؛ يمكن تنزيل الملف الأصلي كما هو."
    return {"reference_id": ref_id, "source_id": source_id, "filename": filename, "mime": mime,
            "kind": kind, "pages": pages, "bytes": len(payload), "note": note}


@app.get("/api/references/{ref_id}/document/page/{page_no}")
def reference_document_page(ref_id: int, page_no: int):
    """صفحة PDF واحدة كصورة PNG بجودة القراءة."""
    _source_id, filename, mime, payload = _reference_source_row(ref_id)
    if _viewer_kind(filename, mime) != "pdf":
        raise HTTPException(status_code=415, detail="هذا السجل ليس ملف PDF.")
    try:
        with fitz.open(stream=bytes(payload), filetype="pdf") as document:
            if page_no < 1 or page_no > document.page_count:
                raise HTTPException(status_code=404, detail="رقم الصفحة خارج حدود الملف.")
            page = document.load_page(page_no - 1)
            pixmap = page.get_pixmap(matrix=fitz.Matrix(VIEWER_PDF_SCALE, VIEWER_PDF_SCALE), alpha=False)
            data = pixmap.tobytes("png")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"تعذر رسم الصفحة: {exc}") from exc
    return StreamingResponse(io.BytesIO(data), media_type="image/png",
                             headers={"Cache-Control": "no-store"})


@app.get("/api/references/{ref_id}/document/file")
def reference_document_file(ref_id: int):
    """الملف المحفوظ نفسه كما هو (للصور والتنزيل)، من البايتات المخزّنة."""
    _source_id, filename, mime, payload = _reference_source_row(ref_id)
    safe_name = os.path.basename(str(filename or "").replace("\\", "/")) or "document"
    disposition = "inline" if (str(mime or "").startswith("image/") or mime == "application/pdf") else "attachment"
    headers = {"Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(safe_name, safe='')}",
               "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    if os.path.splitext(safe_name)[1].lower() in (".tif", ".tiff"):
        # المتصفحات لا تعرض TIFF: تُحوَّل أول صفحة PNG للعرض فقط، والملف المحفوظ لا يتغير.
        try:
            from PIL import Image
            with Image.open(io.BytesIO(bytes(payload))) as img:
                img.load()
                if img.mode not in ("RGB", "RGBA", "L"):
                    img = img.convert("RGB")
                out = io.BytesIO()
                img.save(out, format="PNG")
            return StreamingResponse(io.BytesIO(out.getvalue()), media_type="image/png",
                                     headers={**headers, "Content-Disposition": "inline"})
        except Exception:
            pass
    return StreamingResponse(io.BytesIO(bytes(payload)),
                             media_type=mime or "application/octet-stream", headers=headers)


def _image_data_uri(raw: bytes, ext: str) -> str:
    """صورة من داخل المستند كـ data URI. EMF/WMF/TIFF لا تعرضها المتصفحات، فتُحوَّل PNG."""
    import base64
    ext = str(ext or "").lower().lstrip(".")
    direct = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
              "gif": "image/gif", "bmp": "image/bmp", "webp": "image/webp"}
    if ext in direct:
        return f"data:{direct[ext]};base64,{base64.b64encode(raw).decode()}"
    try:
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as img:
            img.load()
            if img.mode not in ("RGB", "RGBA", "L"):
                img = img.convert("RGB")
            if max(img.size) > 1600:
                img.thumbnail((1600, 1600))
            out = io.BytesIO()
            img.save(out, format="PNG")
        return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()
    except Exception:
        return ""


def _docx_html_from_xml(payload: bytes, stats: dict | None = None) -> str:
    """صفحة HTML منسّقة من XML المستند نفسه: فقرات وجداول وصناديق نص وعناصر تحكم، بالترتيب.

    لا نعتمد على d.paragraphs لأنها تُسقط ما هو داخل صناديق النص وعناصر التحكم، فيظهر المستند فاضي.
    """
    import base64
    import xml.etree.ElementTree as ET
    ns = _W_NS
    a_ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    r_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    v_ns = "{urn:schemas-microsoft-com:vml}"
    media_budget = [40 * 1024 * 1024]

    def esc(text: str) -> str:
        return (str(text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))

    def image_html(node) -> str:
        """الصور داخل المستند (صفحات ممسوحة أو أختام) تظهر كما هي بدل صفحة فاضية."""
        ids = [el.get(r_ns + "embed") or el.get(r_ns + "id") or el.get(v_ns + "id")
               for el in node.iter() if el.get(r_ns + "embed") or el.get(r_ns + "id") or el.get(v_ns + "id")]
        out = []
        for rid in [i for i in ids if i]:
            target = rels.get(rid)
            if not target:
                continue
            part = "word/" + str(target).lstrip("/").replace("word/", "", 1)
            try:
                raw = archive.read(part)
            except Exception:
                continue
            if not raw or len(raw) > 6 * 1024 * 1024 or media_budget[0] <= 0:
                continue
            media_budget[0] -= len(raw)
            ext = os.path.splitext(part)[1].lower().lstrip(".")
            if stats is not None:
                stats["images"] = stats.get("images", 0) + 1
            uri = _image_data_uri(raw, ext)
            if not uri:
                if stats is not None:
                    stats["unreadable"] = stats.get("unreadable", 0) + 1
                continue
            out.append(f'<img alt="صورة في المستند" src="{uri}" style="max-width:100%;height:auto">')
        return "".join(out)

    def run_html(run) -> str:
        props = run.find(ns + "rPr")
        bold = props is not None and props.find(ns + "b") is not None
        italic = props is not None and props.find(ns + "i") is not None
        under = props is not None and props.find(ns + "u") is not None
        pieces = []
        for node in run:
            if node.tag == ns + "t":
                pieces.append(esc(node.text or ""))
            elif node.tag == ns + "tab":
                pieces.append(" ")
            elif node.tag in (ns + "br", ns + "cr"):
                pieces.append("<br>")
            elif node.tag in (ns + "drawing", ns + "pict", ns + "object"):
                pieces.append(image_html(node))
        text = "".join(pieces)
        if not text.strip():
            for wrapper in run.iter():
                if wrapper.tag in (ns + "drawing", ns + "pict", ns + "object"):
                    text += image_html(wrapper)
            if not text.strip():
                return text
        if bold:
            text = f"<strong>{text}</strong>"
        if italic:
            text = f"<em>{text}</em>"
        if under:
            text = f"<u>{text}</u>"
        return text

    def para_html(paragraph) -> str:
        align = "right"
        level = ""
        props = paragraph.find(ns + "pPr")
        if props is not None:
            jc = props.find(ns + "jc")
            if jc is not None:
                align = {"both": "justify", "center": "center", "left": "left", "right": "right",
                         "start": "right", "end": "left"}.get(str(jc.get(ns + "val") or ""), "right")
            style = props.find(ns + "pStyle")
            if style is not None:
                name = str(style.get(ns + "val") or "").lower()
                if name.startswith("heading") or name.startswith("عنوان"):
                    digits = "".join(ch for ch in name if ch.isdigit()) or "1"
                    level = str(max(1, min(int(digits), 4)))
        inner = ""
        for child in paragraph:
            if child.tag == ns + "r":
                inner += run_html(child)
        boxes = []
        for box in paragraph.iter(ns + "txbxContent"):
            for sub in box.iter(ns + "p"):
                boxes.append(para_html(sub))
        if not inner.strip() and not boxes:
            return ""
        tag = f"h{level}" if level else "p"
        main = f'<{tag} style="text-align:{align}">{inner}</{tag}>' if inner.strip() else ""
        return main + "".join(boxes)

    def table_html(table) -> str:
        rows = []
        for row in table.findall(ns + "tr"):
            cells = []
            for cell in row.findall(ns + "tc"):
                parts = [para_html(p) for p in cell.findall(ns + "p")]
                parts += [table_html(t) for t in cell.findall(ns + "tbl")]
                cells.append("<td>" + "".join(p for p in parts if p) + "</td>")
            rows.append("<tr>" + "".join(cells) + "</tr>")
        return "<table>" + "".join(rows) + "</table>" if rows else ""

    def walk(container, out: list) -> None:
        """كل فقرة وجدول حيث كانا، مع النزول في أي غلاف (عنصر تحكم، customXml، إدراج، AlternateContent)."""
        for child in list(container):
            if child.tag == ns + "p":
                html = para_html(child)
                if html:
                    out.append(html)
            elif child.tag == ns + "tbl":
                html = table_html(child)
                if html:
                    out.append(html)
            else:
                walk(child, out)

    with zipfile.ZipFile(io.BytesIO(bytes(payload))) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
        rels = {}
        try:
            rel_root = ET.fromstring(archive.read("word/_rels/document.xml.rels"))
            for rel in rel_root:
                rid = rel.get("Id")
                if rid:
                    rels[rid] = rel.get("Target") or ""
        except Exception:
            rels = {}
        body = root.find(ns + "body")
        blocks = []
        if body is not None:
            walk(body, blocks)
        if not blocks:
            for member in sorted(n for n in archive.namelist()
                                 if re.match(r"word/(header|footer|footnotes|endnotes)\d*\.xml$", n)):
                try:
                    walk(ET.fromstring(archive.read(member)), blocks)
                except Exception:
                    continue
                if blocks:
                    break
    return "".join(blocks)


def _docx_plain_length(html: str) -> int:
    return len(re.sub(r"<[^>]+>", " ", str(html or "")).strip())


def _html_escape(text: str) -> str:
    return (str(text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _text_blocks_html(text: str) -> str:
    """النص كما هو، سطرًا سطرًا، حين يتعذر عرض التنسيق الأصلي."""
    out = []
    for line in str(text or "").splitlines():
        line = line.rstrip()
        out.append(f'<p style="text-align:right">{_html_escape(line)}</p>' if line.strip() else '<p class="sp"></p>')
    return "".join(out)


def _reference_has_text(ref_id: int) -> bool:
    """هل للسجل نص مستخرج جاهز؟ حتى تفتح الواجهة تاب النص بدل رسالة خطأ فقط."""
    try:
        with closing(sqlite3.connect(DB_NAME)) as conn:
            row = conn.execute(
                "SELECT 1 FROM reference_derived_text WHERE reference_id=? AND status='ready' "
                "AND COALESCE(text,'') <> '' LIMIT 1", (ref_id,)).fetchone()
        return bool(row)
    except Exception:
        return False


def _viewer_unavailable(status: int, message: str, reason: str, has_text: bool):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=status,
                        content={"detail": message, "reason": reason, "has_text": bool(has_text)})


@app.get("/api/references/{ref_id}/document/html")
def reference_document_html(ref_id: int):
    """Word منسّق داخل صفحة واحدة، لعرضه في إطار داخل البرنامج."""
    _source_id, filename, mime, payload = _reference_source_row(ref_id)
    kind = _viewer_kind(filename, mime)
    has_text = _reference_has_text(ref_id)
    if kind == "word_legacy" or bytes(payload[:8]) == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return _viewer_unavailable(
            422,
            "هذا ملف Word بصيغة قديمة (.doc) لا تُعرض داخل البرنامج. حوّله إلى .docx أو ارفع نسخة PDF، "
            "أو استخدم تاب «النص المستخرج».",
            "legacy_doc", has_text)
    if kind in ("sheet", "slides", "text"):
        return _office_view_response(ref_id, filename, kind, payload, has_text)
    if kind != "word":
        return _viewer_unavailable(415, "هذا السجل ليس ملف Word بصيغة .docx.", "not_word", has_text)
    stats: dict = {}
    try:
        body = _docx_html_from_xml(payload, stats)
    except zipfile.BadZipFile:
        return _viewer_unavailable(
            422, "ملف Word تالف أو محمي بكلمة مرور، فلا يمكن فتحه. استخدم تاب «النص المستخرج»، "
                 "أو ارفع نسخة PDF لنفس المستند.", "damaged", has_text)
    except Exception as exc:
        return _viewer_unavailable(422, f"تعذر عرض ملف Word: {exc}", "damaged", has_text)
    if _docx_plain_length(body) == 0 and "<img" not in body:
        try:
            fallback_text = _docx_xml_text(bytes(payload))
        except Exception:
            fallback_text = ""
        if str(fallback_text or "").strip():
            body = ('<p style="background:#fff8e1;color:#8a6d1a;padding:8px 12px;border-radius:6px">'
                    'عُرض النص المستخرج من الملف نفسه؛ التنسيق الأصلي لم يكن قابلًا للعرض.</p>'
                    + _text_blocks_html(fallback_text))
        elif stats.get("unreadable"):
            return _viewer_unavailable(
                422, "صور هذا المستند بصيغة لا يمكن تحويلها داخل البرنامج، فلا شيء يُعرض. "
                     "استخدم تاب «النص المستخرج»، أو ارفع نسخة PDF لنفس المستند.", "unreadable_images", has_text)
        else:
            return _viewer_unavailable(
                422, "تعذر عرض هذا الملف: لا نص ولا صورة قابلة للعرض داخله. قد يكون مستندًا محميًا أو تالفًا؛ "
                     "استخدم تاب «النص المستخرج»، أو ارفع نسخة PDF لنفس المستند.", "no_content", has_text)
    style = (
        "html,body{margin:0;padding:0;background:#fff;color:#111;}"
        "body{padding:28px 34px;font-family:'Segoe UI','Traditional Arabic',Arial,sans-serif;"
        "font-size:16px;line-height:1.9;direction:rtl;}"
        "h1{font-size:1.5em;margin:.7em 0 .4em;}h2{font-size:1.3em;margin:.7em 0 .4em;}"
        "h3{font-size:1.15em;margin:.6em 0 .3em;}h4{font-size:1.05em;margin:.6em 0 .3em;}"
        "p{margin:.35em 0;}p.sp{height:.6em;margin:0;}"
        "table{border-collapse:collapse;width:100%;margin:.7em 0;}"
        "td,th{border:1px solid #999;padding:6px 8px;vertical-align:top;}"
        "img{max-width:100%;}"
    )
    html = ("<!doctype html><html lang=\"ar\" dir=\"rtl\"><head><meta charset=\"utf-8\">"
            f"<style>{style}</style></head><body>{body}</body></html>")
    return {"reference_id": ref_id, "filename": filename, "html": html}


import posixpath

# ---------- Excel / PowerPoint / نص: عرض محلي من XML الملف نفسه، بلا أي مكتبة جديدة ----------
_X_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P_NS = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_SHEET_ROW_LIMIT = 3000
_BUILTIN_DATE_FMTS = {14, 15, 16, 17, 18, 19, 20, 21, 22, 45, 46, 47}
_BUILTIN_PCT_FMTS = {9: 0, 10: 2}


def _zip_rels(archive, rels_path: str, base_dir: str) -> dict:
    import xml.etree.ElementTree as ET
    out = {}
    try:
        root = ET.fromstring(archive.read(rels_path))
    except Exception:
        return out
    for rel in root.iter(_PKG_REL + "Relationship"):
        target = str(rel.get("Target") or "")
        if rel.get("TargetMode") == "External":
            continue
        if target.startswith("/"):
            full = target.lstrip("/")
        else:
            full = posixpath.normpath(posixpath.join(base_dir, target))
        out[rel.get("Id")] = full
    return out


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", str(ref or "").upper())
    n = 0
    for ch in (letters.group(0) if letters else ""):
        n = n * 26 + (ord(ch) - 64)
    return max(n - 1, 0)


def _excel_serial_text(value: float) -> str:
    import datetime as _dt
    try:
        base = _dt.datetime(1899, 12, 30)
        moment = base + _dt.timedelta(days=float(value))
    except Exception:
        return str(value)
    if abs(value - round(value)) < 1e-9:
        return moment.strftime("%Y-%m-%d")
    return moment.strftime("%Y-%m-%d %H:%M")


def _fmt_number(raw: str) -> str:
    try:
        num = float(raw)
    except Exception:
        return raw
    if num == int(num) and abs(num) < 1e15:
        return str(int(num))
    return f"{num:.10g}"


def _xlsx_html(payload: bytes, stats: dict) -> str:
    import xml.etree.ElementTree as ET
    esc = _html_escape
    archive = zipfile.ZipFile(io.BytesIO(bytes(payload)))
    names = set(archive.namelist())
    shared = []
    if "xl/sharedStrings.xml" in names:
        for si in ET.fromstring(archive.read("xl/sharedStrings.xml")).iter(_X_NS + "si"):
            shared.append("".join(t.text or "" for t in si.iter(_X_NS + "t")))
    # تنسيق الخلية: تاريخ أو نسبة مئوية
    cell_kind = []
    if "xl/styles.xml" in names:
        st = ET.fromstring(archive.read("xl/styles.xml"))
        custom = {}
        for nf in st.iter(_X_NS + "numFmt"):
            custom[int(nf.get("numFmtId") or 0)] = str(nf.get("formatCode") or "")
        xfs = st.find(_X_NS + "cellXfs")
        for xf in (xfs if xfs is not None else []):
            fid = int(xf.get("numFmtId") or 0)
            code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", custom.get(fid, "")).lower()
            if fid in _BUILTIN_DATE_FMTS or (code and re.search(r"[dmyhs]", code) and not re.search(r"0|#", code)):
                cell_kind.append(("date", 0))
            elif fid in _BUILTIN_PCT_FMTS:
                cell_kind.append(("pct", _BUILTIN_PCT_FMTS[fid]))
            elif code.endswith("%"):
                cell_kind.append(("pct", len(code.split(".")[1].rstrip("%")) if "." in code else 0))
            else:
                cell_kind.append(("", 0))
    wb = ET.fromstring(archive.read("xl/workbook.xml"))
    rels = _zip_rels(archive, "xl/_rels/workbook.xml.rels", "xl")
    sections = []
    for sheet in wb.iter(_X_NS + "sheet"):
        name = str(sheet.get("name") or "ورقة")
        hidden = sheet.get("state") in ("hidden", "veryHidden")
        path = rels.get(sheet.get(_R_NS + "id"))
        if not path or path not in names:
            continue
        root = ET.fromstring(archive.read(path))
        merges = {}
        skip = set()
        for mc in root.iter(_X_NS + "mergeCell"):
            m = re.match(r"([A-Z]+)(\d+):([A-Z]+)(\d+)", str(mc.get("ref") or ""))
            if not m:
                continue
            c1, r1, c2, r2 = _col_index(m[1]), int(m[2]), _col_index(m[3]), int(m[4])
            merges[(r1, c1)] = (r2 - r1 + 1, c2 - c1 + 1)
            for rr in range(r1, r2 + 1):
                for cc in range(c1, c2 + 1):
                    if (rr, cc) != (r1, c1):
                        skip.add((rr, cc))
        rows_html = []
        width = 0
        count = 0
        truncated = False
        for row in root.iter(_X_NS + "row"):
            r_no = int(row.get("r") or (count + 1))
            cells = {}
            for c in row.findall(_X_NS + "c"):
                col = _col_index(c.get("r") or "")
                t = c.get("t") or ""
                v = c.find(_X_NS + "v")
                raw = (v.text if v is not None and v.text is not None else "")
                if t == "s":
                    try:
                        text = shared[int(raw)]
                    except Exception:
                        text = ""
                elif t == "inlineStr":
                    text = "".join(x.text or "" for x in c.iter(_X_NS + "t"))
                elif t == "b":
                    text = "صحيح" if raw == "1" else "خطأ"
                elif t in ("str", "e"):
                    text = raw
                elif raw != "":
                    kind, digits = cell_kind[int(c.get("s") or 0)] if int(c.get("s") or 0) < len(cell_kind) else ("", 0)
                    try:
                        if kind == "date":
                            text = _excel_serial_text(float(raw))
                        elif kind == "pct":
                            text = f"{float(raw) * 100:.{digits}f}%"
                        else:
                            text = _fmt_number(raw)
                    except Exception:
                        text = raw
                else:
                    text = ""
                if text != "" or (r_no, col) in merges:
                    cells[col] = text
            if not cells:
                continue
            count += 1
            if count > _SHEET_ROW_LIMIT:
                truncated = True
                break
            width = max(width, max(cells) + 1)
            rows_html.append((r_no, cells))
        if not rows_html:
            if not hidden:
                sections.append(f'<h3>{esc(name)}</h3><p class="note">ورقة فارغة.</p>')
            continue
        stats["cells"] = stats.get("cells", 0) + sum(len(c) for _, c in rows_html)
        body = []
        for r_no, cells in rows_html:
            tds = []
            for col in range(width):
                if (r_no, col) in skip:
                    continue
                span = merges.get((r_no, col))
                attrs = f' rowspan="{span[0]}" colspan="{span[1]}"' if span and span != (1, 1) else ""
                cell_text = cells.get(col, "")
                cls = ' class="nw"' if len(cell_text) <= 24 and "\n" not in cell_text else ""
                tds.append(f"<td{cls}{attrs}>{esc(cell_text)}</td>")
            body.append(f'<tr><th class="rn">{r_no}</th>{"".join(tds)}</tr>')
        head = '<tr><th class="rn"></th>' + "".join(f"<th>{_col_letter(i)}</th>" for i in range(width)) + "</tr>"
        label = esc(name) + (" (ورقة مخفية)" if hidden else "")
        more = (f'<p class="note">عُرضت أول {_SHEET_ROW_LIMIT} صف فقط؛ الملف الأصلي فيه أكثر.</p>' if truncated else "")
        rtl = any(sv.get("rightToLeft") in ("1", "true") for sv in root.iter(_X_NS + "sheetView"))
        direction = "rtl" if rtl else "ltr"
        sections.append(f'<h3>{label}</h3><div class="sheet" dir="{direction}"><table class="grid" dir="{direction}">{head}{"".join(body)}</table></div>{more}')
    if not sections:
        return ""
    return "".join(sections)


def _col_letter(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _pptx_html(payload: bytes, stats: dict) -> str:
    import xml.etree.ElementTree as ET
    esc = _html_escape
    archive = zipfile.ZipFile(io.BytesIO(bytes(payload)))
    names = set(archive.namelist())
    pres = ET.fromstring(archive.read("ppt/presentation.xml"))
    prels = _zip_rels(archive, "ppt/_rels/presentation.xml.rels", "ppt")
    slide_paths = []
    for sld in pres.iter(_P_NS + "sldId"):
        path = prels.get(sld.get(_R_NS + "id"))
        if path and path in names:
            slide_paths.append(path)
    if not slide_paths:
        slide_paths = sorted((n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                             key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
    budget = [40 * 1024 * 1024]

    def para_html(p) -> str:
        parts = []
        for node in p:
            if node.tag == _A_NS + "r":
                t = "".join(x.text or "" for x in node.findall(_A_NS + "t"))
                rpr = node.find(_A_NS + "rPr")
                if rpr is not None and rpr.get("b") == "1":
                    t = f"<b>{esc(t)}</b>"
                else:
                    t = esc(t)
                parts.append(t)
            elif node.tag == _A_NS + "br":
                parts.append("<br>")
            elif node.tag == _A_NS + "fld":
                parts.append(esc("".join(x.text or "" for x in node.findall(_A_NS + "t"))))
        text = "".join(parts)
        return f"<p>{text}</p>" if re.sub(r"<[^>]+>", "", text).strip() else ""

    def pic_html(node, srels) -> str:
        out = []
        for blip in node.iter(_A_NS + "blip"):
            path = srels.get(blip.get(_R_NS + "embed"))
            if not path or path not in names:
                continue
            raw = archive.read(path)
            if not raw or len(raw) > 6 * 1024 * 1024 or budget[0] <= 0:
                continue
            budget[0] -= len(raw)
            stats["images"] = stats.get("images", 0) + 1
            uri = _image_data_uri(raw, os.path.splitext(path)[1])
            if not uri:
                stats["unreadable"] = stats.get("unreadable", 0) + 1
                continue
            out.append(f'<img alt="صورة في الشريحة" src="{uri}">')
        return "".join(out)

    def walk(tree, srels) -> str:
        out = []
        for node in tree:
            tag = node.tag
            if tag == _P_NS + "sp":
                for p in node.iter(_A_NS + "p"):
                    out.append(para_html(p))
            elif tag == _P_NS + "pic":
                out.append(pic_html(node, srels))
            elif tag == _P_NS + "grpSp":
                out.append(walk(node, srels))
            elif tag == _P_NS + "graphicFrame":
                tbl = node.find(".//" + _A_NS + "tbl")
                if tbl is not None:
                    rows = []
                    for tr in tbl.findall(_A_NS + "tr"):
                        tds = []
                        for tc in tr.findall(_A_NS + "tc"):
                            if tc.get("hMerge") == "1" or tc.get("vMerge") == "1":
                                continue
                            txt = "<br>".join(
                                "".join(x.text or "" for x in p.iter(_A_NS + "t"))
                                for p in tc.iter(_A_NS + "p"))
                            span = f' colspan="{tc.get("gridSpan")}"' if tc.get("gridSpan") else ""
                            tds.append(f"<td{span}>{esc(txt) if '<br>' not in txt else txt}</td>")
                        rows.append(f"<tr>{''.join(tds)}</tr>")
                    out.append(f'<table class="grid">{"".join(rows)}</table>')
                else:
                    out.append(pic_html(node, srels))
        return "".join(out)

    slides = []
    for number, path in enumerate(slide_paths, 1):
        root = ET.fromstring(archive.read(path))
        srels = _zip_rels(archive, posixpath.join(posixpath.dirname(path), "_rels",
                                                  posixpath.basename(path) + ".rels"),
                          posixpath.dirname(path))
        tree = root.find(".//" + _P_NS + "spTree")
        inner = walk(tree, srels) if tree is not None else ""
        stats["slides"] = number
        if not inner.strip():
            inner = '<p class="note">شريحة بلا نص أو صورة قابلة للعرض.</p>'
        slides.append(f'<section class="slide"><h3>شريحة {number}</h3>{inner}</section>')
    return "".join(slides)


def _text_file_html(payload: bytes) -> str:
    raw = bytes(payload)
    for enc in ("utf-8-sig", "utf-16", "cp1256", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except Exception:
            continue
    return f'<pre class="plain">{_html_escape(text)}</pre>' if text.strip() else ""


_VIEW_STYLE = (
    "html,body{margin:0;padding:0;background:#fff;color:#111;}"
    "body{padding:18px 20px;font-family:'Segoe UI','Traditional Arabic',Arial,sans-serif;"
    "font-size:15px;line-height:1.7;direction:rtl;}"
    "h3{font-size:1.15em;margin:1em 0 .4em;}p{margin:.3em 0;}p.note{color:#666;font-size:.9em}"
    ".sheet{overflow:auto;max-width:100%;border:1px solid #bbb}"
    "table.grid{border-collapse:collapse;min-width:100%;margin:.4em 0;}"
    "table.grid td,table.grid th{border:1px solid #bbb;padding:4px 8px;vertical-align:top;white-space:pre-wrap;}"
    "table.grid td.nw{white-space:nowrap}table.grid td{min-width:4.5em;unicode-bidi:plaintext}"
    "table.grid th{background:#eef2f3;font-weight:600;color:#445}th.rn{width:2em;text-align:center}"
    "section.slide{border:1px solid #ccd;border-radius:8px;padding:10px 16px;margin:0 0 14px;background:#fafcfc}"
    "section.slide h3{margin-top:.2em;color:#16323c;border-bottom:1px solid #dde;padding-bottom:4px}"
    "img{max-width:100%;height:auto;display:block;margin:.5em 0}"
    "pre.plain{white-space:pre-wrap;word-break:break-word;font-family:inherit;margin:0}"
)


def _office_view_response(ref_id: int, filename: str, kind: str, payload, has_text: bool):
    stats: dict = {}
    try:
        if kind == "sheet":
            body = _xlsx_html(bytes(payload), stats)
        elif kind == "slides":
            body = _pptx_html(bytes(payload), stats)
        else:
            body = _text_file_html(bytes(payload))
    except zipfile.BadZipFile:
        return _viewer_unavailable(
            422, "الملف تالف أو محمي بكلمة مرور، فلا يمكن فتحه داخل البرنامج. استخدم تاب «النص المستخرج» إن وُجد.",
            "damaged", has_text)
    except Exception as exc:
        return _viewer_unavailable(422, f"تعذر عرض الملف: {exc}", "damaged", has_text)
    if not str(body or "").strip():
        return _viewer_unavailable(
            422, "لا شيء قابل للعرض داخل هذا الملف (لا خلايا ولا نص ولا صور).", "no_content", has_text)
    html = ("<!doctype html><html lang=\"ar\" dir=\"rtl\"><head><meta charset=\"utf-8\">"
            f"<style>{_VIEW_STYLE}</style></head><body>{body}</body></html>")
    return {"reference_id": ref_id, "filename": filename, "html": html}
