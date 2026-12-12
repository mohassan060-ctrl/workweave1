"""Descriptive retention evidence, historical periods and approved actions. No predictions."""
from collections import Counter, defaultdict
from datetime import date, datetime
from io import BytesIO
import calendar, json, hashlib
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from engine import clean, number, retention
from diagnostics import retention_detail
from hris import rows, norm

PERIOD_FIELDS=('period_start','period_end','department','sub_department','opening_headcount','closing_headcount','leavers')
EXIT_FIELDS=('employee_id','department','sub_department','hire_date','separation_date','separation_type','separation_reason','employment_type','grade','location','feedback_theme')
TYPES=('Voluntary','Involuntary','Contract completion','Other / unknown')
REASONS=('Career progression','Compensation','Workload','Management concerns','Personal circumstances','Retirement','Contract completion','Other / unknown')
MIN_GROUP=10

def day(v):
    if isinstance(v,datetime):return v.date()
    if isinstance(v,date):return v
    return date.fromisoformat(clean(v))
def parse_history(raw):
    wb=load_workbook(BytesIO(raw),read_only=True,data_only=True)
    try:
        lookup={norm(n):n for n in wb.sheetnames}; periods=[]; exits=[]; seen=set(); issues=[]
        if 'retention history' in lookup:
            aliases={k:[] for k in PERIOD_FIELDS};aliases['sub_department']=['subdepartment','team']
            for i,r in rows(wb[lookup['retention history']],aliases,tuple(k for k in PERIOD_FIELDS if k!='sub_department')):
                try:a,b=day(r['period_start']),day(r['period_end'])
                except (ValueError,TypeError):raise ValueError(f'Retention History row {i}: invalid period dates.') from None
                if a>b:raise ValueError(f'Retention History row {i}: start after end.')
                d,u=clean(r['department']),clean(r.get('sub_department'));key=(a,b,d.casefold(),u.casefold())
                if not d or key in seen:raise ValueError(f'Retention History row {i}: missing department or duplicate period/unit.')
                seen.add(key);periods.append({'period_start':a.isoformat(),'period_end':b.isoformat(),'department':d,'sub_department':u,**{k:number(r.get(k)) for k in PERIOD_FIELDS[4:]}})
        # Overlap is not allowed for a given unit. Never double count overlapping periods.
        groups=defaultdict(list)
        for r in periods:groups[(r['department'].casefold(),r['sub_department'].casefold())].append(r)
        for group,rs in groups.items():
            rs.sort(key=lambda r:r['period_start'])
            if any(a['period_end']>=b['period_start'] for a,b in zip(rs,rs[1:])):raise ValueError('Overlapping historical periods for '+group[0]+' / '+group[1])
        if 'separations' in lookup:
            seen=set(); aliases={k:[] for k in EXIT_FIELDS};aliases['sub_department']=['subdepartment','team'];aliases['hire_date']=['joining date'];aliases['separation_date']=['exit date'];aliases['grade']=['job grade']
            for i,r in rows(wb[lookup['separations']],aliases,('employee_id','department','separation_date')):
                try:b=day(r['separation_date']);a=day(r['hire_date']) if clean(r.get('hire_date')) else None
                except (ValueError,TypeError):raise ValueError(f'Separations row {i}: invalid date.') from None
                if a and a>b:raise ValueError(f'Separations row {i}: hire date after separation.')
                eid=clean(r['employee_id']);d=clean(r['department']);key=(eid,b)
                if not eid or not d or key in seen:raise ValueError(f'Separations row {i}: missing ID/department or duplicate event.')
                seen.add(key)
                # IDs only used to detect duplicate events; never persist or send them.
                x={k:clean(r.get(k)) for k in EXIT_FIELDS if k!='employee_id'};x.update(hire_date=a.isoformat() if a else '',separation_date=b.isoformat())
                for k,opts in [('separation_type',TYPES),('separation_reason',REASONS)]:
                    val=next((v for v in opts if v.casefold()==x[k].casefold()),None)
                    if x[k] and val is None:issues.append(f'Row {i}: non-standard {k} classified Other / unknown.')
                    x[k]=val or 'Other / unknown'
                exits.append(x)
        return {'periods':periods,'exits':exits,'issues':issues[:100],'supplied':bool('retention history' in lookup or 'separations' in lookup),'synthetic':bool('fictional history marker' in lookup)}
    finally:wb.close()

