"""Local inspection v1: deterministic evidence, retrieval, staged draft. No network here."""
import re
from datetime import date, datetime

DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹','01234567890123456789')
DATE_RE = re.compile(r'(?<!\d)(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})(?!\d)')
PAGE_RE = re.compile(r'^\[صفحة\s+(\d+)\]\s*$')

def dates(text):
    out=[]
    for m in DATE_RE.finditer(text.translate(DIGITS)):
        s=m.group().replace('-', '/')
        a,b,c=s.split('/')
        try:
            d=date(int(a),int(b),int(c)) if len(a)==4 else date(int(c),int(b),int(a))
            out.append(d)
        except ValueError:
            continue
    return out

def evidence(text, source):
    """Every nonblank part retained, long lines split at spaces, page label kept."""
    items=[]; page=None; number=0
    for line in text.splitlines():
        line=line.strip()
        if not line: continue
        if (m:=PAGE_RE.fullmatch(line)):
            page=int(m.group(1)); continue
        for segment in re.split(r'(?<=[.!؟؛])\s+|،\s+(?=و?(?:استدعى|استدعت|أحيل|احيل|قرر|قررت|تم |لم |فتأجل|تأجل|أجل|ثبت|سمع))',line):
            while segment:
                limit= min(550,len(segment))
                if limit<len(segment):
                    space=segment.rfind(' ',0,limit)
                    if space>100: limit=space
                part=segment[:limit].strip(); segment=segment[limit:].lstrip()
                if not part: continue
                number+=1
                items.append({'source':source,'page':page,'part':number,'text':part,'dates':dates(part)})
    return items

def assign_ids(items):
    for i,item in enumerate(items,1): item['id']=f'E{i}'
    return items

def locator(e):
    return f"{e['source']}، صفحة {e['page']}" if e['page'] is not None else f"{e['source']}، مقطع {e['part']} (رقم الصفحة غير متاح)"

def timeline(items):
    rows=sorted((d,e['id'],e['text'],locator(e)) for e in items for d in set(e['dates']))
    unique=sorted({r[0] for r in rows})
    output=[]
    for d,e,t,loc in rows:
        output.append(f'{d:%d/%m/%Y} — [{e}] {t} ({loc})')
    if len(unique)>1:
        output.append('الفواصل الحسابية بين التواريخ المستخرجة (أيام تقويمية؛ ليست مدد تقصير بذاتها):')
        output.extend(f'{a:%d/%m/%Y} إلى {b:%d/%m/%Y}: {(b-a).days} يومًا.' for a,b in zip(unique,unique[1:]))
        output.append(f'الفترة بين أول وآخر تاريخ مستخرج: {(unique[-1]-unique[0]).days} يومًا.')
    return '\n'.join(output) or 'لم تُستخرج تواريخ صريحة قابلة للحساب؛ يلزم مراجعة المستند.'

def groups(items, limit=1800):
    out=[]; group=[]; size=0
    for e in items:
        n=len(e['text'])+len(locator(e))+25
        if group and size+n>limit: out.append(group); group=[];size=0
        group.append(e);size+=n
    if group: out.append(group)
    return out

def _reference_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or '').strip().translate(DIGITS)
    if not DATE_RE.fullmatch(text):
        return None
    return next(iter(dates(text)), None)


def _experimental_reference(title, content):
    title_text=(title or '').replace('_',' ').replace('-',' ')
    markers = ('تجريبي', 'غير معتمد', 'افتراضي', 'للاختبار', 'للتجربة',
               'اصطناعي', 'وهمي', 'غير رسمي', 'غير نافذ', 'تدريبي', 'للتدريب',
               'ليست قانون', 'ليس قانون', 'اختبار', 'synthetic', 'fixture', 'sample')
    if any(marker in title_text for marker in markers):
        return True
    return bool(re.match(
        r'^(?:بيانات\s+اختبار\s+(?:اصطناعية|افتراضية|غير\s+رسمية)|(?:هذا\s+)?(?:مرجع|نص|محتوى|مستند|وثيقة|نموذج)\s+(?:تجريبي|تجريبية|اصطناعي|اصطناعية|افتراضي|افتراضية|غير\s+معتمد|غير\s+رسمي|للاختبار))',
        (content or '').lstrip()))


