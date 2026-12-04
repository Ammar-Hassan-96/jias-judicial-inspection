"""Experimental source-grounded inspection. No I/O or model calls in this module."""
import re
from datetime import date
import inspection_engine as ie

ROLES=('إحالة','ورود','جلسة تحقيق','تصرف','واقعة أو فترة محل التحقيق','إجازة أو مانع','تاريخ آخر غير مصنف')
# Prefer the nearest explicit anchor, not the earliest date in a paragraph.
ANCHORS=(('واقعة أو فترة محل التحقيق',r'خلال الفترة|الفترة من|الفترة محل|انقطاع|غياب|ارتكاب|وقعت|واقعة|من يوم|حتى|إلى يوم'),('إجازة أو مانع',r'إجازة|عطلة|مأمورية|تكليف انتخابي'),('جلسة تحقيق',r'بجلسة|لجلسة|جلسة|محضر تحقيق|استمع|سماع|أرفق|أثبت'),('إحالة',r'أحيلت?|احيلت?|إحالة|إحالتها'),('ورود',r'وردت?|ورود|تسلم|تسلّم'),('تصرف',r'التصرف|تصرف|انتهى|انتهت|حفظ القضية|أحال القضية|أحالها للمحاكمة'))
# An inferred date role is NOT a verified investigative event.
# Keep inference for navigation only; span calculations require explicit verified metadata.
_DATE_CUES = (
    ('تصرف', re.compile(r'(?:تاريخ\s+التصرف\s+(?:النهائي)?|(?:تم|جرى|صدر)\s+(?:ال)?تصرف|قرار\s+(?:ب(?:ال)?|ال)?(?:حفظ|تصرف)|تم\s+حفظ\s+القضية)')),
    ('ورود', re.compile(r'(?:وردت?|ورود|تسل[ّ]?م(?:ت)?(?:\s+الأوراق)?)')),
    ('إحالة', re.compile(r'(?:أحيلت?|احيلت?|إحالة|إحالتها)')),
    ('جلسة تحقيق', re.compile(r'(?:بجلسة|لجلسة|جلسة\s+تحقيق|محضر\s+تحقيق|سماع\s+ال(?:شاهد|شهود|شاكي))')),
    ('إجازة أو مانع', re.compile(r'(?:إجازة|عطلة|مأمورية|تكليف\s+انتخابي)')),
    ('واقعة أو فترة محل التحقيق', re.compile(r'(?:الفترة\s+من|خلال\s+الفترة|واقعة|غياب|انقطاع|ارتكاب)')),
)
_NEGATED_EVENT = re.compile(r'(?:لم|لن|لا|ليس|دون|غير|عدم)\s+(?:(?:ي|ت|ن|أ)?\S+\s+){0,3}(?:يصدر|يتم|يجر|يثبت|يتسلم|تتسلم|يقع|يقدم|يُصدر|صدور|إصدار|وجود|تصرف|حفظ|إحالة|إحالته|اعتماد)')
_PERIOD_CONNECTOR = re.compile(r'^\s*(?:حتى|إلى|الى|وحتى|وإلى|و)\s*$')
_START_KINDS = {'تسلم العضو','تسلم الأوراق'}
_END_KINDS = {'تصرف نهائي','تاريخ التصرف النهائي'}

def _date_role(prefix: str, suffix: str, prior_role: str|None, connector: str) -> str:
    if prior_role in ('إجازة أو مانع','واقعة أو فترة محل التحقيق') and _PERIOD_CONNECTOR.fullmatch(connector):
        return prior_role
    # Consider only the local clause. Avoid scanning unrelated sentences/older dates.
    local = re.split(r'[\n؛؟]|(?<!\d)\.(?!\d)', prefix)[-1][-100:]
    hits = []
    for role, pattern in _DATE_CUES:
        for match in pattern.finditer(local):
            hits.append((match.start(),match.end(),role))
    if hits:
        _, start_end, role = max(hits,key=lambda t:(t[0],t[1]))
        nearby=local[max(0,start_end-75):]
        if role in ('تصرف','إحالة','ورود') and _NEGATED_EVENT.search(nearby):
            return 'تاريخ آخر غير مصنف'
        return role
    # A date-first sentence may identify its type immediately afterwards.
    after=suffix.lstrip(' ،:؛.-')[:60]
    for role, pattern in _DATE_CUES:
        m=pattern.match(after)
        if m:
            return 'تاريخ آخر غير مصنف' if _NEGATED_EVENT.search(after[:65]) else role
    return 'تاريخ آخر غير مصنف'