def sample_history(ret):
    periods=[];exits=[];ix=0
    for r in ret:
        a,b,l=[r.get(k) for k in PERIOD_FIELDS[4:]]
        if a is None or b is None or l is None or a<=0 or a!=b:continue
        d,u=r['department'],r.get('sub_department','')
        # Synthetic monthly example: counts sum to the fictional annual totals.
        for m in range(1,13):
            n=(l*m)//12-(l*(m-1))//12
            start=date(2025,m,1);end=date(2025,m,calendar.monthrange(2025,m)[1])
            periods.append(dict(period_start=start.isoformat(),period_end=end.isoformat(),department=d,sub_department=u,opening_headcount=a,closing_headcount=b,leavers=n))
            if not u:
                for j in range(n):
                    ix+=1;exits.append(dict(department=d,sub_department='',hire_date=date(2020+ix%5,1,1).isoformat(),separation_date=end.isoformat(),separation_type=TYPES[0 if ix%5 else 1],separation_reason=REASONS[0 if ix%4 in (0,1) else 1 if ix%4==2 else 2],employment_type=['Permanent','Fixed term'][ix%2],grade='G'+str(3+ix%4),location=['Karachi','Lahore','Islamabad'][ix%3],feedback_theme=''))
    return {'periods':periods,'exits':exits,'issues':[],'supplied':True,'synthetic':True}

def scope(rows,department='',sub_department=''):
    return [r for r in rows if (not department or r['department']==department) and (not sub_department or r.get('sub_department')==sub_department)]
def rate_rows(rs,threshold):
    return [{**r,**{k:v for k,v in retention([{**r,'sub_department':''}],threshold)[0].items() if k not in ('sub_department','department')}} for r in rs]
def weighted(rs):
    valid=[r for r in rs if r['retention'] is not None];avg=sum(r['average_headcount'] for r in valid);l=sum(r['leavers'] for r in valid)
    return {'retention':round(100*(1-l/avg),2) if avg else None,'leavers':l if valid else None,'assessed':len(valid),'reported':len(rs),'average_headcount':avg if valid else None}
def quarterly(rs,threshold):
    groups=defaultdict(list)
    for r in rs:
        a,b=day(r['period_start']),day(r['period_end']);q=(a.month-1)//3+1
        if a.year==b.year and (b.month-1)//3+1==q:groups[(r['department'],r.get('sub_department',''),a.year,q)].append(r)
    out=[]
    for (d,u,y,q),items in sorted(groups.items()):
        items.sort(key=lambda r:r['period_start']);start=date(y,3*q-2,1);m=3*q;end=date(y,m,calendar.monthrange(y,m)[1]);full=day(items[0]['period_start'])==start and day(items[-1]['period_end'])==end
        full=full and all((day(b['period_start'])-day(a['period_end'])).days==1 and a['closing_headcount']==b['opening_headcount'] for a,b in zip(items,items[1:]))
        complete=full and all(r['retention'] is not None for r in items)
        val=rate_rows([dict(department=d,sub_department=u,opening_headcount=items[0]['opening_headcount'],closing_headcount=items[-1]['closing_headcount'],leavers=sum(r['leavers'] for r in items) if complete else None)],threshold)[0]
        out.append(dict(department=d,sub_department=u,quarter=f'{y} Q{q}',retention=val['retention'],complete=complete,reason=val['reason'] if complete else 'Incomplete or discontinuous quarter'))
    return out

def analyse(ret,roles,history,threshold=85,department='',sub_department='',start='',end=''):
    detail=retention_detail(ret,threshold,roles);parent=scope(detail['departments'],department);subs=scope(detail['subdepartments'],department,sub_department);current=subs if sub_department else parent
    all_hist=scope(history.get('periods',[]),department,sub_department)
    if not sub_department:all_hist=[r for r in all_hist if not r.get('sub_department')]
    all_hist=[r for r in all_hist if (not start or r['period_start']>=start) and (not end or r['period_end']<=end)]
    hist=rate_rows(all_hist,threshold);by=defaultdict(list)
    for r in hist:by[(r['period_start'],r['period_end'])].append(r)
    expected={r['department'] for r in current} or {r['department'] for r in hist}
    trends=[]
    for (a,b),rs in sorted(by.items()):
        w=weighted(rs);trends.append(dict(period_start=a,period_end=b,**w,complete=bool(expected) and {r['department'] for r in rs if r['retention'] is not None}==expected,units=[dict(department=r['department'],retention=r['retention'],leavers=r['leavers']) for r in rs]))
    exits=[r for r in scope(history.get('exits',[]),department,sub_department) if (not start or r['separation_date']>=start) and (not end or r['separation_date']<=end)]
    def counts(key):
        return [{'label':k,'count':v} for k,v in sorted(Counter(r.get(key) or 'Not supplied' for r in exits).items(),key=lambda x:(-x[1],x[0]))]
    tenure=Counter()
    for r in exits:
        years=(day(r['separation_date'])-day(r['hire_date'])).days/365.25 if r.get('hire_date') else None
        tenure['Unknown' if years is None else '<1 year' if years<1 else '1–<3 years' if years<3 else '3–<5 years' if years<5 else '5+ years']+=1
    small=bool(exits) and len(exits)<MIN_GROUP
    breakdown={} if small else {k:counts(k) for k in ('separation_type','separation_reason','grade','location','employment_type','department','sub_department')}
    if not small and exits:breakdown['tenure']=[{'label':k,'count':v} for k,v in tenure.items()]
    # suppress individual-sized buckets; keep only aggregate counts in local UI and reports.
    for k,items in breakdown.items():
        hidden=sum(x['count'] for x in items if x['count']<5);breakdown[k]=[x for x in items if x['count']>=5]+([{'label':'Other / suppressed groups','count':hidden}] if hidden>=5 else [])
    return {'threshold':threshold,'scope':[department,sub_department],'historical_filter':[start,end],'summary':weighted(current),'alerts':sum(r['alert'] for r in current),'current':current,'subdepartments':subs,'coverage':detail['summary'],'reconciliation':scope(detail['reconciliation'],department),'trends':trends,'heatmap':quarterly(hist,threshold),'exit_count':len(exits),'exit_small_group':small,'breakdowns':breakdown,'history_issues':history.get('issues',[]),'synthetic':history.get('synthetic',False),'history_supplied':history.get('supplied',False),'notes':['Current retention is a turnover-derived proxy, not cohort survival. Current sheet represents one unspecified reporting period; historical date filters apply only to historical and separation records.','Historical rate = 100 − leavers / average opening and closing headcount × 100. Periods are not annualised. Partial coverage is labelled. Quarterly rates require complete contiguous periods and matching boundary headcounts. The displayed target is illustrative for historical intervals; choose a period-appropriate threshold before interpreting it.','Departure breakdowns are counts, not segment-specific turnover rates. Small groups and small categories are suppressed. Exit reasons are reported evidence, not established causes.']}

