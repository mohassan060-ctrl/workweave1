"""Conservative local intent matching. No network calls, training or model weights."""
import re
from ai_query import Plan, execute
from diagnostics import retention_detail
from hris import analytics


def local_query(question,s,raw_ret,threshold=85):
    q=' '.join(question.casefold().strip().rstrip('?.!').split())
    roles=s['roles']; departments=s['departments']
    def result(msg,rows=()):return {'answer':msg,'rows':list(rows),'route':'local','api_used':False}
    def plan(op,ds=(),role='',limit=10):
        a=execute(Plan(operation=op,departments=list(ds),role=role,limit=limit),s,retention_detail(raw_ret,threshold,roles)['departments']);return result(a['answer'],a['rows'])
    def scope(text):
        text=re.sub(r'^(?:the )','',text or '').strip()
        text=re.sub(r' (?:department|subdepartment|sub-department|team)$','',text)
        if text in ('','all departments','all','our organisation','our organization','the organisation','the organization','organisation','organization','company','our company','the company','total'):return roles,[],None
        ds={d['department'].casefold():d['department'] for d in departments}
        subs={r.get('sub_department','') for r in roles if r.get('sub_department')}
        # Match complete labels before trying to split a combined query (e.g. R&D).
        if text in ds:return [r for r in roles if r['department']==ds[text]],[ds[text]],None
        found=[u for u in subs if u.casefold()==text]
        if found:
            rs=[r for r in roles if r.get('sub_department') in found]; parents={r['department'] for r in rs}
            if len(parents)>1:return None,[],f'Ambiguous subdepartment {text}; specify its parent department.'
            return rs,[],None
        for sep in (' within ',' in '):
            if sep in text:
                unit,parent=text.split(sep,1); parent=re.sub(r'^(?:the )| department$','',parent); unit=re.sub(r'^(?:the )| (?:subdepartment|team)$','',unit)
                rs=[r for r in roles if r['department'].casefold()==parent and r.get('sub_department','').casefold()==unit]
                if rs:return rs,[],None
        parts=re.split(r'\s*(?:,|\band\b)\s*',text)
        if len(parts)>1 and all(x in ds for x in parts):
            selected=list(dict.fromkeys(ds[x] for x in parts));return [r for r in roles if r['department'] in selected],selected,None
        return None,[],f'Unknown department or subdepartment: {text}. Check the HR master data or specify an exact label.'
    if q in ('headcount by department','headcount by departments','employees by department','how many employees in each department','how many people in each department'):
        return result('Current headcount by department.',departments)
    if q in ('which department has the most employees','which department has the largest workforce','largest department','which department has the highest headcount'):return plan('largest')
    if q in ('which department has the fewest employees','which department has the smallest workforce','smallest department'):return plan('smallest')
    if re.fullmatch(r'(?:how many (?:hierarchy |management )?(?:levels|layers)(?: (?:are there|do we have|in the organisation|in the organization))?|hierarchy depth|hierarchy levels|management layers)',q):return plan('levels')
    if re.fullmatch(r'(?:how many departments(?: are there| do we have)?|department count)',q):return plan('department_count')
    if q in ('which departments have retention alerts','retention alerts','which departments require retention reviews','which departments are below the retention threshold'):return plan('alerts')
    if q in ('span of control flags','which managers fall outside our span-of-control thresholds','which managers have span flags'):return plan('span_flags')
    m=re.fullmatch(r'which managers have (?:more than|over|above) (\d+) direct reports',q)
    if m and int(m[1])<=5000:return plan('span_above',limit=int(m[1]))
    m=re.fullmatch(r'who (?:reports? (?:directly )?to) (.+)',q)
    if m:return plan('direct_reports',role=m[1])
    m=re.fullmatch(r'who does (?:role )?(.+) report to',q)
    if m:return plan('reports_to',role=m[1])
    # Full-match templates prevent complex requests from being silently reduced to a count.
    m=re.fullmatch(r'(?:(?:what (?:is|are) (?:the )?)?((?:retention|turnover) rates?)|((?:retention|turnover)))(?: (?:in|for|of|across) (.+))?',q)
    if m:
        metric=(m[1] or m[2]).split()[0];text=m[3] or '';rs,ds,err=scope(text)
        if err:return result(err)
        d=retention_detail(raw_ret,threshold,roles); is_sub=bool(text and not ds and len(rs)!=len(roles)); rows=d['subdepartments'] if is_sub else d['departments']
        if is_sub:keys={(r['department'],r.get('sub_department')) for r in rs};rows=[r for r in rows if (r['department'],r.get('sub_department')) in keys]
        elif ds:rows=[r for r in rows if r['department'] in ds]
        cols=('department','sub_department',metric,'status','leavers','opening_headcount','closing_headcount'); rows=[{k:r.get(k) for k in cols} for r in rows]
        if not rows:return result('No matching retention records. Upload period headcount and leaver data.')
        if len(rows)==1:
            r=rows[0]; rate=r[metric]; return result(f"{r['department']}{' / '+r['sub_department'] if r.get('sub_department') else ''}: {metric} {'cannot be assessed' if rate is None else str(rate)+'%' } for the supplied period.",rows)
        return result(f'{metric.title()} rates for {len(rows)} reported units. Missing data is not estimated.',rows)
    m=re.fullmatch(r'(?:headcount|employee count|number of employees|how many (?:people|employees|staff)(?: (?:do we have|do i have|are there|work|are working|are employed|are))?)(?: (?:in|within|across|for|of|at) (.+?))?(?: combined)?',q)
    if not m:
        m=re.fullmatch(r'(.+) headcount',q)
    if m:
        text=m[1] or '';rs,ds,err=scope(text)
        if err:return result(err)
        n=sum(r['status']=='occupied' for r in rs)
        label=', '.join(ds) if ds else text.title() if text else 'The organisation'
        return result(f'{label} has {n} people (occupied positions).',[d for d in departments if d['department'] in ds] if ds else [])
    m=re.fullmatch(r'(?:how many (?:vacant positions|vacancies|positions|managerial positions|managers)(?: (?:do we have|are there))?|vacancies|positions|managers)(?: (?:in|for|across) (.+))?',q)
    if m:
        rs,ds,err=scope(m[1]);
        if err:return result(err)
        op='vacancies' if 'vacan' in q else 'managers' if 'manager' in q else 'positions'; n=sum(r['status']=='vacant' if op=='vacancies' else r['span']>0 if op=='managers' else True for r in rs);return result(f'{n} {op} in the requested scope.')
    m=re.fullmatch(r'(?:what is (?:the )?)?(total fte|fte|average tenure)(?: (?:in|for|across) (.+))?',q)
    if m:
        rs,ds,err=scope(m[2]);
        if err:return result(err)
        a=analytics(rs); k='average_tenure' if 'tenure' in m[1] else 'fte'; val=a[k]; coverage=a['tenure_coverage' if k=='average_tenure' else 'fte_coverage']; return result(f"{m[1].title()}: {val if val is not None else 'Not available'}{' years' if val is not None and k=='average_tenure' else ''}. Coverage: {coverage}/{a['headcount']} employees.")
    m=re.fullmatch(r'headcount by (grade|location|employment type|business unit|division|cost centre|cost center|subdepartment|sub department)',q)
    if m:
        if 'sub' in m[1]:
            from diagnostics import unit_profile
            return result('Headcount by department and subdepartment.',unit_profile(s))
        key=m[1].replace('centre','center').replace(' ','_');return result(f'Headcount by {m[1]}.',analytics(roles)['groups'][key])
    return None