def reference_readiness_counts(active_documents):
    """Count only active, human-approved, non-experimental source records as usable."""
    legal=[]; templates=[]
    for row in active_documents:
        doc_type,title,content=row[:3]
        active=bool(row[3]) if len(row)>3 else True
        approved=bool(row[4]) if len(row)>4 else False
        experimental=_experimental_reference(title,content)
        target=templates if 'نموذج استرشادي' in (doc_type or '') else legal
        target.append((active,approved,experimental))
    usable_legal=sum(active and approved and not experimental for active,approved,experimental in legal)
    usable_templates=sum(active and approved and not experimental for active,approved,experimental in templates)
    pending_legal=sum(active and not approved and not experimental for active,approved,experimental in legal)
    pending_templates=sum(active and not approved and not experimental for active,approved,experimental in templates)
    return {
        "active_legal_reference_count": usable_legal,
        "active_reference_template_count": usable_templates,
        "pending_legal_reference_count": pending_legal,
        "pending_reference_template_count": pending_templates,
        "excluded_training_reference_count": sum(active and experimental for active,_,experimental in legal),
        "excluded_training_template_count": sum(active and experimental for active,_,experimental in templates),
    }


def source_refs(conn, group, normalize, tokenize, incident_date):
    query=set(tokenize(' '.join(e['text'] for e in group)))
    rows=conn.execute("SELECT id,title,content,topic_tags,effective_from,effective_to FROM reference_docs WHERE doc_type NOT LIKE '%نموذج استرشادي%' AND is_active=1 AND is_approved=1").fetchall()
    refs=[]; warnings=[]
    incident = _reference_date(incident_date)
    for rid,title,content,tags,start,end in rows:
        if _experimental_reference(title, content):
            warnings.append(f'استُبعد المرجع R{rid} لورود علامة اختبار أو عدم اعتماد.')
            continue
        start_date, end_date = _reference_date(start), _reference_date(end)
        if (start and start_date is None) or (end and end_date is None) or (
            start_date and end_date and start_date > end_date
        ):
            warnings.append(f'استُبعد المرجع R{rid} لعدم صلاحية بيانات السريان للمقارنة.')
            continue
        if (start_date or end_date) and incident is None:
            warnings.append(f'استُبعد المرجع R{rid} إلى حين تحديد تاريخ الواقعة للتحقق من السريان.')
            continue
        if incident and ((start_date and incident < start_date) or (end_date and incident > end_date)):
            warnings.append(f'استُبعد المرجع R{rid} لعدم توافق تاريخ السريان المسجل مع التاريخ المدخل.')
            continue
        for e in evidence(content or '',title):
            words=set(tokenize(e['text'])); score=len(query & words)
            score+=0.25*len(query & set(tokenize(tags or '')))
            if score<2: continue
            refs.append({'id':f"R{rid}P{e['part']}", 'title':title,'text':e['text'],'locator':locator(e),'score':score,
                         'status':'مرجع مودع؛ يلزم مراجعة أصل النص وسريانه وانطباقه'})
    refs.sort(key=lambda v:(-v['score'],v['id']))
    return refs[:3], warnings

def select_template(conn, kind, normalize, tokenize, query_text):
    rows=conn.execute("SELECT id,title,content,target_doc_type,topic_tags FROM reference_docs WHERE doc_type LIKE '%نموذج استرشادي%' AND is_active=1 AND is_approved=1").fetchall()
    rows=[r for r in rows if not _experimental_reference(r[1],r[2])]
    exact=[r for r in rows if normalize((r[3] or '').strip())==normalize(kind.strip())]
    if not exact: return None
    q=set(tokenize(query_text)); exact.sort(key=lambda r:(-len(q & set(tokenize(r[4] or ''))),-r[0]))
    r=exact[0]
    template_text = r[2] or ''
    if not template_text.strip():
        # النموذج المستورد كما هو: نصه المقروء آليًا هو المتاح لاستخراج العناوين.
        try:
            row = conn.execute("SELECT text FROM reference_derived_text WHERE reference_id=? "
                               "AND status='ready' AND COALESCE(text,'') <> '' ORDER BY id LIMIT 1",
                               (r[0],)).fetchone()
            template_text = (row[0] if row else '') or ''
        except Exception:
            template_text = ''
    headings=[]
    for line in template_text.splitlines():
        s=line.strip()
        if len(s)<95 and re.match(r'^(?:أول[اًًا]*|ثاني[اًًا]*|ثالث[اًًا]*|رابع[اًًا]*|خامس[اًًا]*|سادس[اًًا]*|لذلك\s+نرى)\s*[:：]',s): headings.append(s)
    return {'id':r[0],'title':r[1],'headings':headings,'reason':'مطابقة نوع المحرر حرفيًا بعد التطبيع، ثم تداخل الكلمات المفتاحية، ثم الأحدث عند التساوي؛ مطابقة آلية تحتاج مراجعة.'}

