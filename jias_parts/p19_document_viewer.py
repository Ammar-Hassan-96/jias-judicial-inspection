# -*- coding: utf-8 -*-
"""عارض المستند الأصلي: الملف المحفوظ نفسه يُعرض كما هو، أوفلاين وبلا أي خدمة خارجية.

PDF: كل صفحة تُرسم صورة بجودة القراءة، مع عدد الصفحات والتنقل.
Word (.docx): صفحة HTML منسّقة (عناوين، عريض، جداول، محاذاة، اتجاه يمين لليسار) من نفس الملف.
صور وسكانر: تُعرض كما هي.
لا شيء هنا يعدّل الملف أو يشتق نصًا: العرض فقط من البايتات المحفوظة.
"""
VIEWER_PDF_SCALE = max(1.0, min(float(os.environ.get("JIAS_VIEWER_PDF_SCALE", "2.0")), 3.0))
_VIEWER_KINDS = {".pdf": "pdf", ".docx": "word", ".doc": "word_legacy",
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
