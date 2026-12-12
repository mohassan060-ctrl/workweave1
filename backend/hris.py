"""HRIS export adapter. One active employee per occupied position; personal master fields remain local."""
from collections import Counter,defaultdict
from datetime import date,datetime
from io import BytesIO
import math,re
from openpyxl import load_workbook,Workbook
from openpyxl.styles import Font,PatternFill
from engine import clean,number

ALIASES={
 'employee_id':['employee id','employee number','personnel number','person number','worker id','user id','userid'],
 'job_title':['job title','designation','position title','job classification','job'],
 'department':['department','department name','org unit','organizational unit','organisation unit'],
 'sub_department':['sub department','subdepartment','sub division','team','section'],
 'manager_id':['manager id','manager employee id','reports to','reports to id','supervisor id','line manager id','managerid'],
 'position_id':['position id','position code','position number'],
 'business_unit':['business unit','business unit name'], 'division':['division'], 'location':['location','work location','office'], 'cost_center':['cost center','cost centre'], 'grade':['grade','job grade','pay grade','job level'], 'employment_type':['employment type','worker type','contract type','regular temporary'], 'employment_status':['employment status','employee status','status'], 'hire_date':['hire date','joining date','date of joining','start date'], 'fte':['fte','full time equivalent'], 'business_priority':['business priority','strategic priority']}
ALIASES.update({'employee_name':['employee name','full name','name','display name'], 'first_name':['first name','given name'], 'last_name':['last name','surname','family name'], 'work_email':['work email','business email','corporate email','email address'], 'work_phone':['work phone','office phone','business phone','extension'], 'date_of_birth':['date of birth','birth date','dob'], 'gender':['gender','sex'], 'nationality':['nationality','citizenship'], 'contract_end_date':['contract end date','contract expiry date'], 'probation_end_date':['probation end date','probation expiry date']})
FIELDS=['employee_id','employee_name','first_name','last_name','job_title','department','sub_department','manager_id','position_id']+[k for k in ALIASES if k not in ('employee_id','employee_name','first_name','last_name','job_title','department','sub_department','manager_id','position_id')]
PERSONAL_FIELDS=('employee_name','first_name','last_name','work_email','work_phone','date_of_birth','gender','nationality','contract_end_date','probation_end_date')
def norm(v):return re.sub(r'[^a-z0-9]+',' ',clean(v).lower()).strip()
def rows(ws,aliases,required):
    it=ws.iter_rows(values_only=True); header=[norm(x) for x in next(it,())]; idx={}
    for k,names in aliases.items():
        matches=[i for i,x in enumerate(header) if x in {norm(k),*(norm(n) for n in names)}]
        if len(matches)>1:raise ValueError(f'{ws.title}: ambiguous columns for {k}.')
        if matches:idx[k]=matches[0]
    if any(k not in idx for k in required):raise ValueError(f'{ws.title}: missing columns: '+', '.join(k for k in required if k not in idx))
    for i,row in enumerate(it,2):
        if i>5001:raise ValueError('Maximum 5,000 rows per sheet.')
        if any(v is not None and v!='' for v in row):yield i,{k:row[j] if j<len(row) else None for k,j in idx.items()}