ARABIC=re.compile(r'[\u0621-\u064a]'); CJK=re.compile(r'[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]')

def validate_result(data, group, refs):
    """Mechanical screening, not proof of legal correctness."""
    if not isinstance(data,dict) or not isinstance(data.get('issues'),list): raise ValueError('structure')
    expected={e['id'] for e in group}; known={r['id'] for r in refs}; seen=set(); result=[]
    original=' '.join(e['text'] for e in group); allowed_dates=set(dates(original))
    for row in data['issues']:
        if not isinstance(row,dict) or row.get('evidence_id') not in expected or row['evidence_id'] in seen: raise ValueError('evidence ids')
        ids=row.get('reference_ids'); kind=row.get('kind'); analysis=row.get('analysis'); gap=row.get('review')
        if not isinstance(ids,list) or any(not isinstance(x,str) or x not in known for x in ids): raise ValueError('reference ids')
        if kind not in ('إجرائي','موضوعي','غير محدد'): raise ValueError('classification')
        for v in (analysis,gap):
            if not isinstance(v,str) or len(v.strip())<12 or not ARABIC.search(v) or CJK.search(v): raise ValueError('language')
            if not set(dates(v))<=allowed_dates: raise ValueError('new date')
            if re.search(r'المادة\s+(?:رقم\s*)?[\d٠-٩]+',v): raise ValueError('unverified article')
        if analysis.strip() in ('تحليل خاص بالواقعة','تحليل خاص بالمقطع') or any(analysis.strip() in r['text'] or r['text'] in analysis for r in refs): raise ValueError('reference copied verbatim')
        seen.add(row['evidence_id']);result.append({'evidence_id':row['evidence_id'],'reference_ids':ids,'kind':kind,'analysis':analysis.strip(),'review':gap.strip()})
    if seen!=expected: raise ValueError('coverage')
    return result

def compose(items, suggestions, refs, template, failed, warnings, ref_no, title, kind):
    tl=timeline(items); lookup={e['id']:e for e in items}; covered={r['evidence_id'] for r in suggestions}
    source_text='\n'.join(f"[{e['id']}] {e['text']} ({locator(e)})" for e in items)
    ref_text='\n'.join(f"[{r['id']}] {r['title']} — {r['locator']} — {r['status']}\n{r['text']}" for r in refs) or 'لم يسترجع النظام من محتوى المكتبة القانونية المودع مرجعًا مطابقًا؛ لا يعني ذلك انتفاء مرجع خارج المكتبة، ويمتنع الجزم بسند قانوني أو مأخذ.'
    notice='مسودة تجريبية للمراجعة البشرية فقط؛ لا تثبت مأخذًا ولا تصلح للاعتماد القضائي. التصنيف والاستدلال الآلي مقترحان ويحتاجان مقابلة الأصل.'
    incomplete='\n'.join(failed+warnings)
    def render(rows):
        return '\n\n'.join(f"[{r['evidence_id']}] الواقعة: {lookup[r['evidence_id']]['text']}\nمقترح آلي: {r['analysis']}\nما يلزم التحقق منه: {r['review']}\nالمراجع المقترحة: {', '.join(r['reference_ids']) or 'لا يوجد سند مطابق محدد'}" for r in rows) or 'لم ينتج تحليل آلي قابل للعرض في هذا المحور؛ يلزم الفحص اليدوي.'
    procedural=notice+'\n\nالجدول الزمني المحسوب برمجيًا:\n'+tl+'\n\nالتحليل الإجرائي المقترح:\n'+render([r for r in suggestions if r['kind']=='إجرائي'])
    substantive=notice+'\n\n'+render([r for r in suggestions if r['kind']!='إجرائي'])
    observations='لا تُثبت مآخذ آليًا. يلزم التحقق من أهمية الإجراء، أسباب التأجيل، متابعة التنفيذ، كفاية الأدلة، والدفوع من أصل الأوراق بحسب انطباقها.\n\n'+ '\n'.join(f"[{r['evidence_id']}] {r['review']}" for r in suggestions)+'\n\nالمراجع المسترجعة للتحقق:\n'+ref_text
    if incomplete: observations+='\n\nتنبيهات ونطاق النقص:\n'+incomplete
    template_text=(f"النموذج المرشح: {template['title']} (T{template['id']}). {template['reason']}\nعناوين مستخرجة منه: { ' / '.join(template['headings']) or 'لم تميز عناوين صريحة' }. لم يثبت الالتزام الكامل بهيكله." if template else 'لم يُعثر في النماذج الاسترشادية المودعة بالمنظومة على نموذج مطابق؛ الهيكل أدناه عام للمراجعة، ولا يعني ذلك عدم وجود نموذج خارج المجموعة المودعة.')
    missing=[e['id'] for e in items if e['id'] not in covered]
    draft=f"{notice}\n\nمذكرة فحص — {kind}\nرقم الملف: {ref_no or 'غير مدخل'}\nالموضوع: {title or 'غير مدخل'}\n\n{template_text}\n\nأولًا: الوقائع المستخرجة من الملف\n{source_text}\n\nثانيًا: الفحص والجدول الزمني\n{tl}\n\nثالثًا: التحليل الإجرائي والموضوعي المقترح\n{render(suggestions)}\n\nرابعًا: المآخذ المحتملة والأسانيد قيد التحقق\n{observations}\n\nخامسًا: الرأي المقترح للمراجعة\nيتعين استكمال مراجعة أصل الأوراق والسند القانوني والدفوع قبل إبداء رأي في ثبوت مأخذ أو تحديد التصرف. لا يُقترح إجراء نهائي آليًا ابتناءً على هذه المسودة."
    if missing: draft+='\nالمقاطع التي لم يجتز تحليلها التحقق الآلي: '+', '.join(missing)
    return {'procedural':procedural,'substantive':substantive,'observations':observations,'draft_memo':draft,'analysis_status':'preliminary' if missing or failed else 'review_required','coverage':{'evidence':len(items),'screened':len(covered)},'template_candidate':template_text}

