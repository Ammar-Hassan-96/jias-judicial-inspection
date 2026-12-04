"""Approved JIAS Map-phase schema and local Ollama caller. Offline-only.

Used by the installed long-document path; judicial outputs remain unapproved.
"""
from __future__ import annotations

import json
import logging
import re
import unicodedata
from typing import List, Optional, Callable, Any

import httpx
from pydantic import BaseModel, Field, ValidationError

import jias_verification_gate as jgate
from jias_verification_gate import has_missing_request_objects

LOGGER = logging.getLogger('jias.map')
OLLAMA_ENDPOINT = 'http://127.0.0.1:11434/api/chat'

# The user's approved schema, preserved exactly in field names, types and descriptions.
class ExtractedEvent(BaseModel):
    date: Optional[str] = Field(
        default="غير محدد",
        description="التاريخ المذكور للواقعة أو الإجراء بصيغة واضحة إن وجد، وإلا اكتب غير محدد"
    )
    action_type: str = Field(
        description="نوع الإجراء: (واقعة، قرار إداري، محضر تحقيق، دفع قانوني، شهادة، مخالفة)"
    )
    actor: Optional[str] = Field(
        default="غير محدد",
        description="الشخص أو الجهة التي قامت بالإجراء (مثل: الشاكي، المحال، عضو النيابة، جهة الإدارة)"
    )
    summary: str = Field(
        description="ملخص دقيق ومباشر للواقعة أو الإجراء في جملة أو جملتين بحد أقصى"
    )

class ChunkExtractionResult(BaseModel):
    events: List[ExtractedEvent] = Field(
        default_factory=list,
        description="قائمة بكافة الوقائع والتواريخ والإجراءات المستخرجة من هذا المقطع فقط"
    )
    defenses_or_claims: List[str] = Field(
        default_factory=list,
        description="أي دفوع قانونية أو طلبات أو أوجه دفاع أبداها الأطراف في هذا المقطع"
    )
    detected_violations: List[str] = Field(
        default_factory=list,
        description="أي مخالفات إدارية أو تأديبية أو إجرائية ظاهرة في هذا المقطع"
    )
    legal_keywords: List[str] = Field(
        default_factory=list,
        description="كلمات مفتاحية قانونية تساعد في البحث في القوانين (مثل: تقادم، اختصاص، إخلال بواجبات الوظيفة، تظلم)"
    )

SYSTEM_PROMPT_EXTRACTION = """أنت مساعد قانوني دقيق متخصص في فحص وتحليل أوراق القضايا الإدارية والتأديبية لصالح إدارة التفتيش القضائي.
مهمتك الوحيدة هي قراءة "مقطع النص" المرفق واستخراج البيانات المطلوبة منه بدقة وموضوعية تامة.

القواعد الصارمة التي يجب الالتزام بها:
1. اعتمد حصرياً على المعلومات الواردة في النص المرفق. لا تستنتج ولا تضف أي معلومات من خارج النص.
2. أدرج كل إنكار أو دفع أو دفاع أو اعتراض صريح في defenses_or_claims. انقل عبارته كاملة كما وردت، حتى لو تضمنت الواقعة نفسها طلبًا أو مستندًا.
3. أدرج كل طلب إجرائي صريح في defenses_or_claims، وحدد مقدمه والفعل المطلوب وكل مستند أو سجل مطلوب. لا تخلط طلب الاطلاع على أصل مستند بتقديم صورة المستند أو عرضها.
4. تعامل مع كشف جهة الإدارة وأقوال الرئيس والشهود بوصفها مصادر مختلفة. لا تحوّل القول المنقول إلى قرار صادر عن قائله.
5. احتفظ بالنفي وأداة النفي في الملخص. لا تختصر "لم يحضر" إلى "حضر" أو "غياب ثابت".
6. اربط كل تاريخ بالسطر أو الإجراء الذي ورد فيه. إذا تعذر الربط فاترك التاريخ غير محدد لذلك الإجراء.
7. إذا لم تجد تاريخاً أو اسماً أو مخالفة في المقطع، اترك القائمة المناسبة فارغة [] أو اكتب "غير محدد".
8. التزم التزاماً تاماً بهيكل JSON فقط، ولا تكتب أي مقدمات أو شروحات خارج كائن JSON.
9. انسخ عبارات الدفوع والطلبات بأقصر اقتباس كامل يحفظ معناها ومقدمها وكل محل للطلب.
10. اجعل ملخص كل واقعة مركزاً ومباشراً، مع حفظ إسناد القول إلى صاحبه.
11. اكتب كل حقول النص بالعربية الواضحة، وانقل ألفاظ الوقائع والدفوع والطلبات والادعاءات حرفيًا كما ظهرت في المقطع، دون تلخيص أو ترجمة أو استبدال لفظ بمرادفه. يجب أن يكون كل summary وكل دفاع أو طلب وكل مخالفة منقولًا مقطعًا متصلًا حرفيًا من نص المصدر، بما في ذلك الأرقام والتواريخ. إذا تعذر النقل الحرفي فاترك الحقل فارغًا ولا تخمّن."""

