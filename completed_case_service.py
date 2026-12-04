# -*- coding: utf-8 -*-
"""Single, offline completed-case judicial inspection core for JIAS.

Both general inspections and promotion case cards MUST enter this same service.
It returns *unapproved* machine findings and never infers legal approval.
No database writes, filesystem writes, or external network access in this module.
"""
from __future__ import annotations

import asyncio
from typing import Callable

import longdoc_engine as longdoc

COMPLETED_CASE_TYPE = 'فحص فني لقضية منتهية'
PROFILE_ID = 'completed-case-shared-v1'
_CASE_LOCK = asyncio.Lock()

class CaseBusyError(RuntimeError):
    pass

async def inspect_completed_case(
    documents: list[tuple[str, str]], *, reference_no: str, title: str,
    incident_date: str, model: str,
    lookup_references: Callable, lookup_template: Callable,
    progress: Callable[[int, int, str], None], client=None,
) -> dict:
    """The EXACT shared inspection entrypoint; no promotion-specific legal prompts.

    All source documents are transmitted to the page-aware Map pipeline without
    silently truncating characters. Model quality is NOT certified by completion.
    """
    if not documents or not any(body.strip() for _, body in documents):
        raise ValueError('empty_input')
    if _CASE_LOCK.locked():
        raise CaseBusyError('completed_case_busy')
    async with _CASE_LOCK:
        result = await longdoc.run(
            documents, reference_no=reference_no, title=title,
            inspection_type=COMPLETED_CASE_TYPE, incident_date=incident_date,
            model=model, lookup_references=lookup_references,
            lookup_template=lookup_template, progress=progress, client=client,
        )
    result['inspection_profile'] = PROFILE_ID
    result['judicial_approval'] = 'pending_human_review'
    result['technical_review_ready'] = bool(
        result.get('draft_ready') and not result.get('verification_gate_blocked')
        and not result.get('longdoc_failures')
        and not result.get('coverage_audit_issues')
    )
    if any(issue.get('code') == 'missing_page_label' for issue in result.get('coverage_audit_issues', [])):
        result.setdefault('review_notes', []).append(
            'تعذر تحديد صفحات جزء من النص. أودع نسخة PDF مرقّمة الصفحات أو ضع علامة [صفحة 1] '
            'ونظائرها أمام الصفحات المنقولة يدويًا بعد مقابلة الأصل.')
    return result


def blocked_result(note: str) -> dict:
    return {
        'inspection_profile': PROFILE_ID,
        'draft_ready': False,
        'technical_review_ready': False,
        'verification_gate_blocked': True,
        'judicial_approval': 'pending_human_review',
        'review_notes': [note],
    }


def promotion_case_ready(case: dict) -> bool:
    analysis = case.get('analysis') or {}
    assessment = analysis.get('judicial_assessment') or {}
    return (
        assessment.get('inspection_profile') == PROFILE_ID
        and analysis.get('draft_ready') is True
        and analysis.get('verification_gate_blocked') is False
    )


def promotion_case_adapter(result: dict) -> dict:
    """Present one shared result in legacy promotion UI fields.

    No new legal conclusion or approved deficiency may be synthesized here.
    Original raw_text is already stored with the uploaded case; avoid duplicating
    it inside the assessment record.
    """
    if result.get('inspection_profile') != PROFILE_ID:
        raise ValueError('incorrect_inspection_profile')
    safe = {k: v for k, v in result.items() if k not in ('extracted_text', 'raw_diagnostics')}
    # Legacy promotions card expects chronology as displayable text, not a list.
    chronology = '\n'.join(
        f"{e.get('date', 'غير محدد')} — {e.get('event', '')} ({e.get('source', '')})"
        for e in result.get('timeline_rows', []) if isinstance(e, dict)
    )
    ready = bool(result.get('technical_review_ready'))
    summary = ('اكتمل الفحص البنيوي الأولي للقضية؛ لا تزال النتيجة والمآخذ بحاجة إلى مراجعة واعتماد قضائي.'
               if ready else
               'فحص القضية غير مكتمل أو توجد ملاحظات تحقق جوهرية؛ لا يجوز اعتماد نتيجة أو تقرير مآخذ قبل الاستيفاء.')
    return {
        'chronology': chronology,
        'procedural_vs_substantive': result.get('procedural', ''),
        'evidence_and_defenses': result.get('substantive', ''),
        'disposition_memo': 'راجع أصل مذكرة التصرف؛ لم تعتمد المنظومة سلامتها آليًا.',
        'decisions_and_followup': result.get('observations', ''),
        'date_conflicts': result.get('temporal_alerts', ''),
        'case_summary_result': summary,
        'draft_ready': ready,
        'judicial_approval': 'pending_human_review',
        'verification_gate_blocked': bool(result.get('verification_gate_blocked') or not ready),
        'engine_version': result.get('engine_version', ''),
        'judicial_assessment': safe,
    }


def candidates_from_shared_assessment(case: dict) -> list[dict]:
    """Derive *review questions*, not proven findings, from the same core result.

    No second independent Ollama analysis is allowed here. Every issue is linked
    to source IDs and is pending review. The applicable article stays blank until
    a human checks original law and its effective date.
    """
    if not promotion_case_ready(case):
        raise ValueError('case_analysis_incomplete')
    analysis = case['analysis']
    assessment = analysis.get('judicial_assessment') or {}
    events = {row.get('id'): row for row in assessment.get('extraction_rows', [])}
    review_id = analysis.get('review_id', 'initial')
    out = []
    for i, issue in enumerate(assessment.get('issue_rows', []), 1):
        ids = issue.get('evidence_ids', [])
        cited = []
        for eid in ids:
            e = events.get(eid)
            if e:
                cited.append(f"{eid} ({e.get('source', 'غير محدد')}، صفحة {e.get('page', 'غير محددة')})")
        # No fabricated provenance: an issue without a cited source cannot be
        # presented as a candidate judicial observation.
        if not cited or len(cited) != len(ids):
            continue
        out.append({
            'obs_id': f"{case['case_id']}_{review_id}_issue_{i}",
            'case_number': case.get('case_number', ''),
            'fact_and_source': '؛ '.join(cited),
            'deficiency': 'مسألة فحص محتملة، وليست مأخذًا ثابتًا: ' + issue.get('heading', ''),
            'impact': 'يحتاج تقدير أثر المسألة إلى مراجعة أصل الأوراق والدفوع؛ ' + issue.get('review', ''),
            'applicable_article': '',
            'suggested_phrasing': issue.get('procedural', '') + '\n' + issue.get('substantive', ''),
            'reference_ids_for_review': list(issue.get('reference_ids', [])),
            'status': 'pending',
            'origin': 'shared_completed_case_engine_unapproved',
        })
    return out
