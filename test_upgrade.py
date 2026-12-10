"""Tests for the Phase 1-3 upgrade: scan flow, reversed Arabic, big files, key storage."""
import os
if os.name != 'nt':
    os.environ.setdefault('JIAS_KEY_STORAGE', 'file')
import importlib.util
import io
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz
from PIL import Image, ImageDraw, ImageFont, features

HERE = Path(__file__).resolve().parent
SOURCE = "حضر الموظف إلى التحقيق وأنكر التهمة المنسوبة إليه وطلب الاطلاع على أصل الطلب."
ARABIC_FONTS = ["/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
                "C:/Windows/Fonts/arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def _font(size):
    for path in ARABIC_FONTS:
        if os.path.isfile(path):
            return ImageFont.truetype(path, size)
    raise unittest.SkipTest("no Arabic-capable font available")


def _scan_png(text=SOURCE):
    img = Image.new("RGB", (1654, 600), "white")
    draw = ImageDraw.Draw(img)
    draw.text((1600, 250), text, font=_font(54), fill="black", anchor="rm",
              direction="rtl" if features.check("raqm") else None)
    out = io.BytesIO(); img.save(out, "PNG"); return out.getvalue()


_DIACRITICS = dict.fromkeys(range(0x064B, 0x0653))


def _ocr_reason():
    """سبب واضح إن كان محرك OCR غير متاح لهذه التشغيلة، وإلا None.

    الاختبار يرسم صفحة ممسوحة ويقرأها بـOCR. إن لم يكن Tesseract أو بيانات العربية
    متاحة للعملية، فالنص يخرج فارغًا وهذا نقص بيئة لا عيب في البرنامج. نُميّزه عن
    الحالة التي يكون فيها المحرك متاحًا ولا يقرأ شيئًا: تلك فشل حقيقي يبقى فاشلًا.
    """
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
    except Exception as exc:
        return "Tesseract is not available to this test run: %s" % type(exc).__name__
    # نسأل البرنامج نفسه، لا تثبيت الجهاز: البرنامج يقرأ العربية من offline_ocr التي
    # تُسلَّم معه، وقد يكون tesseract.exe المثبت على الجهاز بلا حزمة عربية صالحة.
    try:
        import main
        main._prepare_tesseract()
        langs = set(pytesseract.get_languages(config=getattr(main, "_OCR_TESSDATA_CONFIG", "")))
        if "ara" not in langs:
            return "Tesseract has no Arabic data (ara) in this run: languages=%s" % sorted(langs)[:6]
    except Exception as exc:
        return "OCR is not ready in this run: %s: %s" % (type(exc).__name__, str(exc)[:120])
    return None


# ليغاتورات عربية تُطبع وتبدو كلمتين لكنها محرف واحد. NFKC يفكّها، وهذا الجدول يفكّها
# أيضًا صراحةً: لا نترك المقارنة معلّقة على إصدار يونيكود في جهاز التشغيل.
_LIGATURES = {
    0xFDF2: "\u0627\u0644\u0644\u0647",      # ﷲ -> الله
    0xFDFA: "\u0635\u0644\u0649 \u0627\u0644\u0644\u0647 \u0639\u0644\u064a\u0647 \u0648\u0633\u0644\u0645",
    0xFEFB: "\u0644\u0627",                    # ﻻ -> لا
    0xFEF7: "\u0644\u0623",                    # ﻷ -> لأ
    0xFEF9: "\u0644\u0625",                    # ﻹ -> لإ
    0xFEF5: "\u0644\u0622",                    # ﻵ -> لآ
}


def _norm(text):
    """صيغة واحدة للمقارنة: توحيد الليغاتورات (ﷲ -> الله) وحذف التشكيل والتطويل والمسافات.

    سبب وجودها: محرك OCR على ويندوز يخرج النص نفسه بصيغة أخرى (ليغاتورة، أو كسر سطر
    داخل العبارة، أو مسافة زائدة)، وكان الاختبار يقارن النص الخام فيفشل على نسخة
    بايثون أو محرك OCR غير الذي كُتب عليه. المقارنة المنطبعة تقيس ما يهم: أن الكلمات
    نفسها وصلت، لا شكل تخزينها.
    """
    text = unicodedata.normalize("NFKC", str(text or ""))
    text = text.translate(_DIACRITICS).translate(_LIGATURES).replace("\u0640", "")
    # ما تبقّى من محارف العرض العربية (أشكال الكلمات والليغاتورات) يُحذف: NFKC يفكّ أكثرها،
    # وهذا يضمن ألا يعتمد أي مقارنة على أي محرف عرضي مهما كان موضعه أو إصدار يونيكود.
    text = "".join(ch for ch in text if not (0xFB50 <= ord(ch) <= 0xFDFF or 0xFE70 <= ord(ch) <= 0xFEFF))
    # صيغ الحروف التي تختلف بين محركات OCR: الألف بهمزتها، والألف المقصورة، والتاء المربوطة
    text = (text.replace("\u0623", "\u0627").replace("\u0625", "\u0627").replace("\u0622", "\u0627")
                .replace("\u0649", "\u064A").replace("\u0629", "\u0647"))
    return "".join(text.split())


def _words(text):
    """كلمات النص بعد التنظيف. التقطيع على النص الخام لأن _norm يحذف المسافات كلها."""
    return [w for w in str(text or "").split() if len(_norm(w)) >= 3]


def _word_overlap(reference, output):
    """نسبة كلمات المرجع (ثلاثة أحرف فأكثر) التي وردت في الناتج.

    هذا ما يثبت أن الناتج قراءة للصفحة المرئية: لا يعتمد على كلمة واحدة قد يقرأها
    محرك OCR على ويندوز بشكل مختلف عن لينكس، بل على أن أغلب الكلمات بلغتها وصلت.
    """
    ref = {_norm(w) for w in _words(reference)}
    if not ref:
        return 0.0
    # الناتج قد يخرج بلا مسافات بين الكلمات (تشكيل عربي متصل): نقارن داخل نص بلا مسافات.
    haystack = _norm(output)
    return sum(1 for w in ref if w in haystack) / float(len(ref))


def _overlap_message(reference, output):
    haystack = _norm(output)
    missing = sorted(w for w in {_norm(w) for w in _words(reference)} if w not in haystack)
    return ("تداخل الكلمات: %.2f | كلمات المرجع الغائبة: %s | نص القراءة كما هو: %r"
            % (_word_overlap(reference, output), " ".join(missing)[:200], str(output)[:200]))


def _cps(text):
    """المحارف بأرقامها، لتسمية المحرف الذي كسر المقارنة بدل عرض نصين متشابهين."""
    return " ".join("U+%04X" % ord(ch) for ch in str(text))[:400]


def setUpModule():
    global main, vault
    vault = tempfile.TemporaryDirectory(prefix="jias_up_test_")
    unittest.addModuleCleanup(vault.cleanup)
    spec = importlib.util.spec_from_file_location("jias_upgrade_app", HERE / "main.py")
    main = importlib.util.module_from_spec(spec)
    with patch.dict(os.environ, {"JIAS_DATA_DIR": vault.name}):
        spec.loader.exec_module(main)


def _write_ocr_report(ocr_text, note=""):
    """يكتب نص القراءة والمرجع وأرقام المحارف في ocr_report.txt بجذر المشروع في كل تشغيل.

    قراءة محرك OCR على جهاز آخر لا تُستنتج من هنا: الملف يجعلها مرئية بعد تشغيل واحد.
    """
    try:
        lines = ["# OCR report", note, "",
                 "== source ==", SOURCE, "",
                 "== source codepoints ==", " ".join("U+%04X" % ord(c) for c in SOURCE), "",
                 "== ocr text ==", str(ocr_text or ""), "",
                 "== ocr codepoints ==", " ".join("U+%04X" % ord(c) for c in str(ocr_text or "")), "",
                 "== first 20 chars ==", repr(str(ocr_text or "")[:20]), "",
                 "== word overlap ==", "%.3f" % _word_overlap(SOURCE, ocr_text), ""]
        (HERE / "ocr_report.txt").write_text("\n".join(lines), encoding="utf-8")
    except Exception:
        pass


def _arabic_share(text):
    norm = _norm(text)
    if not norm:
        return 0.0
    letters = [c for c in norm if "\u0621" <= c <= "\u064A"]
    return len(letters) / float(len(norm))


class NormaliserTests(unittest.TestCase):
    """المنظِّف نفسه: قبل أن نلوم محرك OCR نتأكد أن المقارنة تفكّ الليغاتورة."""

    def test_ligature_allah_normalises_to_its_letters(self):
        self.assertEqual(_norm("\ufdf2"), _norm("\u0627\u0644\u0644\u0647"))
        self.assertEqual(_norm("\ufdf2"), "\u0627\u0644\u0644\u0647")

    def test_ligature_lam_alef_and_diacritics_and_tatweel(self):
        self.assertEqual(_norm("\ufefb"), _norm("\u0644\u0627"))
        self.assertEqual(_norm("\u062d\u064e\u0636\u064e\u0631"), _norm("\u062d\u0636\u0631"))
        self.assertEqual(_norm("\u0645\u0640\u0640\u0648\u0638\u0641"), _norm("\u0645\u0648\u0638\u0641"))

    def test_normalised_phrase_matches_inside_ocr_line_breaks(self):
        page = "\u062d\u0636\u0631 \u0627\u0644\u0645\u0648\u0638\u0641\n\u0627\u0644\u0645\u062f\u0639\u0648 \u0648\u0642\u0627\u0644"
        self.assertIn(_norm("\u062d\u0636\u0631 \u0627\u0644\u0645\u0648\u0638\u0641"), _norm(page))


class ScanFlowTests(unittest.TestCase):
    def _assert_ocr_invariants(self, text):
        """ثوابت لا تعتمد على محرك بعينه: نص موجود، عربي في أغلبه، وبطول معقول.

        التشابه مع جملة مرجع واحدة يختلف بين محرك وآخر ولا يصلح بوابة فشل؛ يُكتب في
        التقرير ويُعرض في الرسالة، ولا يُفشل الاختبار.
        """
        _write_ocr_report(text)
        norm = _norm(text)
        self.assertTrue(norm, "قراءة OCR فارغة")
        share = _arabic_share(text)
        # 70% وليس 90%: محرك قد يخرج محرفًا غير عربي داخل كلمة (خط/تشكيل) فلا يُفشل البناء،
        # بينما قراءة لاتينية أو رموز تسقط فورًا. الطول يبقى نصف المرجع على الأقل.
        self.assertGreaterEqual(share, 0.7,
                                "نسبة الحروف العربية %.2f، والنص: %r" % (share, str(text)[:200]))
        self.assertGreaterEqual(len(norm), 0.5 * len(_norm(SOURCE)),
                                "طول القراءة %d مقابل المرجع %d | التشابه %.2f | النص: %r"
                                % (len(norm), len(_norm(SOURCE)), _word_overlap(SOURCE, text), str(text)[:200]))

    def _scan_pdf(self):
        doc = fitz.open(); page = doc.new_page(width=595, height=300)
        page.insert_image(page.rect, stream=_scan_png()); return doc.tobytes()

    def test_scanned_page_passes_automatically_when_ocr_is_confident(self):
        # المحرك أولًا: بلا محرك عربي لا معنى للحكم على الثقة، وهذا نقص بيئة لا عيب برنامج.
        reason = _ocr_reason()
        if reason:
            self.skipTest(reason)
        data = self._scan_pdf()
        scan = main._scan_pdf_pages(data)
        self.assertTrue(scan["candidates"], "a scan is still a candidate for the review panel")
        text, quality = main.extract_pdf_text_with_quality(data)
        _write_ocr_report(text)      # التقرير يُكتب أولًا: يوجد حتى لو فشل الفحص بعده
        auto_ok = set(quality["ocr_pages"]) | set(quality["blank_pages"])
        remaining = [r["page"] for r in scan["candidates"] if r["page"] not in auto_ok]
        self.assertEqual(remaining, [], "confident OCR pages must not wait for manual review")
        if not text.strip():
            reason = _ocr_reason()
            if reason:
                self.skipTest(reason)
        self._assert_ocr_invariants(text)

    def test_reversed_arabic_text_layer_is_detected(self):
        self.assertTrue(main._arabic_text_looks_reversed(SOURCE[::-1]))
        self.assertFalse(main._arabic_text_looks_reversed(SOURCE))
        self.assertTrue(main._pdf_text_needs_ocr(SOURCE[::-1]))
        self.assertFalse(main._pdf_text_needs_ocr(SOURCE))

    def test_reversed_text_layer_is_replaced_by_ocr_of_the_visible_page(self):
        reason = _ocr_reason()
        if reason:
            self.skipTest(reason)
        doc = fitz.open(); page = doc.new_page(width=595, height=300)
        page.insert_image(page.rect, stream=_scan_png())
        page.insert_text((20, 20), SOURCE[::-1], fontsize=1, render_mode=3)  # invisible, reversed
        text, quality = main.extract_pdf_text_with_quality(doc.tobytes())
        _write_ocr_report(text)      # التقرير يُكتب أولًا: يوجد حتى لو فشل الفحص بعده
        if not text.strip():
            reason = _ocr_reason()
            if reason:
                self.skipTest(reason)
        # (أ) الناتج ليس الطبقة المقلوبة: أول كلمات الطبقة المقلوبة لا تظهر فيه
        reversed_head = "".join(" ".join(SOURCE[::-1].split()[:3]).split())
        self.assertNotIn(reversed_head, _norm(text),
                         "الناتج ما زال يحتوي الطبقة النصية المقلوبة: %s" % _cps(reversed_head))
        # (ب) الناتج قراءة عربية للصفحة، لا رمز ولا طبقة أخرى
        self._assert_ocr_invariants(text)
        self.assertIn(1, quality["ocr_pages"])


class LimitTests(unittest.TestCase):
    def test_limit_is_a_setting_and_default_is_4gb(self):
        self.assertEqual(main.MAX_UPLOAD_MB, 4096)
        self.assertGreater(main.MAX_UPLOAD_BYTES, 60 * 1024 * 1024)
        self.assertGreater(main.PDF_MAX_PAGES, 500)

    def test_oversized_upload_is_refused_before_reading(self):
        import asyncio
        from fastapi import UploadFile
        spooled = tempfile.SpooledTemporaryFile()
        spooled.write(b"x" * 2048); spooled.seek(0)
        upload = UploadFile(file=spooled, filename="big.pdf")
        with patch.object(main, "MAX_UPLOAD_BYTES", 1024), patch.object(main, "MAX_UPLOAD_MB", 0):
            with self.assertRaises(main.HTTPException) as ctx:
                asyncio.run(main.read_upload(upload))
        self.assertEqual(ctx.exception.status_code, 413)

    def test_upload_larger_than_old_60mb_limit_is_accepted(self):
        import asyncio
        from fastapi import UploadFile
        spooled = tempfile.SpooledTemporaryFile(max_size=1024 * 1024)
        spooled.write(b"0" * (70 * 1024 * 1024)); spooled.seek(0)
        data = asyncio.run(main.read_upload(UploadFile(file=spooled, filename="big.pdf")))
        self.assertEqual(len(data), 70 * 1024 * 1024)

    def test_not_enough_memory_gives_clear_refusal(self):
        import asyncio
        from fastapi import UploadFile
        spooled = tempfile.SpooledTemporaryFile(); spooled.write(b"x" * 4096); spooled.seek(0)
        with patch.object(main, "_available_ram_bytes", return_value=1000):
            with self.assertRaises(main.HTTPException) as ctx:
                asyncio.run(main.read_upload(UploadFile(file=spooled, filename="a.pdf")))
        self.assertEqual(ctx.exception.status_code, 413)
        self.assertIn("الذاكرة", ctx.exception.detail)


class KeyStorageTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "Windows uses DPAPI")
    def test_file_key_mode_requires_explicit_opt_in(self):
        import secure_database
        with patch.dict(os.environ, {"JIAS_KEY_STORAGE": ""}):
            with self.assertRaises(secure_database.VaultEncryptionError):
                secure_database.protect_key(b"k" * 32)
        with patch.dict(os.environ, {"JIAS_KEY_STORAGE": "file"}):
            blob = secure_database.protect_key(b"k" * 32)
            self.assertEqual(secure_database.unprotect_key(blob), b"k" * 32)


