"""Deterministic, intentionally narrow additive hierarchy planner. No external calls."""
import re
from uuid import uuid4
from redesign import Proposal, NewRole

BRIEF=re.compile(r'\b(?:include|add|create|establish|introduce)\s+(.+?)\s+all\s+with\s+(?:a|one|1)\s+head(?:\s+position)?\s+and\s+(\d+|two|three|one)\s+unit\s+heads?\s*[.,;]?\s*(?:all\s+)?report(?:ing)?\s+to\s+(.+?)[.!?]*$',re.I)

def plan(question,roles):
    m=BRIEF.search(' '.join(question.split()))
    if not m:return None
    if re.search(r'\b(?:remove|delete|abolish|eliminate|replace|transfer|merge|split|move|reassign|rename|not|instead)\b',question,re.I):return None
    names=[re.sub(r'\s+departments?$', '',x.strip(),flags=re.I).strip() for x in re.split(r'\s*,\s*|\s+and\s+',m[1],flags=re.I) if x.strip()]
    if not names or len(names)>10 or any(not n or len(n)>100 for n in names) or len({n.casefold() for n in names})!=len(names):raise ValueError('Please specify distinct department names.')
    count={'one':1,'two':2,'three':3}.get(m[2].lower())
    if count is None:count=int(m[2])
    if not 1<=count<=10 or len(names)*(count+1)>50:raise ValueError('Please specify up to 50 new positions in one request.')
    title=m[3].strip();matches=[r for r in roles if r['job_title'].casefold().strip()==title.casefold()]
    if len(matches)!=1:raise ValueError('Please specify the exact, unique manager job title. I could not identify a single '+title+' in the current structure.')
    parent=matches[0]; additions=[]
    for name in names:
        if any(name.casefold() in {r.get('department','').casefold(),r.get('sub_department','').casefold()} for r in roles):raise ValueError('A unit called '+name+' already exists. Clarify whether it should be retained or redesigned.')
        rid='NEW_'+uuid4().hex[:16];additions.append(NewRole(role_id=rid,job_title='Head of '+name,department=name,reports_to=parent['role_id']))
        for i in range(1,count+1):additions.append(NewRole(role_id='NEW_'+uuid4().hex[:16],job_title=name+' Unit Head '+str(i),department=name,sub_department='Unit '+str(i),reports_to=rid))
    return Proposal(additions=additions,rationale='Prepared an additive redesign: '+', '.join(names)+' report to '+parent['job_title']+'. Each department has one head and '+str(count)+' unit head(s) reporting to its departmental head. Existing positions and reporting lines are retained. Review the proposed departments before approving the draft.',risks=['New positions are vacant planning roles; budget and mandates require approval.'],limitations=['Unit names are placeholders; no existing roles have been reassigned.'])
