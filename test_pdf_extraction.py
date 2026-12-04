import os
if os.name != 'nt':
    # macOS/Linux test runs use the explicit file-key mode (see secure_database.py).
    os.environ.setdefault('JIAS_KEY_STORAGE', 'file')
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz


def setUpModule():
    global main
    app_path = Path(__file__).resolve().parent / "main.py"
    vault_parent = os.environ.get("JIAS_TEST_VAULT_PARENT", "").strip()
    if vault_parent and Path(vault_parent).is_dir():
        vault = tempfile.TemporaryDirectory(prefix="jias_pdf_test_", dir=vault_parent)
    else:
        vault = tempfile.TemporaryDirectory(prefix="jias_pdf_test_")
    unittest.addModuleCleanup(vault.cleanup)
    spec = importlib.util.spec_from_file_location("jias_pdf_test_app", app_path)
    main = importlib.util.module_from_spec(spec)
    with patch.dict(os.environ, {"JIAS_DATA_DIR": vault.name}):
        spec.loader.exec_module(main)


class PdfTextQualityTests(unittest.TestCase):
    def test_native_text_pdf_preserves_page_and_source_words(self):
        source = "Synthetic record page 1 contains literal source wording."
        document = fitz.open()
        document.new_page().insert_text((72, 72), source)
        result, diagnostics = main.extract_pdf_text_with_quality(document.tobytes())
        self.assertIn("[صفحة 1]", result)
        self.assertIn(source, result)
        self.assertEqual(diagnostics["unreadable_pages"], [])

    def test_generic_pdf_ingestion_rejects_partial_page_extraction(self):
        diagnostics = {
            "total_pages": 2, "ocr_pages": [2],
            "unreadable_pages": [2], "ocr_pages_without_arabic": [],
        }
        with patch.object(main, "extract_pdf_text_with_quality",
                          return_value=("[صفحة 1] مقطع مقروء\n[صفحة 2]", diagnostics)):
            with self.assertRaises(main.HTTPException) as raised:
                main.extract_text_with_ocr(b"synthetic", "partial.pdf")
        self.assertEqual(raised.exception.status_code, 422)
        self.assertIn("2", raised.exception.detail)

    def test_promotion_case_pdf_rejects_ocr_page_without_arabic_text(self):
        diagnostics = {
            "total_pages": 1, "ocr_pages": [1],
            "unreadable_pages": [], "ocr_pages_without_arabic": [1],
        }
        with patch.object(main, "extract_pdf_text_with_quality",
                          return_value=("[صفحة 1] Recognized English only", diagnostics)):
            with self.assertRaises(main.HTTPException) as raised:
                main.extract_text_with_ocr(b"synthetic", "case.pdf", inspection_case=True)
        self.assertEqual(raised.exception.status_code, 422)
        self.assertIn("نصًا عربيًا كافيًا", raised.exception.detail)

    def test_blank_pdf_page_is_a_review_candidate_not_an_automatic_quality_verdict(self):
        document = fitz.open()
        document.new_page().insert_text((72, 72), "This is a sufficiently long native text page for review testing.")
        document.new_page()
        scan = main._scan_pdf_pages(document.tobytes())
        self.assertEqual(scan["total_pages"], 2)
        self.assertEqual([row["page"] for row in scan["candidates"]], [2])
        self.assertIn("لا يوجد نص رقمي مستخرج", scan["candidates"][0]["reasons"])
        self.assertEqual(scan["pages"][0]["candidate"], False)

    def test_page_image_is_rendered_locally_as_jpeg(self):
        document = fitz.open()
        document.new_page().insert_text((72, 72), "Local page image")
        image = main._render_pdf_page(document.tobytes(), 1, 180)
        self.assertTrue(image.startswith(b"\xff\xd8\xff"))  # JPEG preview (smaller for scans)
        self.assertGreater(len(image), 1000)

    def test_reviewed_pdf_uses_native_text_without_repeating_ocr(self):
        document = fitz.open()
        source = "A reviewed native source paragraph, preserved exactly for the downstream analysis."
        document.new_page().insert_text((72, 72), source)
        with patch.object(main, "_ocr_image", side_effect=AssertionError("OCR must not run here")):
            extracted, diagnostics = main._extract_pdf_native_pages(document.tobytes())
        self.assertIn("[صفحة 1]", extracted)
        self.assertIn(source, extracted)
        self.assertEqual(diagnostics["ocr_pages"], [])
        self.assertEqual(diagnostics["unreadable_pages"], [])

    def test_native_text_confirmation_rejects_empty_or_corrupt_text(self):
        self.assertFalse(main._native_pdf_text_usable(""))
        self.assertFalse(main._native_pdf_text_usable("\ufb50\ufb51\ufb52"))
        self.assertTrue(main._native_pdf_text_usable("This native sentence is readable."))

    def test_local_arabic_ocr_reads_a_clear_shaped_raster_fixture(self):
        source = "حضر الموظف إلى التحقيق وأنكر الانقطاع وطلب الاطلاع على أصل الطلب."
        fixture = Path(__file__).resolve().parent / "qa_fixtures" / "arabic_ocr_reference.png"
        try:
            recognized = main._ocr_image(fixture.read_bytes())
        except main.HTTPException as exc:
            if exc.status_code == 503:
                self.skipTest("Local Arabic Tesseract is unavailable")
            raise
        self.assertEqual(recognized.strip(), source)
        document = fitz.open()
        page = document.new_page(width=900, height=600)
        page.insert_image(page.rect, stream=fixture.read_bytes())
        extracted, diagnostics = main.extract_pdf_text_with_quality(document.tobytes())
        self.assertEqual(diagnostics["ocr_pages"], [1])
        self.assertTrue(main._ocr_confidence_acceptable(diagnostics["ocr_confidence"][1]))
        self.assertIn(source, extracted)

    def test_low_ocr_confidence_blocks_text_even_when_tesseract_returns_arabic(self):
        self.assertFalse(main._ocr_confidence_acceptable({
            "mean_confidence": 62.4, "confident_word_ratio": 0.727, "word_count": 11,
        }))
        self.assertTrue(main._ocr_confidence_acceptable({
            "mean_confidence": 91.6, "confident_word_ratio": 1.0, "word_count": 11,
        }))

    def test_reviewed_page_text_keeps_original_page_markers_and_only_explicit_approvals(self):
        source = "[صفحة 1]\nالنص الرقمي القديم\n[صفحة 2]\nنص مرشح للتخطي\n"
        decisions = {
            1: {"decision": "approved", "text": "النص المصحح حرفيًا للصفحة الأولى", "page": 1},
            2: {"decision": "ignored", "text": "", "page": 2},
        }
        result = main._apply_pdf_review_decisions(source, decisions)
        self.assertIn("[صفحة 1]\nالنص المصحح حرفيًا للصفحة الأولى", result)
        self.assertIn("[صفحة 2]\n", result)
        self.assertNotIn("النص الرقمي القديم", result)
        self.assertNotIn("نص مرشح للتخطي", result)

    def test_image_model_is_used_only_when_local_metadata_explicitly_declares_vision(self):
        self.assertTrue(main._model_declares_vision({"capabilities": ["completion", "vision"]}))
        self.assertFalse(main._model_declares_vision({"capabilities": ["completion"]}))
        self.assertFalse(main._model_declares_vision({"model_info": {"architecture": "qwen2"}}))

    def test_reviewed_page_decisions_persist_in_the_encrypted_vault_by_file_hash_and_page(self):
        digest, source = "a" * 64, "original_case.pdf"
        main._persist_pdf_page_review(digest, source, 4, "approved", "النص الذي راجعه المستخدم")
        saved = main._load_saved_pdf_reviews(digest, source)
        self.assertEqual(saved[4]["text"], "النص الذي راجعه المستخدم")
        self.assertEqual(saved[4]["source"], source)

        main._persist_pdf_page_review(digest, source, 4, "ignored")
        self.assertEqual(main._load_saved_pdf_reviews(digest, source)[4]["decision"], "ignored")
        main._persist_pdf_page_review(digest, source, 4, "pending")
        self.assertEqual(main._load_saved_pdf_reviews(digest, source), {})


    def test_arabic_glyph_map_corruption_uses_ocr_or_blocks_the_page(self):
        font_path = Path(r"C:\Windows\Fonts\arial.ttf")
        if not font_path.exists():
            self.skipTest("Windows Arabic-capable Arial font is not installed")
        source = "حضر الموظف إلى التحقيق وأنكر الانقطاع وطلب الاطلاع على أصل الطلب."
        document = fitz.open()
        page = document.new_page()
        page.insert_text((72, 100), source, fontname="JIASArial",
                         fontfile=str(font_path), fontsize=14)
        payload = document.tobytes()
        native = fitz.open(stream=payload, filetype="pdf")[0].get_text("text")
        self.assertTrue(main._pdf_text_needs_ocr(native))

        extracted, diagnostics = main.extract_pdf_text_with_quality(payload)
        self.assertNotRegex(extracted, r"[\uFB50-\uFDFF\uFE70-\uFEFF]")
        self.assertEqual(diagnostics["unreadable_pages"], [1])
        self.assertEqual(diagnostics["ocr_pages"], [])
        self.assertIn("[مقترح OCR غير معتمد للمراجعة]", extracted)
        self.assertNotIn(native.strip(), extracted)
        self.assertNotIn(source, extracted)


if __name__ == "__main__":
    unittest.main(verbosity=2)