def cloud_evidence(a):
    # Only aggregate quantitative fields and standardised categories; never exit text or IDs.
    keys=('department','sub_department','retention','turnover','leavers','average_headcount','gap_pp','status')
    publishable=lambda rows:[{k:r.get(k) for k in keys} for r in rows if not r.get('small_group') and r.get('retention') is not None and (r.get('average_headcount') or 0)>=MIN_GROUP]
    current=publishable(a['current']); subs=publishable(a['subdepartments'])
    # Avoid reconstructing suppressed groups by forwarding unfiltered totals or raw rows.
    return {'scope':a['scope'],'historical_filter':a.get('historical_filter',[]),'threshold':a['threshold'],'current':current,'subdepartment_evidence':subs,'historical_periods':[{k:r[k] for k in ('period_start','period_end','retention','leavers','assessed','reported','complete')} for r in a['trends'] if (r.get('average_headcount') or 0)>=MIN_GROUP],'exit_composition':{k:v for k,v in a['breakdowns'].items() if k in ('separation_type','separation_reason','tenure')},'missing_departments':a['coverage']['missing_departments'],'history_issues':a['history_issues'],'notes':a['notes'],'retrieval_sources':['Current retention snapshot (publishable groups only)','Scoped subdepartment aggregates','Dated historical aggregates','Suppressed separation categories where available'],'data_coverage':{'current_units_retrieved':len(current),'current_units_reported':len(a['current']),'history_supplied':a.get('history_supplied',False),'separation_breakdown_available':bool(a['breakdowns']),'fictional_history':a.get('synthetic',False)}}


def add_sheets(raw, history=None):
    wb=load_workbook(BytesIO(raw));history=history or {}
    for name,fields,key in [('Retention History',PERIOD_FIELDS,'periods'),('Separations',EXIT_FIELDS,'exits')]:
        ws=wb.create_sheet(name);ws.append(fields)
        for i,r in enumerate(history.get(key,[]),1):ws.append([('HIST%05d'%i if f=='employee_id' else r.get(f,'')) for f in fields])
        ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
        for cell in ws[1]:cell.fill=PatternFill('solid',fgColor='183543');cell.font=Font(color='FFFFFF',bold=True);ws.column_dimensions[cell.column_letter].width=max(17,len(cell.value)+3)
    if history.get('synthetic'):
        marker=wb.create_sheet('Fictional History Marker');marker.append(['Fictional illustrative history — not employee records.'])
    if 'Instructions' in wb.sheetnames:
        ws=wb['Instructions'];ws.append(['Retention History','Optional. One non-overlapping period per department/subdepartment; ISO dates, opening/closing headcount, leavers.']);ws.append(['Separations','Optional. Pseudonymous employee ID (duplicate check only), department and separation date required. Standard separation types: '+', '.join(TYPES)]);ws.append(['Separation reasons',', '.join(REASONS)+'. Do not include personal information.'])
    out=BytesIO();wb.save(out);return out.getvalue()

def history_hash(history):return hashlib.sha256(json.dumps(history,sort_keys=True).encode()).hexdigest()