def parse_hris(raw):
    wb=load_workbook(BytesIO(raw),read_only=True,data_only=True)
    try:
        lookup={norm(n):n for n in wb.sheetnames}; sheet=next((lookup[k] for k in ('employees','employee master','employee data','employee master data','job information','workforce') if k in lookup),None)
        if sheet is None:return None
        from custom_fields import read_custom
        custom_schema, custom_values=read_custom(wb[sheet],wb)
        active=[]; seen=set(); excluded=0
        for i,r in rows(wb[sheet],ALIASES,('employee_id','job_title','department','manager_id')):
            eid=clean(r.get('employee_id'));status=norm(r.get('employment_status'))
            if not eid or eid in seen:raise ValueError(f'Employee row {i}: missing or duplicate employee ID.')
            seen.add(eid)
            if status in ('terminated','inactive','separated','retired','resigned','former','exited'):excluded+=1;continue
            if status not in ('','active','employed','on leave','leave','probation','suspended'):raise ValueError(f'Employee row {i}: unsupported employment status. Map to Active, On Leave or Terminated.')
            d={k:clean(r.get(k)) for k in FIELDS};d['employee_id']=eid;d['position_id']=d['position_id'] or eid;d['employment_status']=status or 'not supplied'
            f=r.get('fte');d['fte']=None
            if f is not None and clean(f):
                try: n=float(f);assert not isinstance(f,bool) and math.isfinite(n) and 0<=n<=1;d['fte']=n
                except Exception:raise ValueError(f'Employee row {i}: FTE must be between 0 and 1.') from None
            h=r.get('hire_date');d['hire_date']=''
            if h is not None and clean(h):
                try:d['hire_date']=(h.date() if isinstance(h,datetime) else h if isinstance(h,date) else date.fromisoformat(clean(h))).isoformat()
                except Exception:raise ValueError(f'Employee row {i}: use an Excel date or YYYY-MM-DD for hire date.') from None
            for field in ('date_of_birth','contract_end_date','probation_end_date'):
                val=r.get(field);d[field]=''
                if val is not None and clean(val):
                    try:d[field]=(val.date() if isinstance(val,datetime) else val if isinstance(val,date) else date.fromisoformat(clean(val))).isoformat()
                    except ValueError:raise ValueError(f'Employee row {i}: use an Excel date or YYYY-MM-DD for {field}.') from None
            d['employee_name']=d['employee_name'] or ' '.join(x for x in (d['first_name'],d['last_name']) if x)
            d['_row']=i
            if custom_schema:d.update(custom_values.get(i,{}));d['_custom_schema']=custom_schema
            active.append(d)
        if not active:raise ValueError('No current employee records.')
        ids={r['employee_id']:r['position_id'] for r in active}
        if len(set(ids.values()))!=len(ids):raise ValueError('Multiple employees assigned to one position are not supported in this prototype. Supply unique position IDs.')
        roles=[]
        for r in active:
            p=r['manager_id'];
            if p and p not in ids:raise ValueError(f"Employee row {r['_row']}: manager ID is not in the current roster.")
            roles.append({**{k:v for k,v in r.items() if k not in ('manager_id','position_id')},'role_id':r['position_id'],'reports_to':ids[p] if p else '', 'status':'occupied','data_model':'employee_master','excluded_records':excluded})
        # Optional authorised vacant positions, reporting by position ID (not employee ID).
        if 'vacant positions' in lookup:
            a={'role_id':['position id','position code'],'job_title':ALIASES['job_title'],'department':ALIASES['department'],'sub_department':ALIASES['sub_department'],'reports_to':['manager position id','reports to position id'],'business_priority':ALIASES['business_priority']}
            for i,r in rows(wb[lookup['vacant positions']],a,('role_id','job_title','department','reports_to')):
                roles.append({'business_priority':'',**{k:clean(v) for k,v in r.items()},'_row':i,'status':'vacant','data_model':'employee_master'})
        ret=[]
        if 'retention' in lookup:
            a={k:[] for k in ('department','opening_headcount','closing_headcount','leavers','feedback_themes')}
            for i,r in rows(wb[lookup['retention']],a,('department','opening_headcount','closing_headcount','leavers')):
                ret.append({'department':clean(r['department']),'feedback_themes':clean(r.get('feedback_themes')),'_row':i,**{k:number(r.get(k)) for k in ('opening_headcount','closing_headcount','leavers')}})
        if 'subdepartment retention' in lookup:
            a={k:[] for k in ('department','opening_headcount','closing_headcount','leavers','feedback_themes')};a['sub_department']=ALIASES['sub_department']
            for i,r in rows(wb[lookup['subdepartment retention']],a,('department','sub_department','opening_headcount','closing_headcount','leavers')):
                if not clean(r['department']) or not clean(r['sub_department']):raise ValueError(f'Subdepartment Retention row {i}: department and subdepartment required.')
                ret.append({'department':clean(r['department']),'sub_department':clean(r['sub_department']),'feedback_themes':clean(r.get('feedback_themes')),'_row':i,**{k:number(r.get(k)) for k in ('opening_headcount','closing_headcount','leavers')}})
        return roles,ret
    finally:wb.close()

