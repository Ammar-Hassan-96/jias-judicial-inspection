# -*- coding: utf-8 -*-
"""ما يصلح للاستشهاد من المكتبة وما لا يصلح.

سجلان لا يُستشهد بهما أبدًا حتى لو كانا مفعّلين ومعتمدين:
- نموذج استرشادي مودع للمراجعة: هيكل فارغ أو نموذج، وليس نصًا قانونيًا.
- مستند تعذّر استخراج نصه: محتواه سطر اعتذار آلي وليس نص المستند.
"""
PLACEHOLDER_DOC_TYPE = "نموذج استرشادي"
STUB_MARKERS = ("تعذر استخراج النص آليًا", "لم ينتج استخراج آلي نصًا")


def is_placeholder(doc_type) -> bool:
    return PLACEHOLDER_DOC_TYPE in str(doc_type or "")


def is_stub(content) -> bool:
    text = str(content or "")
    return any(marker in text for marker in STUB_MARKERS)


def is_citable(doc_type, content) -> bool:
    return not is_placeholder(doc_type) and not is_stub(content)


def sql_not_citable(alias: str = "") -> str:
    """شرط WHERE جاهز (بدون أي إدخال من المستخدم)."""
    col = f"{alias}." if alias else ""
    return (
        f"{col}doc_type NOT LIKE '%{PLACEHOLDER_DOC_TYPE}%' "
        f"AND {col}content NOT LIKE '%{STUB_MARKERS[0]}%' "
        f"AND {col}content NOT LIKE '%{STUB_MARKERS[1]}%'"
    )