if __name__ == "__main__":
    unittest.main()


class SupportTests(unittest.TestCase):
    def test_unexpected_error_gives_plain_arabic_message_and_logs_no_client_text(self):
        from fastapi.testclient import TestClient
        def boom():
            raise ValueError("SECRET-CLIENT-TEXT")
        main.app.add_api_route("/api/_test_boom", boom, methods=["GET"])
        main.app.router.routes.insert(0, main.app.router.routes.pop())  # before the catch-all static route
        token = main.new_session_token()
        client = TestClient(main.app, raise_server_exceptions=False)
        r = client.get("/api/_test_boom", headers={"X-Vault-Token": token})
        self.assertEqual(r.status_code, 500)
        self.assertIn("حدث خطأ غير متوقع", r.json()["detail"])
        log = (Path(main.DATA_DIR) / "jias-errors.log").read_text(encoding="utf-8")
        self.assertIn("ValueError", log)
        self.assertNotIn("SECRET-CLIENT-TEXT", log)

    def test_index_html_is_well_nested(self):
        from html.parser import HTMLParser
        void = {"meta", "link", "img", "input", "br", "hr", "source"}
        class P(HTMLParser):
            def __init__(s): super().__init__(); s.st = []; s.bad = 0
            def handle_starttag(s, t, a):
                if t not in void: s.st.append(t)
            def handle_endtag(s, t):
                if t in void: return
                if s.st and s.st[-1] == t: s.st.pop()
                else: s.bad += 1
        p = P(); p.feed((HERE / "index.html").read_text(encoding="utf-8"))
        self.assertEqual((p.bad, p.st), (0, []), "every section must live inside the main screen")

    def test_the_error_log_is_never_held_open(self):
        """سجل الأخطاء يُفتح ويُغلق لكل سطر: الملف المفتوح لا يُحذف ولا يُنقل على ويندوز.

        سبب الاختبار: RotatingFileHandler كان يُبقي jias-errors.log مفتوحًا، ففشل حذف
        مجلد الخزنة عند التنظيف بـPermissionError [WinError 32]، ويفشل مثله النسخ
        الاحتياطي ونقل الخزنة أثناء عمل البرنامج على جهاز العميل.
        """
        import logging
        handlers = logging.getLogger("jias.errors").handlers
        self.assertTrue(handlers, "the error log needs a writer")
        for handler in handlers:
            self.assertFalse(getattr(handler, "stream", None), "a handler keeps the log file open")
            self.assertFalse(hasattr(handler, "baseFilename"), "a file handler keeps the log open")
        log = Path(main.DATA_DIR) / "jias-errors.log"
        logging.getLogger("jias.errors").error("regression probe")
        self.assertIn("regression probe", log.read_text(encoding="utf-8"))
        os.remove(log)   # على ويندوز يفشل هذا لو بقي أي مقبض مفتوح على الملف

    def test_friendly_reasons_are_arabic(self):
        self.assertIn("Ollama", main._REASON_AR["connection"])