def analytics(roles,as_of=None):
    today=as_of or date.today(); people=[r for r in roles if r['status']=='occupied']; n=len(people); model=any(r.get('data_model')=='employee_master' for r in roles)
    ftes=[r['fte'] for r in people if r.get('fte') is not None]; tenures=[];groups={}
    for r in people:
        if r.get('hire_date'):
            days=(today-date.fromisoformat(r['hire_date'])).days
            if days>=0:tenures.append(days/365.25)
    for k in ('business_unit','division','location','cost_center','grade','employment_type','employment_status'):
        groups[k]=[{k:v,'headcount':c} for v,c in sorted(Counter(r.get(k) or 'Not supplied' for r in people).items())]
    return {'data_model':'HR employee master' if model else 'Legacy position template','as_of':today.isoformat(),'headcount':n,'fte':round(sum(ftes),2) if len(ftes)==n and n else None,'known_fte':round(sum(ftes),2),'fte_coverage':len(ftes),'average_tenure':round(sum(tenures)/len(tenures),2) if tenures else None,'tenure_coverage':len(tenures),'excluded_records':max((r.get('excluded_records',0) for r in roles),default=0),'vacancy_scope':'Uploaded authorised vacant positions only' if model else 'Uploaded position inventory','groups':groups}

def design_analysis(s):
    roles=s['roles']; total=len(roles); d=defaultdict(list); dept_by_id={r['role_id']:r['department'] for r in roles}
    for r in roles:d[r['department']].append(r)
    return {'layers':[{'level':k,'positions':len(v),'occupied':sum(r['status']=='occupied' for r in v),'managers':sum(r['span']>0 for r in v)} for k in sorted({r['depth'] for r in roles}) for v in [[r for r in roles if r['depth']==k]]], 'departments':[{'department':k,'positions':len(v),'headcount':sum(r['status']=='occupied' for r in v),'managers':sum(r['span']>0 for r in v),'max_level':max(r['depth'] for r in v),'span_flags':sum(r['span_flag'] in ('High','Low') for r in v),'vacancies':sum(r['status']=='vacant' for r in v)} for k,v in sorted(d.items())], 'manager_share':round(100*s['metrics']['managers']/total,1) if total else None,'single_report_managers':sum(r['span']==1 for r in roles),'cross_department_lines':sum(1 for r in roles if r['reports_to'] and dept_by_id.get(r['reports_to'],r['department'])!=r['department'])}