def _coerce_event_date(value):
    converter=getattr(ie,'_coerce_date',None)
    if converter:
        return converter(value)
    if isinstance(value,date):return value
    values=ie.dates(str(value)) if value is not None else []
    return values[0] if len(values)==1 else None

def dated_events(items):
    """Display date mentions and calculate spans from verified endpoints only."""
    rows=[]
    verified_start=[]; verified_end=[]
    case_ids={str(e['case_id']) for e in items if e.get('case_id') not in (None,'')}
    for e in items:
        text=str(e.get('text') or '').translate(ie.DIGITS)
        prev_end=0; last_role=None
        seen_dates=set()
        seen_mentions=set()
        certified=e.get('date_verified') is True
        event_date=_coerce_event_date(e.get('event_date')) if certified else None
        structured_dates={dt for value in e.get('dates') or [] if (dt := _coerce_event_date(value)) is not None}
        evidence_dates=structured_dates | set(ie.dates(text))
        if certified and _NEGATED_EVENT.search(text):
            # A metadata flag cannot override an explicit negation in its own record.
            certified=False
        if certified and event_date not in evidence_dates:
            certified=False
        event_kind=e.get('date_kind') if certified else None
        for m in ie.DATE_RE.finditer(text):
            found=ie.dates(m.group())
            if not found:continue
            dt=found[0]
            role=_date_role(text[max(0,m.start()-110):m.start()],text[m.end():m.end()+85],last_role,text[prev_end:m.start()])
            if certified and dt==event_date:
                if event_kind in _START_KINDS:role='ورود'
                if event_kind in _END_KINDS:role='تصرف'
            if (dt,role) not in seen_mentions:
                rows.append({'date_obj':dt,'role':role,'event':e['text'],'source':f"[{e['id']}] {ie.locator(e)}",
                             'evidence_id':e['id'],'gap':None,
                             'date_verified':bool(certified and dt==event_date),
                             'date_kind':event_kind if certified and dt==event_date else None})
                seen_mentions.add((dt,role))
            seen_dates.add(dt);last_role=role;prev_end=m.end()
        # A model date can be present in the structured extraction alone. It
        # remains a mention unless independently verified against the source.
        for dt in sorted(structured_dates-seen_dates):
            verified=certified and dt==event_date
            role='تاريخ آخر غير مصنف'
            if verified and event_kind in _START_KINDS:role='ورود'
            if verified and event_kind in _END_KINDS:role='تصرف'
            rows.append({'date_obj':dt,'role':role,'event':e['text'],
                         'source':f"[{e['id']}] {ie.locator(e)}",'evidence_id':e['id'],
                         'gap':None,'date_verified':verified,'date_kind':event_kind if verified else None})
        if certified and event_kind in _START_KINDS:
            verified_start.append((e['id'],event_date))
        if certified and event_kind in _END_KINDS:
            verified_end.append((e['id'],event_date))
    rows.sort(key=lambda r:(r['date_obj'],r['evidence_id']))
    procedures=[r for r in rows if r['role'] in ('إحالة','ورود','جلسة تحقيق','تصرف')]
    previous=None
    for r in procedures:
        r['gap']=(r['date_obj']-previous).days if previous is not None else None
        previous=r['date_obj']
    span=None
    if (len(case_ids)<=1 and len(verified_start)==len(verified_end)==1
            and verified_start[0][1]<=verified_end[0][1]):
        first=verified_start[0][1]; last=verified_end[0][1]
        span={'start':first.strftime('%d/%m/%Y'),'end':last.strftime('%d/%m/%Y'),
              'days':(last-first).days}
    def clean(r):return {**{k:v for k,v in r.items() if k!='date_obj'},'date':r['date_obj'].strftime('%d/%m/%Y')}
    proc_ids={id(r) for r in procedures}
    return [clean(r) for r in procedures], [clean(r) for r in rows if id(r) not in proc_ids], span