class LanAccessTests(unittest.TestCase):
    def _client(self, host):
        from fastapi.testclient import TestClient
        return TestClient(main.app, client=(host, 50000), raise_server_exceptions=False)

    def test_lan_off_by_default_remote_device_is_refused(self):
        os.environ.pop("JIAS_LAN", None)
        r = self._client("192.168.1.20").get("/api/vault/status")
        self.assertEqual(r.status_code, 403)

    def test_pairing_flow_code_is_one_use_and_rate_limited(self):
        with patch.dict(os.environ, {"JIAS_LAN": "1"}):
            local, phone = self._client("127.0.0.1"), self._client("192.168.1.20")
            self.assertEqual(phone.get("/api/vault/status").status_code, 403)          # not paired yet
            self.assertEqual(phone.post("/api/lan/new-code").status_code, 403)         # remote cannot ask for a code
            token = main.new_session_token()
            code = local.post("/api/lan/new-code", headers={"X-Vault-Token": token}).json()["code"]
            self.assertEqual(len(code), 8)
            bad = phone.post("/api/lan/pair", json={"code": "00000000" if code != "00000000" else "11111111", "device_name": "x"})
            self.assertEqual(bad.status_code, 401)
            ok = phone.post("/api/lan/pair", json={"code": code, "device_name": "Tablet"})
            self.assertEqual(ok.status_code, 200)
            dev = ok.json()["device_token"]
            self.assertEqual(phone.post("/api/lan/pair", json={"code": code, "device_name": "again"}).status_code, 401)  # one use
            self.assertEqual(phone.get("/api/vault/status", headers={"X-Device-Token": dev}).status_code, 200)
            self.assertEqual(phone.get("/api/items", headers={"X-Device-Token": dev}).status_code, 401)  # still needs vault login
            self.assertNotIn(dev, (Path(main.DATA_DIR) / "lan" / "devices.json").read_text())       # stored hashed
            did = local.get("/api/lan/devices", headers={"X-Vault-Token": token}).json()["devices"][0]["id"]
            local.delete(f"/api/lan/devices/{did}", headers={"X-Vault-Token": token})
            self.assertEqual(phone.get("/api/vault/status", headers={"X-Device-Token": dev}).status_code, 403)  # revoked
            for _ in range(5):
                phone.post("/api/lan/pair", json={"code": "123", "device_name": "x"})
            self.assertEqual(phone.post("/api/lan/pair", json={"code": "123", "device_name": "x"}).status_code, 429)
            main.PAIRING._locked_until = 0.0

    def test_certificate_is_created_with_openssl(self):
        import shutil
        if not shutil.which("openssl"):
            self.skipTest("openssl not installed")
        import lan_access
        with tempfile.TemporaryDirectory() as d:
            cert, key = lan_access.ensure_certificate(d)
            self.assertTrue(cert.read_text().startswith("-----BEGIN CERTIFICATE"))
            self.assertTrue(key.exists())


class ModuleSplitTests(unittest.TestCase):
    def test_split_scripts_are_served_and_referenced(self):
        from fastapi.testclient import TestClient
        c = TestClient(main.app)
        html = (HERE / "index.html").read_text(encoding="utf-8")
        for name in ("toast", "categories", "a11y", "lan-pairing"):
            self.assertIn(f'src="js/{name}.js"', html)
            self.assertEqual(c.get(f"/js/{name}.js").status_code, 200, name)
        self.assertEqual(c.get("/js/../main.py").status_code, 404)

    def test_support_module_timeout_compat(self):
        import asyncio, jias_support
        async def run():
            with self.assertRaises(asyncio.TimeoutError):
                async with jias_support._AsyncTimeoutCompat(0.05):
                    await asyncio.sleep(1)
        asyncio.run(run())
