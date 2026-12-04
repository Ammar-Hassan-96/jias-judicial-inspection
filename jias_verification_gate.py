# -*- coding: utf-8 -*-
"""Local conservative Map audit, never a judicial correctness certificate.

Works with the user's original Pydantic schema; does not alter it. It raises no
hallucination claims based on lexical mismatch: uncertainty goes to review.
No I/O, networking, or source text in diagnostic flags.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
import re
from typing import NamedTuple
import unicodedata

_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')
_DATE = re.compile(r'(?<!\d)([0-3]?\d)\s*[/.-]\s*([01]?\d)\s*[/.-]\s*((?:19|20)\d{2})(?!\d)')
_WORDS = re.compile(r'[\u0621-\u064a]{3,}')
_GENERIC = {'انه','انها','الذي','التي','بشأن','بشان','حيث','وقد','بذلك','فيها','عليه',
            'بالنسبة','المذكور','المذكورة','وايضا','موضوع','الماثل','المقطع',
            'قبل','بعد','استنادا','خلال','بموجب','بشأنها','وقائع','واقعه'}
_NEG = re.compile(r'(?<!\w)(?:لم|لن|لا|ليس|ليست|دون|عدم|غير)(?!\w)')
_DEFENSE = re.compile(r'(?<!\w)(?:انكر|ينكر|تمسك|دفع|اعترض|نفي|نفى|نفى|احتج)(?!\w)')
_SPEECH = re.compile(r'(?<!\w)(?:قرر|قال|ذكر|افاد|شهد|اوضح)\s+[^.؟؛\n]{0,100}?(?:\s+ان\s+|\s+بان\s+|\s+بان\s+\w+)')
_REQUESTER_ROLE = (r'جه[هة] الادار[هة]|عضو التحقيق|لجن[هة] التحقيق|الرئيس المباشر|'
                   r'المحقق|العامل|الموظف|المحال|المتهم|الشاكي|الشاهد|المدعي عليه|المدعي')
_REQUESTER = re.compile(rf'(?<!\w)و?(?P<role>{_REQUESTER_ROLE})(?!\w)'
                        r'(?:\s*[«"](?P<name>[^»"\n]+)[»"])?')
_REQUEST = re.compile(
    r'(?<!\w)[وف]?(?:طلب(?:ا|ت|وا)?|يطلب|يلتمس|التمس(?:ت|وا)?|التماس)(?!\w)\s+'
    rf'(?:(?P<requester>(?:{_REQUESTER_ROLE})(?!\w)(?:\s*[«"][^»"\n]+[»"])?)(?:\s+))?'
    r'(?:تمكين\w*\s+من\s+)?(?:ل)?'
    r'(?P<action>(?:ال)?(?:اطلاع|معاين[هة]|مراجع[هة]|تقديم|احضار|موافاه|ضم|استيفاء|سماع|استماع))(?!\w)'
)
_REQUEST_NEGATION = re.compile(
    r'(?<!\w)[وف]?(?:لم|لن|لا|ما|رفض|انكر|دون)\s+(?:قد\s+)?$|'
    r'(?<!\w)(?:لم|لن|لا|ما)\s+(?:يتضمن|يقدم|يطلب|يذكر|يثبت|يرد)\s+[^،؛.؟]{0,35}\s*$')
_REQUESTER_ADJUNCT = re.compile(r'(?<!\w)(?:امام|الي|من|لدي|عند|اليه|بمعرفه)\s+$')
_TRAILING_REQUESTER = re.compile(rf'\s+[وف](?:{_REQUESTER_ROLE})(?!\w)(?:\s*[«"][^»"\n]+[»"])?\s*$')
_OBJECT_HEAD = r'(?:ال)?(?:اصل|صور[هة]|نسخ[هة]|سجل|سجلات|دفتر|دفاتر|كشف|كشوف|مستند|مستندات|وثيق[هة]|وثائق|محضر|ملف|بيان|شهاد[هة]|شاهد|شهود|دليل)(?!\w)'
_COORDINATE_OBJECT = re.compile(rf'(?:[,،]\s*و?\s*|\s+و\s*)(?={_OBJECT_HEAD})')
_END_OBJECT = re.compile(rf'[,،](?!\s*و?\s*{_OBJECT_HEAD})|'
                         r'\s+(?:و?لكن|و?دون|و?بدون|[وف]?(?:ليس|لم|لا|لن)|لدي|عند|امام|'
                         r'الذي|التي|و(?:ذكر|قال|اضاف|افاد|اوضح))(?!\w)')
_OBJECT_TOKEN = re.compile(r'[«"](?P<quoted>[^»"\n]+)[»"]|(?P<word>[\u0621-\u064a]{3,}|\d+)')
_OBJECT_ALIASES = {'دفتر': 'سجل', 'قيده': 'قيد', 'قيدها': 'قيد', 'تسجيل': 'قيد',
                   'تسجيله': 'قيد', 'تسجيلها': 'قيد', 'نسخه': 'صوره', 'طلبه': 'طلب', 'طلبها': 'طلب'}
_OBJECT_GLUE = {'علي', 'عن', 'من', 'الي', 'في', 'له', 'لها', 'هذا', 'هذه', 'خاص', 'خاصه'}
_ACTION_ALIASES = {'معاينه': 'اطلاع', 'مراجعه': 'اطلاع', 'احضار': 'تقديم',
                   'موافاه': 'تقديم', 'استماع': 'سماع'}
_POLARITY_ACTIONS = {
    'حضر': 'حضور',
    'قدم': 'تقديم',
    'ثبت': 'ثبوت',
    'تضمن': 'تضمين',
    'وافق': 'موافقة',
    'صدر': 'صدور',
    'اعتمد': 'اعتماد',
    'حصل': 'حصول',
}
_NEGATED_ACTIONS = re.compile(
    r'(?<!\w)(?:لم|لن|لا|ليس|ليست)\s+(?:ي|ت)?(' +
    '|'.join(map(re.escape, _POLARITY_ACTIONS)) + r')(?!\w)')


def _explicit_polarity_conflict(claim: str, source: str) -> bool:
    claim_text = normalize(claim)
    source_text = normalize(source)
    claim_negated = {_POLARITY_ACTIONS[match] for match in _NEGATED_ACTIONS.findall(claim_text)}
    source_negated = {_POLARITY_ACTIONS[match] for match in _NEGATED_ACTIONS.findall(source_text)}
    for verb, concept in _POLARITY_ACTIONS.items():
        positive_pattern = rf'(?<!لم )(?<!لن )(?<!لا )(?<!ليس )(?<!\w)(?:ي|ت)?{verb}(?!\w)'
        claim_positive = bool(re.search(positive_pattern, claim_text))
        source_positive = bool(re.search(positive_pattern, source_text))
        if concept in claim_negated and source_positive:
            return True
        if concept in source_negated and claim_positive:
            return True
    return False


class RequestObject(NamedTuple):
    role: str
    name: str
    action: str
    head: str
    terms: frozenset[str]


def normalize(text: str) -> str:
    s = unicodedata.normalize('NFKC', text or '').translate(_DIGITS)
    s = re.sub(r'[\u064b-\u065f\u0670\u0640]', '', s)
    for old,new in [('أ','ا'),('إ','ا'),('آ','ا'),('ى','ي'),('ؤ','و'),('ئ','ي'),('ة','ه')]:
        s=s.replace(old,new)
    return re.sub(r'\s+',' ',s).strip()


def date_mentions(text: str) -> set[str]:
    out=set()
    for d,m,y in _DATE.findall(normalize(text)):
        try: out.add(date(int(y),int(m),int(d)).isoformat())
        except ValueError: continue
    return out


def terms(text: str) -> set[str]:
    out=set()
    for x in _WORDS.findall(normalize(text)):
        if x not in _GENERIC:
            out.add(x)
            if x.startswith('وال') and len(x)>6:out.add(x[3:])
            elif x.startswith('ال') and len(x)>5:out.add(x[2:])
    return out


def source_clauses(text: str) -> list[str]:
    return [x.strip() for x in re.split(r'[\n؛؟]|(?<!\d)\.(?!\d)', text) if x.strip()]


def explicit_defense_and_request_clauses(text: str) -> list[str]:
    """Preserve source clauses carrying explicit defense or request cues verbatim."""
    selected = []
    seen = set()
    for clause in source_clauses(text):
        normalized = normalize(clause)
        if (_DEFENSE.search(normalized) or _request_objects(clause)) and normalized not in seen:
            selected.append(clause)
            seen.add(normalized)
    return selected


def best_span(claim: str, source: str) -> tuple[str, float]:
    key=terms(claim)
    if not key:return '',0.0
    segments=source_clauses(source)
    if not segments:return '',0.0
    best=max(segments,key=lambda s:len(terms(s)&key))
    return best, len(terms(best)&key)/len(key)


def _requester_identity(actor) -> tuple[str, str]:
    if actor is None:
        return '', ''
    role = {'المحقق': 'عضو التحقيق', 'الموظف': 'العامل'}.get(actor['role'], actor['role'])
    return role, (actor['name'] or '').strip()


def _request_objects(text: str) -> list[RequestObject]:
    requests = []
    for clause in source_clauses(text):
        clause = normalize(clause)
        cues = list(_REQUEST.finditer(clause))
        actor = None
        preceding = 0
        for i, cue in enumerate(cues):
            prefix = clause[preceding:cue.start()]
            preceding = cue.end()
            if _REQUEST_NEGATION.search(prefix):
                continue
            if cue['requester']:
                actor = _REQUESTER.match(cue['requester'])
            else:
                # A comma can continue the preceding speaker's statement. For later
                # requests, only a new subject near the verb overrides that speaker.
                candidates = [candidate for candidate in _REQUESTER.finditer(prefix)
                              if not _REQUESTER_ADJUNCT.search(prefix[:candidate.start()])]
                if candidates and (i == 0 or not prefix[candidates[-1].end():].strip(' ،,')):
                    actor = candidates[-1]
            action = cue['action'].removeprefix('ال')
            action = _ACTION_ALIASES.get(action, action)
            stop = cues[i+1].start() if i+1 < len(cues) else len(clause)
            target = clause[cue.end():stop]
            if i+1 < len(cues):
                target = _TRAILING_REQUESTER.sub('', target)
            target = _END_OBJECT.split(target, maxsplit=1)[0].strip()
            target = re.sub(r'^(?:علي|عن|من)\s+|^ب(?=(?:ال)?(?:اصل|سجل|كشف|صور[هة]|نسخ[هة]))', '', target)
            role, name = _requester_identity(actor)
            for part in _COORDINATE_OBJECT.split(target):
                words = [f'«{token["quoted"]}»' if token['quoted'] else token['word'].removeprefix('ال')
                         for token in _OBJECT_TOKEN.finditer(part)]
                words = [_OBJECT_ALIASES.get(word, word) for word in words if word not in _OBJECT_GLUE]
                requests.append(RequestObject(role, name, action, words[0] if words else '', frozenset(words)))
    return requests


def has_missing_request_objects(source_text: str, claims: list[str]) -> bool:
    """Compare each explicit request to a claim for that speaker, verb and object.

    Coordination and paraphrases are recognized for common procedural terms.
    This is a conservative review check, not unrestricted Arabic coreference.
    """
    expected = _request_objects(source_text)
    if not expected:
        return False
    extracted = [request for claim in claims for request in _request_objects(claim)]
    names_by_role = defaultdict(set)
    for match in _REQUESTER.finditer(normalize(source_text)):
        role, name = _requester_identity(match)
        if name:
            names_by_role[role].add(name)

    def covers(need: RequestObject, claim: RequestObject) -> bool:
        if need.action != claim.action or (need.head and need.head != claim.head):
            return False
        if not need.terms.issubset(claim.terms):
            return False
        if need.role and need.role != claim.role:
            return False
        if need.name and claim.name:
            return need.name == claim.name
        return not need.name or len(names_by_role[need.role]) == 1

    return any(not any(covers(need, claim) for claim in extracted) for need in expected)


def audit_chunk(result, source_text: str) -> list[dict]:
    """Flags codes and JSON locations only, no sensitive excerpt.

    A flag of severity=critical means automated drafting must be withheld until
    independent inspection; it DOES NOT mean the text is certainly false.
    """
    flags=[]
    def add(code,location,severity='review'):
        item={'code':code,'location':location,'severity':severity}
        if item not in flags: flags.append(item)
    all_dates=date_mentions(source_text)
    src=normalize(source_text)
    defenses=normalize(' '.join(result.defenses_or_claims))
    for i,event in enumerate(result.events):
        where=f'events[{i}]'
        summary=normalize(event.summary)
        if not summary or not normalize(event.action_type):
            add('blank_event',where,'critical')
            continue
        if event.date and event.date != 'غير محدد':
            dates=date_mentions(event.date)
            if not dates:
                add('date_format_unrecognized',where)
            elif not dates.issubset(all_dates):
                add('event_date_not_in_source',where,'critical')
        span,ratio=best_span(summary,source_text)
        if ratio < .34:
            add('source_anchor_uncertain',where)
        else:
            candidate=normalize(span)
            # Negation must be checked locally, not against the whole page.
            if ratio >= .64 and bool(_NEG.search(summary)) != bool(_NEG.search(candidate)):
                add('possible_polarity_conflict',where,
                    'critical' if _explicit_polarity_conflict(summary,candidate) else 'review')
            if event.date and event.date!='غير محدد' and date_mentions(event.date):
                if not date_mentions(event.date).issubset(date_mentions(candidate)):
                    add('event_date_context_uncertain',where)
        action=normalize(event.action_type)
        if action in {'قرار','قرار اداري'} and _SPEECH.search(summary) and not re.search(
            r'(?:تكليف|مخاطبه|استيفاء|استدعاء|احاله|تاجيل|ندب|طلب|صرف|حفظ)',summary):
            add('possible_speech_classified_as_decision',where)
        if (not event.actor or event.actor.strip()=='غير محدد') and re.search(
            r'(?:جهة الاداره|عضو التحقيق|العامل|الرئيس المباشر|الشاكي|المحال)', summary):
            add('mentioned_actor_missing',where)
    if _DEFENSE.search(src) and not _DEFENSE.search(defenses):
        add('possible_defense_omitted','defenses_or_claims','critical')
    if has_missing_request_objects(source_text, result.defenses_or_claims):
        add('possible_request_omitted','defenses_or_claims','critical')
    # Generic keyword guesses in the approved prompt must not become legal facts.
    for i,value in enumerate(result.legal_keywords):
        word=normalize(value)
        if word and word not in src:
            add('unsupported_legal_keyword',f'legal_keywords[{i}]',
                'critical' if word in {'حفظ','تقادم'} else 'review')
    if not (result.events or result.defenses_or_claims or result.detected_violations):
        add('no_substantive_extraction','extraction','critical')
    return flags


def merge_flags(*collections) -> list[dict]:
    result=[];used=set()
    for coll in collections:
        for flag in coll or []:
            key=(flag.get('code'),flag.get('location'),flag.get('severity'))
            if key in used:continue
            used.add(key)
            result.append({'code':str(flag.get('code','unknown')),
                           'location':str(flag.get('location','extraction')),
                           'severity':'critical' if flag.get('severity')=='critical' else 'review'})
    return result


def candidates_for_batch(items: list[dict], refs: list[dict], limit: int=2) -> list[dict]:
    """Lexical safety filter, not a legal applicability verifier.

    If no refs match at least two meaningful terms, return [] instead of
    injecting the first unrelated references in every reasoning batch.
    """
    words=set().union(*(terms(x.get('text','')) for x in items)) if items else set()
    ranked=[]
    for ref in refs:
        matches=words & terms(ref.get('text',''))
        if len(matches)>=2:
            ranked.append((len(matches), ref.get('id',''), ref))
    ranked.sort(key=lambda entry:(-entry[0],entry[1]))
    return [ref for _,_,ref in ranked[:limit]]
