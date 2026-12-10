# -*- coding: utf-8 -*-
"""JIAS backend entry point. The code lives in jias_parts/ (13 topic files). They run in this
file's namespace, in order, exactly as when it was one file (so behavior is unchanged).
To edit: change the relevant part file. Order is fixed by PARTS below."""
import os as _os

PARTS = [
    "p01_setup_and_errors",
    "p02_vault_session_and_model_choice",
    "p03_wifi_access_and_zip_safety",
    "p04_documents_word_and_database",
    "p05_references_and_stats_database",
    "p06_ocr_and_pdf_reading",
    "p07_pdf_review_and_monthly_stats",
    "p20_pdf_text_layer",
    "p14_pdf_review_vision",
    "p08_promotion_reports",
        "p24_promotion_files",
    "p09_correspondence",
    "p10_legal_library_a",
    "p11_assistant",
    "p11_drafting_memory",
    "p11_legal_library_b_and_templates",
    "p11_numeric_checks",
    "p11_project_review",
    "p13_inspection_records",
    "p15_memo_documents",
    "p16_library_index",
    "p17_zip_staging",
    "p18_derived_text_and_asis",
    "p19_document_viewer",
    "p19_work_search",
    "p20_template_usability",
    "p21_orphans",
    "p22_assistant_scope",
    "p23_voice",
    "p12_templates_list_and_static_serving"
]

_PARTS_DIR = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "jias_parts")
# جزء ناقص أو تالف لا يُسقط البرنامج: يُسمّى سببه ويستمر الباقي (parts_loader).
import parts_loader as _parts_loader
PART_ERRORS = _parts_loader.load(PARTS, _PARTS_DIR, globals())
_parts_loader.require_app(globals(), PART_ERRORS)