def template(legacy,ret):
    wb=Workbook();ws=wb.active;ws.title='Employees';ws.append(FIELDS)
    units=sample_units(legacy)
    for i,r in enumerate(legacy):
        if r['status']!='occupied':continue
        d={**r,'sub_department':units[r['role_id']],'employee_id':'E'+r['role_id'],'manager_id':'E'+r['reports_to'] if r['reports_to'] else '', 'position_id':r['role_id'],'business_unit':'Corporate' if r['department'] in ('Finance','Human Resources','Legal','Executive Office') else 'Commercial & Operations','division':r['department'],'location':['Karachi','Lahore','Islamabad'][i%3],'cost_center':'CC-'+r['department'].replace(' ','-'),'grade':'G'+str(6-(i%4)),'employment_type':'Permanent' if i%9 else 'Fixed term','employment_status':'Active','hire_date':date(2018+i%8,1+i%12,1),'fte':1.0}
        first=['Ayaan','Mariam','Hamza','Sara','Bilal','Ayesha','Zain','Hira','Omar','Sana','Ali','Noor','Fahad','Zara'][i%14];last=['Khan','Ahmed','Malik','Raza','Hussain','Iqbal','Shah','Siddiqui','Mirza','Sheikh'][i//14%10]
        d.update(employee_name=first+' '+last,first_name=first,last_name=last,work_email=f'employee{i+1:03d}@example.invalid',work_phone=f'EXT-{1000+i}',date_of_birth=date(1975+i%29,1+i%12,1),gender='',nationality='',contract_end_date='',probation_end_date='')
        ws.append([d.get(k,'') for k in FIELDS])
    vs=wb.create_sheet('Vacant Positions');vs.append(['position_id','job_title','department','sub_department','manager_position_id','business_priority'])
    for r in legacy:
        if r['status']=='vacant':vs.append([r['role_id'],r['job_title'],r['department'],units[r['role_id']],r['reports_to'],r.get('business_priority','')])
    rs=wb.create_sheet('Retention');fields=['department','opening_headcount','closing_headcount','leavers','feedback_themes'];rs.append(fields)
    for r in ret:rs.append([r.get(k) for k in fields])
    sr=wb.create_sheet('Subdepartment Retention');sr.append(['department','sub_department',*fields[1:]])
    for x in sample_retention(legacy,ret,units):sr.append([x.get(k) for k in ('department','sub_department',*fields[1:])])
    ins=wb.create_sheet('Instructions');ins.append(['WorkWeave HR master export','Guidance']);
    for a,b in [('Employees','One row per employee. Employee ID, job title, department and manager ID columns required. Only top employee has blank manager ID. Use pseudonymous IDs.'),('Position ID','Optional; defaults to employee ID. Unique per employee. Vacant positions use manager position ID.'),('Employment status','Active / On Leave / Terminated. Terminated and inactive rows excluded; blank assumes current roster.'),('FTE','Decimal 0–1. Blank is unknown, not zero.'),('Hire date','Excel date or YYYY-MM-DD. Tenure uses current date.'),('Retention','One department per common reporting period; opening, closing and leavers. Missing values stay unknown.'),('Subdepartment','Optional team or section in Employees and Vacant Positions. Use parent department plus subdepartment as unique group.'),('Subdepartment Retention','Optional actual group-level counts for same period. Do not sum these with department totals.'),('Privacy','Optional employee names, work contacts and basic employment fields are retained locally. Do not upload national IDs, bank details, private contact details or salary data. External AI uses allow-listed role or aggregate evidence only; real organisational data requires authorised sharing.')]:ins.append([a,b])
    for sh in wb:
        sh.freeze_panes='A2';sh.auto_filter.ref=sh.dimensions
        for cell in sh[1]:cell.fill=PatternFill('solid',fgColor='183543');cell.font=Font(color='FFFFFF',bold=True)
        for col in sh.columns:
            sh.column_dimensions[col[0].column_letter].width=min(60,max(15,max(len(str(c.value or '')) for c in col)+2))
    out=BytesIO();wb.save(out);return out.getvalue()

def workforce_answer(question,roles):
    q=question.lower();
    if any(t in q for t in ('headcount','how many','employees','people')) and not any(t in q for t in ('retention','turnover','manager','report','level','vacan','position','fte','tenure')):
        groups=Counter((r['department'],r.get('sub_department') or 'Not supplied') for r in roles if r['status']=='occupied'); matches=[(d,u,n) for (d,u),n in groups.items() if u!='Not supplied' and re.search(r'(?<!\w)'+re.escape(u.lower())+r'(?!\w)',q)]; depts={d for d,u in groups if re.search(r'(?<!\w)'+re.escape(d.lower())+r'(?!\w)',q)}
        if depts:matches=[x for x in matches if x[0] in depts]
        if 'by subdepartment' in q or 'by sub department' in q or 'by sub-department' in q:matches=[(d,u,n) for (d,u),n in groups.items() if not depts or d in depts]
        if matches:return {'answer':'Current occupied positions by department and subdepartment.','rows':[{'department':d,'sub_department':u,'headcount':n} for d,u,n in sorted(matches)]}
    supported=any(t in q for t in ('fte','full time equivalent','tenure','by location','by office','by grade','by job grade','by employment type','by contract type','by business unit','by cost center','by cost centre','by division'));
    if not supported:return None
    occupied=[r for r in roles if r['status']=='occupied']; matches=[d for d in sorted({r['department'] for r in occupied}) if re.search(r'(?<!\w)'+re.escape(d.lower())+r'(?!\w)',q)]
    if matches:occupied=[r for r in occupied if r['department'] in matches]
    elif re.search(r'\b(?:in|for)\s+(?:the\s+)?\w+',q) and not any(x in q for x in ('all departments','the organisation','the organization','the workforce')):return {'answer':'No matching department identified. Specify an exact department or ask for the organisation-wide metric.','rows':[]}
    label=', '.join(matches) if matches else 'Current workforce'; a=analytics(occupied)
    if 'fte' in q or 'full time equivalent' in q:return {'answer':f"{label}: {'FTE unavailable (incomplete data)' if a['fte'] is None else str(a['fte'])+' FTE'}. Coverage: {a['fte_coverage']}/{a['headcount']} employees.",'rows':[]}
    if 'tenure' in q:return {'answer':f"{label}: {'Tenure unavailable' if a['average_tenure'] is None else str(a['average_tenure'])+' years average tenure among known records'}. Coverage: {a['tenure_coverage']}/{a['headcount']} employees.",'rows':[]}
    for field,terms in [('location',('by location','by office')),('grade',('by grade','by job grade')),('employment_type',('by employment type','by contract type')),('business_unit',('by business unit',)),('cost_center',('by cost center','by cost centre')),('division',('by division',))]:
        if any(t in q for t in terms):return {'answer':f'{label}: headcount grouped by {field.replace("_"," ")}. Missing fields remain Not supplied.','rows':a['groups'][field]}
    return None


def sample_units(roles):
    # Fictional sample: each direct team lead defines a functional section; department heads are administration.
    byid={r['role_id']:r for r in roles}; out={}
    names={'Finance':['Accounting','Financial Planning'],'Human Resources':['People Operations','Talent Management'],'Marketing':['Digital Marketing','Communications','Brand Management'],'Sales':['Enterprise Sales','SME Sales','Channel Sales'],'Operations':['Service Delivery','Process Management','Quality Assurance'],'Technology':['Engineering','IT Operations','Data & Analytics'],'Legal':['Legal Advisory','Compliance'],'Customer Support':['Customer Service','Client Success']}
    for dept in sorted({r['department'] for r in roles}):
        head=next((r for r in roles if r['department']==dept and (not r['reports_to'] or byid[r['reports_to']]['department']!=dept)),None)
        if not head:continue
        leads=[r for r in roles if r['reports_to']==head['role_id'] and r['department']==dept]; labels=names.get(dept,[]); mapping={r['role_id']:labels[i] if i<len(labels) else f'Team {i+1}' for i,r in enumerate(leads)}
        for r in roles:
            if r['department']!=dept:continue
            cur=r['role_id']
            while cur not in mapping and cur!=head['role_id'] and cur in byid:cur=byid[cur]['reports_to']
            out[r['role_id']]=mapping.get(cur,'Department Office')
    return out

def sample_retention(roles,ret,units):
    # Synthetic illustrative split, not inferred in real imports. Totals reconcile to department figures.
    for r in ret:
        if r['opening_headcount'] is None or r['closing_headcount'] is None or r['leavers'] is None:continue
        counts=Counter(units[x['role_id']] for x in roles if x['department']==r['department'] and x['status']=='occupied'); groups=sorted(counts,key=lambda k:(-counts[k],k))
        if not groups or sum(counts.values())!=r['opening_headcount'] or sum(counts.values())!=r['closing_headcount']:continue
        remaining=r['leavers']
        for k in groups:
            n=counts[k]; l=min(remaining,n);remaining-=l
            yield {'department':r['department'],'sub_department':k,'opening_headcount':n,'closing_headcount':n,'leavers':l,'feedback_themes':''}