# Phase 2: issue-level synthesis, distinct from the source ledger. Rules produce
# review questions, not findings of misconduct or legal rules.
def linked_witness_issue(items, refs, kind):
    if 'فني' not in kind or 'مسلكي' in kind:
        return None
    def match(e, pattern): return re.search(pattern,e['text']) is not None
    calls=[e for e in items if match(e,r'استدع[ىاءي]|تكليف|استدعيت') and match(e,r'شاهد|شهود') and match(e,r'لم يحضر|عدم حضور|تخلف')]
    delays=[e for e in items if match(e,r'تأجل|تأجيل|أجل|توالت التأجيلات')]
    ends=[e for e in items if match(e,r'تم التصرف|جرى التصرف|التصرف في القضية') and match(e,r'دون سماع|لم يسمع|بغير سماع') and match(e,r'شاهد|شهود')]
    if not (calls and delays and ends): return None
    # Multiple possible witnesses/dispositions must not be silently conflated.
    if len(calls)!=1 or len(ends)!=1: return None
    c,z=calls[0],ends[0]
    if not c['dates'] or not z['dates'] or min(c['dates'])>max(z['dates']): return None
    relevant={e['id'] for e in [c,*delays,z]}
    starts=[e for e in items if match(e,r'أحيلت القضية|أحيلت قضية|احيلت القضية|احيلت قضية') and e['dates']]
    elapsed=''
    if len(starts)==1 and min(starts[0]['dates'])<=min(c['dates']) and len(starts[0]['dates'])==len(z['dates'])==1:
        relevant.add(starts[0]['id']); n=(z['dates'][0]-starts[0]['dates'][0]).days
        elapsed=f' وبلغ الفاصل التقويمي بين تاريخ الإحالة وتاريخ التصرف {n} يومًا، دون أن يعني ذلك خلو الفترة من إجراءات أو ثبوت تراخٍ.'
    citations=[r['id'] for r in refs if re.search(r'استدعاء|الشاهد|الشهود|التأجيل|التصرف',r['text'])]
    return {'heading':'جدية متابعة الاستدعاء ومدى استيفاء التحقيق قبل التصرف',
            'evidence_ids':[e['id'] for e in items if e['id'] in relevant], 'reference_ids':citations,
            'procedural':'تثير الوقائع المدخلة مسألة متابعة تنفيذ قرار استدعاء الشاهد عقب عدم حضوره، ومدى جدية الإجراءات المتخذة خلال التأجيلات المتعاقبة حتى التصرف.'+elapsed+' ولا يبين البيان عدد الجلسات وتواريخها تفصيلًا أو كيفية متابعة التنفيذ؛ يلزم مقابلته بمحاضر التحقيق.',
            'substantive':'يتوقف تقييم أثر عدم سماع الشاهد على أهمية شهادته في استجلاء الواقعة ومضمون الأدلة الأخرى التي قام عليها التصرف. لا يمكن تقييم كفاية التصرف أو أركان المخالفة دون معرفة موضوعها وأدلتها ودفاع ذوي الشأن.',
            'review':'مراجعة محاضر التأجيل وتواريخها، وقرارات الاستدعاء وما اتخذ لمتابعتها، وأسباب عدم الحضور، ومدى ضرورة الشهادة وكفاية الأدلة الأخرى، وأي دفاع ثابت بالأوراق والرد عليه.',
            'counterpoint':'قد يكون عدم سماع الشاهد مبررًا إذا تبين عدم إنتاج شهادته أو كفاية الأدلة الأخرى أو وجود مانع معتبر؛ وهذه احتمالات للتحقق وليست وقائع ثابتة.',
            'opinion':'تستدعي الوقائع استكمال فحص مدى جدية متابعة الاستدعاء واستيفاء التحقيق، دون الجزم بثبوت مأخذ على عضو التحقيق قبل مراجعة أصل الأوراق والسند الساري والدفوع.',
            'origin':'ربط برمجي استرشادي؛ لا يمثل حكمًا قانونيًا أو استدلالًا مولدًا من النموذج'}