# Match only content with specific topical overlap; no scores for broad legal boilerplate.
STOP=set('قضيه القضايا التحقيق تحقيق اجراء اجراءات الاجراءات عضو العضو النيابه النيابة قانون القانون وفقا مدي مدى يكون يتعين يلزم ذلك التي الذي هذه هذا حيث قبل بعد خلال الفحص فحص الماخذ ماخذ ثابت ثبوت الوقائع الواقعه الواقعة الادله الأدلة الاوراق الأوراق الموضوع الموضوعي التصرف النهائي متابعه متابعة مراجعة بحضور حاله ظروف اتخاذ المتخذه كفايه كفاية بحث على علي حضور عدم دون مجرد ممتد دليل دليلا بذاته افتراضي افتراضيه'.split())
def terms(text,normalize,tokenize):
    t=normalize(text)
    for pattern,word in ((r'استدع[اىيي]?ء?|استدع[ىيت]','استدعا'),(r'الشهود|الشاهد|شهود|شاهد','شاهد'),(r'سماع|استمع|يسمع','سماع'),(r'التأجيل|التاجيل|تاجيلات|تاجل|تاجيل','تاجيل')):
        t=re.sub(pattern,word,t)
    return set(tokenize(t))-set(tokenize(' '.join(STOP)))
def retrieve(conn,items,normalize,tokenize,incident_date):
    """Use the same conservative reference/date gate as inspection_engine.
    Retrieval is a candidate list, not authorization to cite a legal rule.
    """
    return ie.source_refs(conn,items,normalize,tokenize,incident_date)

# Strict typed output contracts; format receives the generated JSON Schema.
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