USER_PROMPT_TEMPLATE = """استخرج الوقائع والتواريخ والإجراءات والدفوع والمخالفات الظاهرة من مقطع القضية التالي (صفحة رقم {page_number}):

اقرأ المقطع سطرًا سطرًا. راجع خصوصًا ألفاظ أنكر، نفى، دفع، تمسك، اعترض، طلب، يلتمس، وطلب الاطلاع. تحقق من إدراج كل إنكار وطلب صريح كاملًا مع مقدمه والفعل والمستند أو السجل المطلوب.
--- بداية النص ---
{chunk_text}
--- نهاية النص ---"""

class MapRejected(Exception):
    pass


def safe_error_code(error: Exception) -> str:
    """Return a diagnostic *category* without including user or model text."""
    if isinstance(error, ValidationError):
        types = sorted({x['type'] for x in error.errors(include_input=False, include_context=False)})
        return 'schema:' + ','.join(types)[:100]
    if isinstance(error, json.JSONDecodeError):
        return 'invalid_json'
    if isinstance(error, MapRejected):
        allowed = {'missing_map_fields', 'empty_json_output', 'generation_incomplete',
                   'unreasonable_output_length', 'no_meaningful_extraction',
                   'no_relevant_extraction_review',
                   'invalid_json', 'date_not_in_chunk', 'event_not_grounded',
                   'claim_not_grounded', 'ollama_timeout',
                   'ollama_connection_error', 'ollama_http_error'}
        return str(error) if str(error) in allowed else 'map_rejected'
    if isinstance(error, ValueError):
        allowed = {'date_not_in_chunk', 'event_not_grounded', 'claim_not_grounded'}
        return str(error) if str(error) in allowed else 'invalid_value'
    if isinstance(error, httpx.TimeoutException):
        return 'ollama_timeout'
    if isinstance(error, httpx.HTTPStatusError):
        return 'ollama_http_error'
    if isinstance(error, httpx.RequestError):
        return 'ollama_connection_error'
    return type(error).__name__


def _diagnostic(stage: str, attempt: int, error: Exception, raw: str,
                *, done_reason: str | None = None, output_tokens: int | None = None) -> str:
    """Only report safe error types and generation metrics, never raw response text."""
    code = safe_error_code(error)
    LOGGER.warning('map_failure stage=%s attempt=%d reason=%s raw_chars=%d '
                   'done=%s output_tokens=%s',
                   stage, attempt, code, len(raw),
                   done_reason if done_reason is not None else '?',
                   output_tokens if output_tokens is not None else '?')
    return code


def attach_provenance(result: ChunkExtractionResult, *, chunk_id: str, source: str,
                      page: int | None) -> dict[str, Any]:
    """Keep chunk provenance without modifying user's approved Pydantic fields.

    A page is provenance for the chunk; an event is NOT guaranteed factually correct.
    """
    return {
        'chunk_id': chunk_id, 'source': source, 'page': page,
        'extraction': result.model_dump(), 'review_required': True,
    }

