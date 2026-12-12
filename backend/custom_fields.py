"""Local custom-field schema, safe numeric summaries and workbook round-trip."""
import re, math
from datetime import date, datetime
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from hris import FIELDS, ALIASES, norm

PREFIX='custom__'
CATEGORIES=('Engagement','Performance','Development','Compensation','Career progression','Skills','Other')
def suggest(name):
    n=name.lower()
    for category,words in [('Engagement',('engagement','satisfaction')),('Performance',('performance','rating')),('Development',('training','learning')),('Compensation',('salary','compensation','pay')),('Career progression',('promotion','tenure')),('Skills',('skill','competency'))]:
        if any(w in n for w in words):return category
    return 'Other'
def key(name):return PREFIX+re.sub(r'[^a-z0-9]+','_',name.lower()).strip('_')
def field_value(value,kind):
    if value is None or value=='':return None
    if kind=='number':
        n=float(value)
        if not math.isfinite(n):raise ValueError('Use a finite number.')
        return n
    if kind=='date':return (value.date() if isinstance(value,datetime) else value if isinstance(value,date) else date.fromisoformat(str(value))).isoformat()
    if kind=='boolean':
        if str(value).lower() in ('true','yes','1'):return True
        if str(value).lower() in ('false','no','0'):return False
        raise ValueError('Use Yes or No.')
    return str(value)[:500]
def definitions(roles):
    fields={}
    for r in roles:
        fields.update(r.get('_custom_schema',{}))
    return fields

def summaries(roles,question,department='',sub=''):
    scope=[r for r in roles if r['status']=='occupied' and (not department or r['department']==department) and (not sub or r.get('sub_department')==sub)]
    out=[]
    for k,f in definitions(roles).items():
        if f.get('include') and not f.get('sensitive') and f['kind']=='number' and (f['name'].lower() in question.lower() or (f['category']!='Other' and f['category'].lower() in question.lower()) or ('retention' in question.lower() and f['category'] in ('Engagement','Performance','Development','Career progression'))):
            vs=[r.get(k) for r in scope if isinstance(r.get(k),(int,float)) and not isinstance(r.get(k),bool)]
            if len(vs)>=5:out.append({'field':f['name'],'category':f['category'],'count':len(vs),'eligible':len(scope),'mean':round(sum(vs)/len(vs),3),'note':'Descriptive current roster only; not evidence of causation or historical leaver characteristics.'})
    return out

def read_custom(ws,wb):
    known={norm(k) for k in ALIASES}|{norm(x) for a in ALIASES.values() for x in a}
    hdr=list(next(ws.iter_rows(values_only=True),()))
    meta={}
    if 'Custom Fields' in wb.sheetnames:
        for row in list(wb['Custom Fields'].values)[1:]:
            if len(row)>=5 and row[0]:meta[str(row[0])]=row
    fields={};indices={}
    for i,h in enumerate(hdr):
        if not h or norm(h) in known:continue
        name=str(h).strip()[:80];k=key(name)
        if not name or k==PREFIX or k in fields:raise ValueError('Duplicate or invalid custom column: '+name)
        if len(fields)>=40:raise ValueError('Maximum 40 custom fields.')
        m=meta.get(name);kind=str(m[1]) if m and m[1] in ('number','text','date','boolean') else 'text';category=str(m[2]) if m and m[2] in CATEGORIES else suggest(name)
        # Imported definitions always require review before AI sharing.
        fields[k]={'name':name,'kind':kind,'category':category,'include':False,'sensitive':True};indices[k]=i
    if not fields:return {},{}
    values={}
    for i,row in enumerate(ws.iter_rows(min_row=2,values_only=True),2):
        values[i]={k:field_value(row[j] if j<len(row) else None,fields[k]['kind']) for k,j in indices.items()}
    return fields,values

def export(roles,ret,history):
    from retention_centre import PERIOD_FIELDS, EXIT_FIELDS
    wb=Workbook();ws=wb.active;ws.title='Employees';schema=definitions(roles);keys=list(schema);ws.append(FIELDS+[schema[k]['name'] for k in keys]);ids={r['role_id']:r.get('employee_id') or r['role_id'] for r in roles if r['status']=='occupied'}
    for r in roles:
        if r['status']!='occupied':continue
        d={**r,'employee_id':ids[r['role_id']],'position_id':r['role_id'],'manager_id':ids.get(r['reports_to'],r['reports_to']),'employment_status':r.get('employment_status') if r.get('employment_status') not in ('not supplied',None) else 'Active'};ws.append([d.get(k) for k in FIELDS+keys])
    v=wb.create_sheet('Vacant Positions');vf=['position_id','job_title','department','sub_department','manager_position_id','business_priority'];v.append(vf)
    for r in roles:
        if r['status']=='vacant':v.append([r['role_id'],r['job_title'],r['department'],r.get('sub_department'),r['reports_to'],r.get('business_priority')])
    for name,sub in [('Retention',False),('Subdepartment Retention',True)]:
        sh=wb.create_sheet(name);f=['department']+(['sub_department'] if sub else [])+['opening_headcount','closing_headcount','leavers','feedback_themes'];sh.append(f)
        for r in ret:
            if bool(r.get('sub_department'))==sub:sh.append([r.get(k) for k in f])
    for name,f,k in [('Retention History',PERIOD_FIELDS,'periods'),('Separations',EXIT_FIELDS,'exits')]:
        sh=wb.create_sheet(name);sh.append(list(f))
        for i,r in enumerate(history.get(k,[]),1):sh.append([('HIST%05d'%i if col=='employee_id' else r.get(col)) for col in f])
    if history.get('synthetic'):wb.create_sheet('Fictional History Marker').append(['Fictional illustrative history'])
    sh=wb.create_sheet('Custom Fields');sh.append(['Name','Type','Category','Include in AI','Sensitive']);
    for f in schema.values():sh.append([f['name'],f['kind'],f['category'],f.get('include',False),f.get('sensitive',True)])
    for sh in wb:
        sh.freeze_panes='A2';sh.auto_filter.ref=sh.dimensions
        for cell in sh[1]:cell.fill=PatternFill('solid',fgColor='17243B');cell.font=Font(color='FFFFFF',bold=True);sh.column_dimensions[cell.column_letter].width=min(38,max(16,len(str(cell.value))+3))
        for row in sh.iter_rows(min_row=2):
            for cell in row:
                if cell.data_type=='f':cell.data_type='s'
    out=BytesIO();wb.save(out);return out.getvalue()
