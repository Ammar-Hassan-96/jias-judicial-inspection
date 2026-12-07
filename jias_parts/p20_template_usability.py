# -*- coding: utf-8 -*-
"""صلاحية النموذج للتوليد: جزء مستقل حتى لا يتجاوز p05 حدّ الطول."""


def _require_usable_template(conn, template_id):
    row = conn.execute(
        "SELECT doc_type, title, content, is_active, is_approved FROM reference_docs WHERE id=?",
        (template_id,)).fetchone()
    if (not row or 'نموذج استرشادي' not in (row[0] or '') or not row[3] or not row[4]
            or ie._experimental_reference(row[1], row[2])):
        raise HTTPException(
            409,
            "النموذج المختار تجريبي أو غير معتمد أو غير نشط؛ لن يُستخدم في التوليد. اختر نموذجًا صالحًا أو تابع دون نموذج." )
    if not (row[2] or "").strip():
        # النموذج المستورد كما هو قد لا يكون له نص مخزّن؛ نصه المقروء آليًا يقوم مقامه.
        readable = conn.execute(
            "SELECT 1 FROM reference_derived_text WHERE reference_id=? AND status='ready' "
            "AND COALESCE(text,'') <> '' LIMIT 1", (template_id,)).fetchone()
        if not readable:
            raise HTTPException(
                409,
                "النموذج المختار بلا نص مقروء، فلن يُستخدم في التوليد. اختر نموذجًا آخر أو أعد رفع النموذج بصيغة فيها نص.")
    return row