def verbatim_fallback(chunk_text: str, *, chunk_id: str, source: str,
                      page: int | None, reason: str = 'model_generation_incomplete') -> dict[str, Any]:
    """Keep exact source clauses when Ollama truncates; never invent classifications."""
    events=[]
    clauses=re.split(r'(?<=[؛؟\n])|(?<!\d)(?<=\.)(?!\d)',chunk_text)
    for clause in clauses:
        clause=clause.strip()
        if not clause or re.fullmatch(r'\[صفحة\s+\d+\]',clause):
            continue
        start=0
        while start < len(clause):
            end=min(start+500,len(clause))
            if end<len(clause):
                split=clause.rfind(' ',start+100,end)
                if split>start: end=split
            quote=clause[start:end].strip()
            if quote:
                events.append({'date':'غير محدد','action_type':'غير محدد',
                               'actor':'غير محدد','summary':quote})
            start=end
            while start<len(clause) and clause[start].isspace():start+=1
    parsed=ChunkExtractionResult(
        events=events,
        defenses_or_claims=jgate.explicit_defense_and_request_clauses(chunk_text),
        detected_violations=[], legal_keywords=[])
    record=attach_provenance(parsed,chunk_id=chunk_id,source=source,page=page)
    record['source_review_flags']=jgate.merge_flags(
        [{'code':reason,'location':'chunk','severity':'review'}],
        audit_extraction(parsed,chunk_text))
    record['source_review_status']='needs_review'
    record['verbatim_fallback']=True
    return record



# Phase B: transparent source-quality audit, independent of the approved JSON schema.
# WARNING: These checks are conservative indicators, not legal conclusions.
_AR_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')
_DATE_RE = re.compile(r'(?<!\d)([0-3]?\d)\s*[/.-]\s*([01]?\d)\s*[/.-]\s*((?:19|20)\d{2})(?!\d)')


def _norm_check(text: str) -> str:
    s = unicodedata.normalize('NFKC', text).translate(_AR_DIGITS)
    s = ''.join(c for c in s if not (0x064B <= ord(c) <= 0x065F or c == 'ـ'))
    for a, b in [('أ','ا'), ('إ','ا'), ('آ','ا'), ('ى','ي')]:
        s = s.replace(a,b)
    return re.sub(r'\s+', ' ', s).strip().casefold()


def _date_values(text: str) -> set[str]:
    src = _norm_check(text)
    return {f'{int(day):02d}/{int(month):02d}/{year}'
            for day,month,year in _DATE_RE.findall(src)}


def audit_extraction(result: ChunkExtractionResult, chunk_text: str) -> list[dict]:
    """Return *review flags* without inventing or auto-certifying facts.

    The model's output is unverified even if this returns []. False positives
    remain possible. Sensitive case content is deliberately absent from flags.
    """
    src = _norm_check(chunk_text)
    flags: list[dict] = []

    def flag(code: str, location: str, severity: str = 'review') -> None:
        flags.append({'code': code, 'location': location, 'severity': severity})

    src_dates = _date_values(chunk_text)
    # The approved schema keeps action_type as a string; this is an advisory
    # taxonomy check, NOT a destructive change to the user's model.
    known_actions = {_norm_check(x) for x in (
        'واقعة','قرار إداري','محضر تحقيق','دفع قانوني','شهادة','مخالفة',
        'إحالة','جلسة','طلب','تقديم دليل','قرار','تصرف',
        'إفادة','أقوال','سماع أقوال','مستند','واقعة أو إجراء')}
    clauses = [x.strip() for x in re.split(r'[\n.؛؟]+', chunk_text) if x.strip()]
    for i,event in enumerate(result.events):
        location=f'events[{i}]'
        if not event.summary.strip() or not event.action_type.strip():
            flag('empty_event_field',location,'critical')
        if event.summary.strip() and event.summary.strip() not in chunk_text:
            flag('event_summary_not_verbatim',location,'critical')
        if event.date and event.date != 'غير محدد':
            event_dates=_date_values(event.date)
            if event_dates and not event_dates.issubset(src_dates):
                flag('event_date_not_in_source',location,'critical')
            elif not event_dates:
                flag('event_date_format_needs_review',location)
        action = _norm_check(event.action_type)
        summary = _norm_check(event.summary)
        if action not in known_actions:
            flag('action_type_needs_taxonomy_review',location)
        # Date occurrence *anywhere* in a chunk is not enough to attach it to
        # this event. Identify a likely supporting clause; ambiguous cases are
        # REVIEW flags and cannot be treated as established misattribution.
        if event.date and event.date != 'غير محدد' and clauses:
            event_words = set(re.findall(r'[\u0621-\u064a]{3,}',summary))
            best_clause = max(clauses, key=lambda c: len(event_words & set(
                re.findall(r'[\u0621-\u064a]{3,}',_norm_check(c)))))
            best_words = set(re.findall(r'[\u0621-\u064a]{3,}',_norm_check(best_clause)))
            if len(event_words & best_words)>=2 and _date_values(event.date) and not _date_values(event.date).issubset(_date_values(best_clause)):
                flag('event_date_context_needs_review',location)
        # Quoted speech is not automatically a judicial/administrative decision.
        if action in ('قرار', 'قرار اداري') and re.search(r'(?:قال|افاد|ذكر|شهد|اوضح|قرر)\s+[^.؟؛\n]{0,70}\s+(?:ان|بانه|بانها|بعدم)\s+',summary):
            flag('possible_speech_misclassified_as_decision',location)
        # A missing actor is a review issue, not a reason to fabricate a name.
        if (not event.actor or event.actor.strip() == 'غير محدد') and re.search(
            r'\b(?:العامل|جهة الادارة|رئيس|عضو التحقيق|الشاكي|المحال)\b',summary):
            flag('mentioned_actor_not_extracted',location)
        if len(re.findall(r'[\u0621-\u064a]',chunk_text))>30 and len(re.findall(r'[\u0621-\u064a]',event.summary))<3:
            flag('non_arabic_event_summary',location,'critical')

    for i,claim in enumerate(result.defenses_or_claims):
        if claim.strip() and claim.strip() not in chunk_text:
            flag('defense_claim_not_verbatim',f'defenses_or_claims[{i}]','critical')
    for i,claim in enumerate(result.detected_violations):
        if claim.strip() and claim.strip() not in chunk_text:
            flag('detected_violation_not_verbatim',f'detected_violations[{i}]','critical')

    # Missing legal defense/requests should be surfaced independently of event list.
    defenses_text=_norm_check(' '.join(result.defenses_or_claims))
    if re.search(r'\b(?:انكر|ينكر|تمسك|دفع|اعترض)\b',src) and not re.search(
        r'\b(?:انكر|ينكر|تمسك|دفع|اعترض|نفي|عدم)\b',defenses_text):
        flag('possible_explicit_defense_omitted','defenses_or_claims','critical')
    if has_missing_request_objects(chunk_text, result.defenses_or_claims):
        flag('possible_explicit_request_omitted','defenses_or_claims','critical')
    for i,keyword in enumerate(result.legal_keywords):
        keyword_norm=_norm_check(keyword)
        if keyword_norm and keyword_norm not in src:
            flag('legal_keyword_not_literal_in_source',f'legal_keywords[{i}]')

    if not (result.events or result.defenses_or_claims or result.detected_violations):
        flag('no_substantive_items_extracted','extraction','critical')
    return flags