def validate_synthesis(data, items, refs):
    if not isinstance(data,dict): raise ValueError('synthesis structure')
    rows=data.get('issues')
    if not isinstance(rows,list) or not 1<=len(rows)<=5: raise ValueError('issue count')
    known={e['id'] for e in items}; references={r['id'] for r in refs}; seen=set(); result=[]
    allowed=set(dates(' '.join(e['text'] for e in items)))
    for row in rows:
        if not isinstance(row,dict): raise ValueError('issue structure')
        ids=row.get('evidence_ids'); rr=row.get('reference_ids')
        if not isinstance(ids,list) or not ids or any(not isinstance(x,str) or x not in known for x in ids): raise ValueError('evidence')
        if not isinstance(rr,list) or any(not isinstance(x,str) or x not in references for x in rr): raise ValueError('reference')
        out={'evidence_ids':list(dict.fromkeys(ids)), 'reference_ids':list(dict.fromkeys(rr))}
        for k in ('heading','procedural','substantive','review','counterpoint','opinion'):
            s=row.get(k)
            if not isinstance(s,str) or len(s.strip())<12 or len(s)>1800 or not ARABIC.search(s) or CJK.search(s): raise ValueError('language/length')
            if not set(dates(s))<=allowed or re.search(r'المادة\s+(?:رقم\s*)?[\d٠-٩]+|(?:تحليل خاص بالواقعة|ما يلزم التحقق منه)$|\(\.\.\.\)',s.strip()): raise ValueError('date/article/placeholder')
            if any(s.strip() in r['text'] or r['text'] in s for r in refs): raise ValueError('copy')
            out[k]=s.strip()
        if out['heading'] in seen: raise ValueError('duplicate issue')
        seen.add(out['heading']);out['origin']='استدلال لغوي مقترح؛ لم يتحقق موضوعيًا من صحته';result.append(out)
    return result