TYPES=('إجرائي','موضوعي','مستندي','تصرف','غير محدد')
POSITIONS=('ثبوت','نفي أو دفاع','تعارض','محايد','غير محدد')
ShortText=Annotated[str,StringConstraints(min_length=12,max_length=1800,strip_whitespace=True)]
class StrictOutput(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
class Fact(StrictOutput):
    id: str
    kind: Literal['إجرائي','موضوعي','مستندي','تصرف','غير محدد']
    position: Literal['ثبوت','نفي أو دفاع','تعارض','محايد','غير محدد']
    quote: Annotated[str,StringConstraints(min_length=5,max_length=550,strip_whitespace=True)]
class FactOutput(StrictOutput):
    facts: list[Fact]
class Issue(StrictOutput):
    heading: ShortText
    evidence_ids: list[str]=Field(min_length=1,max_length=14)
    reference_ids: list[str]=Field(max_length=4)
    procedural: ShortText
    substantive: ShortText
    review: ShortText
    counterpoint: ShortText
    opinion: ShortText
class IssueOutput(StrictOutput):
    issues: list[Issue]=Field(min_length=1,max_length=5)
FACT_SCHEMA=FactOutput.model_json_schema()
ISSUE_SCHEMA=IssueOutput.model_json_schema()

def context_budget(instruction,prompt,schema,ctx,requested):
    # Heuristic, not an exact Qwen tokenizer. Reserve overhead and refuse tight fits.
    import json, math
    estimate=math.ceil(len((instruction+prompt).encode('utf-8'))/2)+math.ceil(len(json.dumps(schema,ensure_ascii=False).encode('utf-8'))/3)+512
    available=ctx-estimate
    if available<requested: raise ValueError('context_budget')
    return estimate,requested

_DEFENSE_CUE=re.compile(r'(?:أنكر|انكر|إنكار|الإنكار|نفى\s+الاتهام|دفع\s+بأن|تمسك\s+بدفاع|قدم\s+دفعا|طلب\s+الاطلاع)')
_NO_PROOF_CUE=re.compile(r'(?:لم\s+يثبت|لم\s+تثبت|لا\s+دليل|دون\s+ثبوت|لم\s+يصدر\s+قرار|لم\s+يتم\s+التصرف)')
_CONCESSION_CUE=re.compile(r'(?:أقر\s+(?:العامل|الموظف|المحال)\s+ب(?:ال|أنه)|اعترف\s+(?:العامل|الموظف|المحال))')

def validate_facts(data,items):
    """Exact quote/ID checks, plus narrow conflict guards. Not legal approval."""
    if not isinstance(data,dict) or not isinstance(data.get('facts'),list):raise ValueError('facts structure')
    lookup={e['id']:e for e in items};rows=[];seen=set()
    for r in data['facts']:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or r['id'] not in lookup or r['id'] in seen:
            raise ValueError('facts evidence ids')
        if r.get('kind') not in TYPES or r.get('position') not in POSITIONS:
            raise ValueError('facts classification')
        q=r.get('quote');e=lookup[r['id']]
        if not isinstance(q,str) or len(q.strip())<5 or q.strip() not in e['text']:
            raise ValueError('facts quote not exact')
        snippet=q.strip()
        if r['position']=='ثبوت' and (_DEFENSE_CUE.search(snippet) or _NO_PROOF_CUE.search(snippet)
                                     or str(e.get('action_type','')).startswith('دفع')):
            raise ValueError('facts_polarity_conflict')
        if r['position']=='نفي أو دفاع' and _CONCESSION_CUE.search(snippet):
            raise ValueError('facts_polarity_conflict')
        if r['kind']=='تصرف' and _NO_PROOF_CUE.search(snippet):
            raise ValueError('facts_kind_conflict')
        seen.add(r['id']);rows.append({'id':r['id'],'kind':r['kind'],'position':r['position'],
             'quote':snippet,'source':ie.locator(e),'review_required':True,
             'verification_scope':'quote_and_explicit_conflict_screen_only'})
    if seen!=set(lookup):raise ValueError('facts coverage')
    return rows

# Use existing phase 2 renderer and validation, but explicitly separate date roles and
# avoid asserting that a valid JSON schema proves correctness.
def compose(items,facts,refs,template,failed,warnings,ref_no,title,kind,issues):
    out=ie.compose_phase2(items,[],refs,template,failed,warnings,ref_no,title,kind,issues)
    proc,other,span=dated_events(items)
    out.update(timeline_rows=proc,other_date_rows=other,investigation_span=span,
               fact_rows=facts,engine_version='phase3.1-phaseE-review')
    out.setdefault('review_notes',[]).append(
       'تصنيف التواريخ استرشادي فقط. لا تُحسب مدة التحقيق دون توثيق مستقل لتسلم الأوراق والتصرف النهائي.')
    if not span:
        out['review_notes'].append('لم يثبت تاريخا التسلم والتصرف النهائي على نحو يسمح بحساب مدة التحقيق.')
    if not refs:
        out['review_notes'].append('لم يُسترجع من محتوى المكتبة القانونية المودع مرجع مطابق قابل للتحقق؛ لا يعني ذلك انتفاء مرجع خارج المكتبة.')
    coverage={eid for issue in issues for eid in issue.get('evidence_ids',[])}
    missing={e['id'] for e in items}-coverage
    if failed or not issues or missing:
        out['procedural']='لا يوجد تحليل إجرائي مكتمل قابل للاعتماد؛ راجع سجل النواقص.'
        out['substantive']='لا يوجد تحليل موضوعي مكتمل قابل للاعتماد؛ يلزم مراجعة الأدلة والدفوع.'
        out['draft_memo']='التحليل غير مكتمل — حُجب إصدار مشروع المذكرة؛ راجع المقاطع ومسائل الفحص المتعثرة.'
        out['analysis_status']='preliminary'
        out['draft_ready']=False
    else:
        out['draft_ready']=False  # A full structural pass is NOT judicial approval.
    return out

# Phase 3.2: separate evidence mapping and drafting contracts.
class EvidenceLink(StrictOutput):
    id: str
    role: Literal['ثبوت','نفي أو دفاع','تعارض','محايد','غير محدد']
    related_ids: list[str] = Field(max_length=12)
    note: ShortText
class EvidenceOutput(StrictOutput):
    evidence: list[EvidenceLink]
class DraftOutput(StrictOutput):
    paragraphs: list[ShortText] = Field(min_length=3,max_length=8)
    opinion: ShortText
    proposed_action: ShortText
EVIDENCE_SCHEMA=EvidenceOutput.model_json_schema()
DRAFT_SCHEMA=DraftOutput.model_json_schema()
def validate_evidence(data,items):
    if not isinstance(data,dict) or not isinstance(data.get('evidence'),list):raise ValueError('evidence structure')
    by_id={e['id']:e for e in items}; known=set(by_id);seen=set()
    for r in data['evidence']:
        if not isinstance(r,dict) or r.get('id') not in known or r['id'] in seen:
            raise ValueError('evidence')
        related=r.get('related_ids')
        if not isinstance(related,list) or len(related)!=len(set(related)) or r['id'] in related or not set(related)<=known:
            raise ValueError('evidence_relations')
        note=r.get('note')
        if not isinstance(note,str) or not ie.ARABIC.search(note) or ie.CJK.search(note):
            raise ValueError('language/length')
        linked=by_id[r['id']]
        if not set(ie.dates(note)) <= set(ie.dates(linked['text'])):
            raise ValueError('date_not_in_referenced_evidence')
        if r.get('role')=='ثبوت' and (_DEFENSE_CUE.search(linked['text'])
                   or str(linked.get('action_type','')).startswith('دفع')):
            raise ValueError('evidence_polarity_conflict')
        seen.add(r['id'])
    if seen!=known:raise ValueError('facts coverage')
    return data['evidence']

def validate_draft(data,items):
    """Fail closed on clear omission/unsupported conclusions, never certify semantics."""
    if not isinstance(data,dict) or not isinstance(data.get('paragraphs'),list):raise ValueError('draft structure')
    pieces=[*data['paragraphs'],data.get('opinion'),data.get('proposed_action')]
    if any(not isinstance(x,str) for x in pieces):raise ValueError('draft structure')
    allowed=set(ie.dates(' '.join(e['text'] for e in items)))
    for s in pieces:
        if not ie.ARABIC.search(s) or ie.CJK.search(s):raise ValueError('language/length')
        if not set(ie.dates(s))<=allowed or re.search(r'المادة\s+(?:رقم\s*)?[\d٠-٩]+',s):
            raise ValueError('date/article/placeholder')
    combined='\n'.join(pieces)
    # An unapproved model may discuss possibilities, but may not assert a
    # disciplinary finding as established fact merely from its own prose.
    if re.search(r'(?<![\u0621-\u064a])(?:ثبتت\s+المخالفة|ثبوت\s+المخالفة\s+على|تأكد\s+ارتكاب|تقرر\s+إدانة|ثبت\s+تقصير)',combined):
        raise ValueError('unverified_conclusive_finding')
    defense_rows=[e for e in items if _DEFENSE_CUE.search(e.get('text','')) or
                  str(e.get('action_type','')).startswith('دفع')]
    if defense_rows and not re.search(r'دفاع|دفع|إنكار|انكار|أنكر|نفى|تمسك|إجازة|اجازة',combined):
        raise ValueError('defense_not_discussed')
    requested_original=any(re.search(r'طلب\s+(?:الاطلاع|تقديم|ضم)\s+.{0,40}(?:أصل|الاصل|سجل)',e.get('text',''))
                          for e in items)
    if requested_original and not re.search(r'(?:أصل|الاصل|سجل|مستند)',combined):
        raise ValueError('document_request_not_discussed')
    return data