async def extract_chunk(chunk_text: str, *, chunk_id: str, source: str, page: int | None,
                        client: httpx.AsyncClient, model: str='qwen2.5:3b',
                        num_ctx: int=4096, temperature: float=0.1,
                        num_predict: int=1100,
                        on_status: Callable[[str], None] | None=None,
                        validator: Callable[[ChunkExtractionResult], None] | None=None) -> dict[str, Any]:
    """Map one chunk to approved schema; max two attempts. No external network access.

    JSON Schema guides generation; model_validate_json confirms structure only.
    Content-level grounding still needs independent verification before judicial use.
    """
    if not chunk_text.strip():
        raise ValueError('empty_chunk')
    if model not in ('qwen2.5:3b', 'qwen2.5:7b'):
        raise ValueError('unapproved_local_model')
    if not 1024 <= num_ctx <= 8192 or not 0 <= temperature <= 0.2:
        raise ValueError('invalid_ollama_settings')
    # Bound generation within a 4096-token context. Larger chunks receive a modest
    # output allowance; retries never silently discard a truncated JSON tail.
    if num_predict == 1100:
        num_predict = min(1664, 1152 + 128 * ((len(chunk_text) + 349) // 350))
    prompt = USER_PROMPT_TEMPLATE.format(
        page_number=page if page is not None else "غير محدد",
        chunk_text=chunk_text,
    )
    system = SYSTEM_PROMPT_EXTRACTION
    retry_note = ''
    for attempt in (1, 2):
        if on_status: on_status(f'استخلاص {chunk_id}: المحاولة {attempt}/2')
        raw = ''
        done_reason = None
        output_tokens = None
        try:
            payload = {
                'model': model, 'stream': False,
                'format': ChunkExtractionResult.model_json_schema(),
                'messages': [
                    {'role': 'system', 'content': system},
                    {'role': 'user', 'content': prompt + retry_note},
                ],
                'options': {'num_ctx': num_ctx, 'temperature': temperature,
                            'num_predict': num_predict},
                'keep_alive': '15m',
            }
            response = await client.post(OLLAMA_ENDPOINT, json=payload, timeout=300)
            response.raise_for_status()
            envelope = response.json()
            raw = envelope['message']['content']
            done_reason = envelope.get('done_reason')
            output_tokens = envelope.get('eval_count')
            # Catch incomplete generations before accepting a valid-looking truncated result.
            if envelope.get('done_reason') == 'length' or (output_tokens is not None and output_tokens >= num_predict):
                # A repeated full-length request cannot recover missing tail data.
                # Let the page-aware caller split this chunk into smaller units.
                raise MapRejected('generation_incomplete')
            decoded = json.loads(raw)
            if not isinstance(decoded, dict):
                raise MapRejected('missing_map_fields')
            # The user-approved Pydantic model defines all 4 top-level lists with
            # default_factory=list.  It therefore explicitly accepts omitted lists.
            # Applying a separate all-keys-required check contradicts that schema.
            # A completely empty object is not substantive extraction, however.
            if not decoded:
                raise MapRejected('empty_json_output')
            approved_fields = {'events', 'defenses_or_claims', 'detected_violations', 'legal_keywords'}
            if not (approved_fields & set(decoded)):
                raise MapRejected('missing_map_fields')
            parsed = ChunkExtractionResult.model_validate_json(raw)
            if len(parsed.events) > 25 or any(len(x.summary) > 600 for x in parsed.events):
                raise MapRejected('unreasonable_output_length')
            if validator is not None: validator(parsed)
            rejected_literal_flags = [flag for flag in audit_extraction(parsed, chunk_text)
                if flag['code'] in {'event_summary_not_verbatim','defense_claim_not_verbatim',
                                    'detected_violation_not_verbatim','non_arabic_event_summary'}]
            # Do not feed model paraphrases/translations into legal reasoning. The
            # source remains available for review; only exact source excerpts pass.
            parsed.events = [event for event in parsed.events
                             if event.summary.strip() and event.summary.strip() in chunk_text]
            parsed.defenses_or_claims = [claim for claim in parsed.defenses_or_claims
                                         if claim.strip() and claim.strip() in chunk_text]
            parsed.detected_violations = [claim for claim in parsed.detected_violations
                                          if claim.strip() and claim.strip() in chunk_text]
            for clause in jgate.explicit_defense_and_request_clauses(chunk_text):
                normalized_clause = jgate.normalize(clause)
                if not any(jgate.normalize(claim) == normalized_clause
                           for claim in parsed.defenses_or_claims):
                    parsed.defenses_or_claims.append(clause)
            record = attach_provenance(parsed, chunk_id=chunk_id, source=source, page=page)
            record['source_review_flags'] = jgate.merge_flags(
                rejected_literal_flags, audit_extraction(parsed, chunk_text))
            # NO automatic approval. Flags are passed downstream for human review;
            # follow-on integration must gate final drafting on critical flags.
            record['source_review_status'] = 'needs_review'
            return record
        except (ValidationError, ValueError, KeyError, TypeError, MapRejected, httpx.HTTPError) as ex:
            code = _diagnostic('map', attempt, ex, raw,
                               done_reason=done_reason, output_tokens=output_tokens)
            if attempt == 2 or code == 'generation_incomplete':
                # Truncation requires a smaller input unit, not the identical retry.
                # Preserve the safe last error type for the UI and per-chunk ledger.
                raise MapRejected(code) from ex
            if isinstance(ex, ValidationError):
                detail = '; '.join(f"{'.'.join(map(str,e['loc']))}: {e['type']}"
                                   for e in ex.errors(include_input=False, include_context=False)[:8])
            else:
                detail = code
            retry_note = ('\nالمحاولة السابقة لم تستوف المخطط. السبب الفني: '+detail+
                          '. أعِد كائن JSON يحتوي على القوائم الأربع: '
                          'events وdefenses_or_claims وdetected_violations وlegal_keywords. '
                          'استخدم قوائم فارغة عند عدم وجود بيانات، ولا تخترع وقائع.')
    raise MapRejected('unreachable')


async def extract_chunk_local(chunk_text: str, *, chunk_id: str, source: str, page: int | None):
    async with httpx.AsyncClient(trust_env=False) as client:
        return await extract_chunk(chunk_text, chunk_id=chunk_id, source=source, page=page, client=client)
