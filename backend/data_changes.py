"""Validated, reviewable updates; no implicit writes."""
import json,hashlib
from copy import deepcopy
from datetime import date
from pydantic import BaseModel,Field,ConfigDict
from engine import structure
from hris import PERSONAL_FIELDS
from redesign import Proposal,apply_patch
FIELDS=('job_title','department','sub_department','reports_to','business_priority','business_unit','division','location','grade','cost_center','employment_type','hire_date','fte',*PERSONAL_FIELDS)
class ManualEdit(BaseModel):
    model_config=ConfigDict(extra='forbid')
    role_id:str=Field(min_length=1,max_length=100)
    fields:dict[str,str|float|None]
def snapshot(roles,ret,source):return hashlib.sha256(json.dumps([roles,ret,source],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def edits(roles,items):
    out=deepcopy(roles); idx={r['role_id']:r for r in out}
    for item in items:
        if item.role_id not in idx:raise ValueError('Unknown position ID.')
        for k,v in item.fields.items():
            if k not in FIELDS:raise ValueError('Field not editable: '+k)
            if k=='fte':
                if v in ('',None):v=None
                else:
                    v=float(v)
                    if not 0<=v<=1:raise ValueError('FTE must be between 0 and 1.')
            else:
                if not isinstance(v,str):raise ValueError('Text field required: '+k)
                v=v.strip()
                if len(v)>400:raise ValueError('Field too long: '+k)
                if k in ('hire_date','date_of_birth','contract_end_date','probation_end_date') and v:date.fromisoformat(v)
            idx[item.role_id][k]=v
    s=structure(out)
    if not s['valid']:raise ValueError('; '.join(s['errors'][:12]))
    return out
def diff(before,after):
    b={r['role_id']:r for r in before};a={r['role_id']:r for r in after};rows=[]
    for rid in sorted(b.keys()|a.keys()):
        if rid not in b or rid not in a:
            r=a.get(rid,b.get(rid));rows.append({'role_id':rid,'field':'Position added' if rid in a else 'Position removed by import','before':b.get(rid,{}).get('job_title','—'),'after':a.get(rid,{}).get('job_title','—')});continue
        for k in (*FIELDS,'status','employee_id','employment_status',*sorted(k for k in b[rid].keys()|a[rid].keys() if k.startswith('custom__'))):
            if b[rid].get(k)!=a[rid].get(k):rows.append({'role_id':rid,'field':k,'before':b[rid].get(k),'after':a[rid].get(k)})
    return rows
def retention_diff(before,after):
    def index(rs):
        # Preserve even duplicate rows, which are deliberately flagged by retention diagnostics.
        counts={};out={}
        for r in rs:
            key=(r.get('department',''),r.get('sub_department',''));counts[key]=counts.get(key,0)+1;out[(*key,counts[key])]=r
        return out
    b=index(before);a=index(after);out=[]
    for k in sorted(b.keys()|a.keys()):
        for f in ('opening_headcount','closing_headcount','leavers','feedback_themes'):
            bv=b.get(k,{}).get(f);av=a.get(k,{}).get(f)
            if bv!=av:out.append({'department':k[0],'sub_department':k[1],'record':k[2],'field':f,'before':bv,'after':av})
        if (k in b)!=(k in a):out.append({'department':k[0],'sub_department':k[1],'record':k[2],'field':'record','before':'Present' if k in b else 'Absent','after':'Present' if k in a else 'Absent'})
    return out
