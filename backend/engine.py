"""Deterministic calculations. No language model is used here."""
from collections import Counter, defaultdict
from io import BytesIO
import math, re
from openpyxl import load_workbook

def clean(x): return '' if x is None else str(x).strip()
def number(x):
    if x is None or x == '': return None
    try:
        if isinstance(x,bool): return None
        v=float(x)
        return int(v) if math.isfinite(v) and v>=0 and v.is_integer() else None
    except (ValueError,TypeError,OverflowError): return None

def parse_workbook(data):
    wb=load_workbook(BytesIO(data), read_only=True, data_only=True)
    def records(name, required, optional=()):
        if name not in wb.sheetnames: raise ValueError(f'Missing worksheet: {name}')
        ws=wb[name]; it=ws.iter_rows(values_only=True); head=[clean(v).lower() for v in next(it,())]
        if any(head.count(k)!=1 for k in required) or any(head.count(k)>1 for k in optional):
            raise ValueError(f'{name}: required unique column headers: '+', '.join(required))
        out=[]
        for i,row in enumerate(it,2):
            if i>5002: raise ValueError('Maximum 5,000 data rows per sheet.')
            if not any(v is not None and v!='' for v in row): continue
            d={k:row[head.index(k)] if k in head and head.index(k)<len(row) else None for k in (*required,*optional)}
            d['_row']=i; out.append(d)
        return out
    try:
        roles=records('Structure',('role_id','job_title','department','reports_to'),('status','business_priority','sub_department'))
        for r in roles:
            for k in ('role_id','job_title','department','reports_to','status','business_priority','sub_department'): r[k]=clean(r[k])
            r['status']=r['status'].lower() or 'occupied'
        ret=records('Retention',('department','opening_headcount','closing_headcount','leavers'),('feedback_themes',)) if 'Retention' in wb.sheetnames else []
        for r in ret:
            r['department']=clean(r['department']); r['feedback_themes']=clean(r['feedback_themes'])
            for k in ('opening_headcount','closing_headcount','leavers'): r[k]=number(r[k])
        return roles,ret
    finally: wb.close()

def structure(roles, low=3, high=10):
    errors=[]; ids=Counter(r['role_id'] for r in roles); index={r['role_id']:r for r in roles}; roots=[]; children=defaultdict(list)
    if not roles: errors.append('Structure is empty.')
    for r in roles:
        k=r['role_id']; p=r['reports_to']; n=r.get('_row','?')
        if not all(r.get(f) for f in ('role_id','job_title','department')): errors.append(f'Row {n}: role ID, title and department are required.')
        if ids[k]>1: errors.append(f'Row {n}: duplicate role ID {k}.')
        if r['status'] not in ('occupied','vacant'): errors.append(f'Row {n}: status must be occupied or vacant.')
        if not p: roots.append(k)
        elif p not in index: errors.append(f'Row {n}: missing manager ID {p}.')
        else: children[p].append(k)
    if len(roots)!=1: errors.append(f'Exactly one top role required; found {len(roots)}. Check missing reporting lines.')
    for k in index:
        seen=set(); cur=k
        while cur and cur in index:
            if cur in seen:
                errors.append(f'Circular reporting chain detected at {cur}.'); break
            seen.add(cur); cur=index[cur]['reports_to']
    # Optional functional reporting is validated separately; spans and depth remain primary-only.
    dependencies={k:set() for k in index}; dependents=defaultdict(set)
    for k,r in index.items():
        p=r.get('reports_to'); secondary=r.get('secondary_reports_to','')
        if p in index:dependencies[k].add(p)
        if secondary:
            if not p or secondary==p or secondary==k or secondary not in index:
                errors.append(f'Invalid secondary reporting relationship for {k}.')
            else:dependencies[k].add(secondary)
        for parent in dependencies[k]:dependents[parent].add(k)
    available=[k for k,v in dependencies.items() if not v]; visited=0
    while available:
        k=available.pop();visited+=1
        for child in dependents[k]:
            dependencies[child].discard(k)
            if not dependencies[child]:available.append(child)
    if visited!=len(index) and not any('Circular reporting chain' in e for e in errors):errors.append('Circular combined primary/secondary reporting relationships.')
    if errors: return {'valid':False,'errors':list(dict.fromkeys(errors))}
    depths={roots[0]:1}; stack=[roots[0]]
    while stack:
        k=stack.pop()
        for child in children[k]: depths[child]=depths[k]+1; stack.append(child)
    if len(depths)!=len(roles): return {'valid':False,'errors':['Some roles are not connected to the top role.']}
    rows=[]; depts=defaultdict(lambda:{'positions':0,'headcount':0,'vacancies':0}); managers=[]
    for r in roles:
        count=len(children[r['role_id']]); flag='High' if count>high else 'Low' if 0<count<low else 'Within range' if count else 'Not a manager'
        item={**r,'depth':depths[r['role_id']],'span':count,'span_flag':flag}; rows.append(item)
        d=depts[r['department']]; d['positions']+=1; d['headcount']+=r['status']=='occupied'; d['vacancies']+=r['status']=='vacant'
        if count: managers.append(item)
    return {'valid':True,'errors':[],'roles':rows,'root':roots[0], 'departments':[{'department':k,**v} for k,v in sorted(depts.items())], 'metrics':{'positions':len(roles),'headcount':sum(r['status']=='occupied' for r in roles),'departments':len(depts),'levels':max(depths.values()),'managers':len(managers),'span_flags':sum(r['span_flag'] in ('High','Low') for r in managers),'average_span':round(sum(r['span'] for r in managers)/len(managers),2) if managers else 0}}

