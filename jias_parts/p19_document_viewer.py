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


def _docx_paragraph_html(paragraph) -> str:
    def esc(text: str) -> str:
        return (str(text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    pieces = []
    for run in paragraph.runs:
        text = esc(run.text)
        if not text:
            continue
        if run.bold:
            text = f"<strong>{text}</strong>"
        if run.italic:
            text = f"<em>{text}</em>"
        if run.underline:
            text = f"<u>{text}</u>"
        pieces.append(text)
    inner = "".join(pieces) or esc(paragraph.text)
    if not inner.strip():
        return "<p class=\"sp\"></p>"
    align_map = {0: "left", 1: "center", 2: "right", 3: "justify"}
    align = align_map.get(int(getattr(paragraph.alignment, "value", 0) or 0) if paragraph.alignment is not None else 0, "right")
    style_name = ""
    try:
        style_name = str(paragraph.style.name or "")
    except Exception:
        style_name = ""
    lowered = style_name.lower()
    if lowered.startswith("heading") or style_name.startswith("عنوان"):
        level = "".join(ch for ch in style_name if ch.isdigit()) or "1"
        level = str(max(1, min(int(level), 4)))
        return f"<h{level} style=\"text-align:{align}\">{inner}</h{level}>"
    return f"<p style=\"text-align:{align}\">{inner}</p>"


def _docx_document_html(payload: bytes) -> str:
    """صفحة HTML منسّقة من ملف Word نفسه: العناوين والفقرات والجداول بترتيبها الأصلي."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    document = docx.Document(io.BytesIO(bytes(payload)))
    body = document.element.body
    blocks = []
    for child in body.iterchildren():
        tag = str(getattr(child, "tag", ""))
        if tag.endswith("}p"):
            blocks.append(_docx_paragraph_html(Paragraph(child, document)))
        elif tag.endswith("}tbl"):
            table = Table(child, document)
            rows = []
            for row in table.rows:
                cells = "".join(
                    "<td>" + (str(cell.text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
                    + "</td>" for cell in row.cells)
                rows.append(f"<tr>{cells}</tr>")
            blocks.append(f"<table>{''.join(rows)}</table>")
    if not blocks:
        blocks.append("<p class=\"sp\"></p>")
    return "".join(blocks)


@app.get("/api/references/{ref_id}/document/html")
def reference_document_html(ref_id: int):
    """Word منسّق داخل صفحة واحدة، لعرضه في إطار داخل البرنامج."""
    _source_id, filename, mime, payload = _reference_source_row(ref_id)
    kind = _viewer_kind(filename, mime)
    if kind != "word":
        raise HTTPException(status_code=415, detail="هذا السجل ليس ملف Word بصيغة .docx.")
    try:
        body = _docx_document_html(payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"تعذر عرض ملف Word: {exc}") from exc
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