def compose_phase2(items, suggestions, refs, template, failed, warnings, ref_no,title,kind, issues):
    base=compose(items,suggestions,refs,template,failed,warnings,ref_no,title,kind)
    covered={x for issue in issues for x in issue['evidence_ids']}
    gaps=[e['id'] for e in items if e['id'] not in covered]
    rows=[]; prev=None
    for d in sorted({d for e in items for d in e['dates']}):
        es=[e for e in items if d in e['dates']]
        rows.append({'date':d.strftime('%d/%m/%Y'),'gap':(d-prev).days if prev else None,'event':'؛ '.join(e['text'] for e in es),'source':'؛ '.join(f"[{e['id']}] {locator(e)}" for e in es)})
        prev=d
    base['timeline_rows']=rows
    item_lookup={e['id']:e for e in items}
    issue_rows=[]
    for issue in issues:
        row=dict(issue)
        # Attach the exact words passed into legal analysis, with the same
        # source/page provenance. This is a literal quotation, not a paraphrase.
        row['source_quotes']=[{
            'evidence_id':eid,
            'quote':item_lookup[eid]['text'],
            'source':item_lookup[eid]['source'],
            'page':item_lookup[eid]['page'],
        } for eid in row.get('evidence_ids',[]) if eid in item_lookup]
        issue_rows.append(row)
    base['issue_rows']=issue_rows
    base['reference_rows']=refs
    base['review_notes']=list(dict.fromkeys(failed+warnings+(['مقاطع لم تشملها مسائل الربط: '+', '.join(gaps)] if gaps else [])+['التحقق الآلي من البنية لا يثبت صحة الاستدلال أو السند.']))
    if not issues:
        base['review_notes'].append('تعذر تكوين مسألة فحص مترابطة؛ مسودة المرحلة الأولى أدناه ليست تحليلًا مكتملًا.')
        base['analysis_status']='preliminary'
        return base
    notice='مسودة استرشادية تجريبية غير معتمدة — يلزم مراجعة أصل الأوراق والنصوص السارية.'
    base['procedural']=notice+'\n\n'+'\n\n'.join(i['heading']+'\n'+i['procedural'] for i in issues)
    base['substantive']=notice+'\n\n'+'\n\n'.join(i['heading']+'\n'+i['substantive']+'\n'+i['counterpoint'] for i in issues)
    base['observations']='مآخذ محتملة للتحقق فقط؛ لا تثبت بمجرد الاسترجاع أو الفاصل الزمني.\n\n'+'\n\n'.join(i['heading']+'\n'+i['review'] for i in issues)
    # Preserve the selected model's candidate metadata outside the memo; use generic
    # headings unless the template contains the exact recognized heading sequence.
    headings=['أولًا: الوقائع','ثانيًا: الفحص','ثالثًا: المآخذ المحتملة','رابعًا: الرأي المقترح للمراجعة','لذلك نرى:']
    if template and len(template['headings'])==5 and all(k in h for k,h in zip(('الوقائع','الفحص','المآخذ','الرأي','لذلك'),template['headings'])):
        headings=template['headings']
        base['template_candidate'] += '\nاستُخدمت عناوين النموذج المطابقة؛ لم تُثبت محاكاة أسلوبه بالكامل.'
    source='، '.join(e['text'].rstrip('،؛. ') for e in items)+'.' if len(items)<=8 and all(e['source']=='الإدخال اليدوي' for e in items) else '\n'.join(e['text'] for e in items)
    basis='لا يُنسب إلى التعليمات القضائية نص أو رقم مادة دون التحقق من مرجع معتمد وسارٍ.'
    if refs:
        basis+=' والمراجع المسترجعة معروضة في البيان الفني للمراجعة، ولا يعد استرجاعها إثباتًا لانطباقها.'
        selected={x for i in issues for x in i['reference_ids']}
        titles=list(dict.fromkeys(r['title']+' ('+r['status']+')' for r in refs if r['id'] in selected))
        if titles: basis+=' ومن المراجع المرشحة للتحقق: '+ '؛ '.join(titles)+'.'
    draft=f'{notice}\n\nمذكرة فحص — {kind}\nرقم الملف: {ref_no or "غير مدخل"}\nالموضوع: {title or "غير مدخل"}\n\n{headings[0]}\nبحسب البيان المودع: \n{source}\n\n{headings[1]}\n'
    draft+='\n\n'.join('وحيث إنه بشأن '+i['heading']+'، '+i['procedural']+'\n'+i['substantive'] for i in issues)
    draft+='\n\n'+headings[2]+'\n'+'\n\n'.join(i['review']+'\n'+i['counterpoint'] for i in issues)+'\n'+basis
    draft+='\n\n'+headings[3]+'\n'+'\n'.join(i['opinion'] for i in issues)+'\n\n'+headings[4]+'\nاستكمال عناصر التحقق المبينة بالفحص، وعرض الأوراق بعد مراجعة السند والدفوع لتحديد التصرف الملائم، دون إثبات مأخذ أو نفيه في هذه المرحلة.'
    if gaps or failed: draft+='\nتنبيه: لم يكتمل التحليل لجميع المقاطع؛ راجع البيان الفني قبل أي استخدام.'
    base['draft_memo']=draft
    base['analysis_status']='preliminary' # phase 2 still a non-authoritative draft
    return base