def retention(rows,threshold=85):
    rows=[r for r in rows if not r.get('sub_department')]; counts=Counter(r['department'].casefold() for r in rows); out=[]
    for r in rows:
        a,b,l=(r[k] for k in ('opening_headcount','closing_headcount','leavers')); avg=(a+b)/2 if a is not None and b is not None else None
        reason=''
        if not r['department'] or counts[r['department'].casefold()]>1: reason='Missing or duplicate department'
        elif avg is None or l is None: reason='Missing or invalid headcount/leavers'
        elif avg<=0: reason='Average headcount is zero'
        elif l>avg: reason='Turnover exceeds 100%; review period/data before interpreting retention'
        rate=(1-l/avg)*100 if not reason else None
        alert=rate is not None and rate<threshold-1e-10
        out.append({**r,'average_headcount':avg,'turnover':None if rate is None else 100-rate,'retention':rate,'alert':alert,'status':'Cannot assess' if reason else 'Review required' if alert else 'Within threshold','reason':reason})
    return sorted(out,key=lambda r:(0 if r['alert'] else 2 if r['retention'] is None else 1,r['retention'] if r['retention'] is not None else 101,r['department']))

def answer(question,s,ret):
    q=question.lower().strip(); roles=s['roles']; d=s['departments']; m=s['metrics']
    def mentions(name): return bool(re.search(r'(?<!\w)'+re.escape(name.lower())+r'(?!\w)',q))
    matches=[x for x in d if mentions(x['department']) or (x['department']=='Human Resources' and mentions('HR'))]; matches.sort(key=lambda x:len(x['department']),reverse=True)
    if len(matches)>1: return {'answer':'Please ask about one department at a time.','rows':[]}
    dept=matches[0] if matches else None
    rows=[]; msg=''
    if 'retention' in q or 'turnover' in q or 'attrition' in q:
        if dept is None and re.search(r'\b(?:in|for)\s+\w+',q) and not ('all departments' in q or 'each department' in q or 'for review' in q):
            return {'answer':'No matching department identified. Ask for all retention rates or specify an exact department.','rows':[]}
        rows=[x for x in ret if dept is None or x['department'].casefold()==dept['department'].casefold()]
        if 'alert' in q or 'below' in q: rows=[r for r in rows if r['alert']]
        msg='Calculated department retention results. Cannot assess means the required inputs are incomplete or invalid.' if rows else 'No matching retention records.'
        rows=[{k:r[k] for k in ('department','retention','turnover','status')} for r in rows]
    elif re.match(r'^who (?:does|is)\b',q) and ('report to' in q or 'reporting to' in q):
        return {'answer':'This version supports asking who reports to a manager, not reverse reporting queries. View the reports_to field in Organisation data.','rows':[]}
    elif 'reports to' in q or 'report to' in q or 'direct reports of' in q:
        target=[r for r in roles if mentions(r['role_id']) or mentions(r['job_title'])]; target.sort(key=lambda r:len(r['job_title']),reverse=True)
        if not target: return {'answer':'Specify a reporting manager by exact job title or role ID, e.g. Who reports to R002?','rows':[]}
        longest=len(target[0]['job_title']); exact=[r for r in target if mentions(r['role_id'])]; best=exact or [r for r in target if len(r['job_title'])==longest]
        if len(best)!=1: return {'answer':'Several roles match. Use the unique role ID.','rows':[{k:r[k] for k in ('role_id','job_title','department')} for r in best]}
        t=best[0]; rows=[{k:r[k] for k in ('role_id','job_title','department','status')} for r in roles if r['reports_to']==t['role_id']]; msg=f"{t['job_title']} ({t['role_id']}) has {len(rows)} direct reporting positions."
    elif 'span' in q or 'overloaded' in q or ('manager' in q and 'direct report' in q):
        n=re.search(r'(?:more than|above|over|greater than)\s+(\d+)',q)
        if n: found=[r for r in roles if r['span']>int(n.group(1))]
        else: found=[r for r in roles if r['span_flag'] in ('High','Low')]
        if dept: found=[r for r in found if r['department']==dept['department']]
        msg=f'{len(found)} matching manager positions. These indicators warrant review, not performance judgments.'; rows=[{k:r[k] for k in ('role_id','job_title','department','span','span_flag')} for r in found]
    elif 'level' in q or 'layer' in q or 'depth' in q: msg=f"The organisation has {m['levels']} hierarchy levels, counting the top role as level 1."
    elif 'largest' in q or 'most employees' in q or 'smallest' in q:
        if not d: return {'answer':'No department data.','rows':[]}
        extreme=(min if 'smallest' in q else max)(x['headcount'] for x in d); rows=[x for x in d if x['headcount']==extreme]; msg=f"{', '.join(x['department'] for x in rows)}: {extreme} occupied positions."
    elif 'headcount' in q or 'how many' in q or 'workforce' in q or 'employees' in q or 'people' in q:
        if 'department' in q and not dept and ('each' in q or 'by department' in q or 'all departments' in q): msg='Headcount by department (occupied positions).'; rows=d
        elif dept: msg=f"{dept['department']} has {dept['headcount']} people (occupied positions), {dept['positions']} total positions and {dept['vacancies']} vacancies."; rows=[dept]
        elif 'department' in q and re.search(r'how many departments',q): msg=f"There are {m['departments']} departments, including the executive office if listed separately."
        elif re.search(r'\b(?:in|within)\b',q) or 'department' in q: msg='No matching department identified. Use an exact department name, or ask for headcount by department.'; rows=d
        elif 'vacan' in q: msg=f"There are {m['positions']-m['headcount']} vacant positions."
        elif 'position' in q or 'role' in q: msg=f"There are {m['positions']} positions, including vacancies."
        else: msg=f"The organisation has {m['headcount']} people across {m['departments']} departments."
    else: msg='This offline version supports headcount, department comparisons, hierarchy levels, direct reports, span flags and retention. Natural-language redesign and broader questions will use the optional AI integration in a later phase.'
    return {'answer':msg,'rows':rows}
