"""Local conversation library. Plain text only, no executable HTML or credentials."""
import json,re
from datetime import datetime,timezone
from uuid import uuid4
from typing import Literal
from pydantic import BaseModel,Field
from fastapi import HTTPException

Module=Literal['od','retention','ask','unified','data']
SECRET=re.compile(r'(?:sk-ant-[A-Za-z0-9_\-]{12,}|AIza[A-Za-z0-9_\-]{25,}|sk-[A-Za-z0-9_\-]{20,})')
def clean(value):
    return SECRET.sub('[credential redacted]',value)
def now():return datetime.now(timezone.utc).isoformat()
class Create(BaseModel):
    module:Module
class Rename(BaseModel):
    title:str=Field(min_length=1,max_length=100)
    revision:int
class RetentionContext(BaseModel):
    threshold:float=Field(85,ge=0,le=100)
    department:str=Field(default='',max_length=180)
    sub_department:str=Field(default='',max_length=180)
    start:str=Field(default='',max_length=10)
    end:str=Field(default='',max_length=10)
    workspace_revision:str=Field(max_length=200)
    business_context:str=Field(default='',max_length=4000)
    analysis:dict

class Turn(BaseModel):
    question:str=Field(min_length=1,max_length=2000)
    answer:str=Field(max_length=100000)
    focus_key:str=Field(default='',max_length=4000)
    retention_context:RetentionContext|None=None
    scenario_id:str=Field(default='',max_length=64)
    pending_id:str=Field(default='',max_length=64)
    scope:Literal['od','retention','workforce','general']='general'
    intent:Literal['auto','advice','redesign','revise']='auto'
    offer_chart:bool=False
    chart_change:dict|None=None
    setup_stage:str=Field(default='',max_length=40)
    setup_options:list[str]=Field(default_factory=list,max_length=20)
    sources:list[str]=Field(default_factory=list,max_length=100)
    provider:str=Field(default="",max_length=100)
    draft_context_id:str=Field(default='',max_length=64)
    draft_context_revision:int=Field(0,ge=0)
class Append(BaseModel):
    revision:int
    turn:Turn
class Link(BaseModel):
    revision:int
    review_id:str=Field(min_length=1,max_length=64)

def read(c,cid):
    r=c.execute('SELECT payload FROM conversations WHERE id=?',(cid,)).fetchone()
    if not r:raise HTTPException(404,'Conversation not found.')
    return json.loads(r[0])
def write(c,p):
    c.execute('UPDATE conversations SET payload=? WHERE id=?',(json.dumps(p,ensure_ascii=False),p['id']))
def public(p,key):
    from agent import concrete_chart_change
    return {**p,'turns':[{**t,'offer_chart':bool(t.get('offer_chart') and concrete_chart_change(t.get('chart_change')))} for t in p['turns']],'archived':p['workspace']!=key}
def check(p,key,rev):
    if p['workspace']!=key:raise HTTPException(409,'This conversation belongs to an earlier data snapshot. Start a new chat to use current data.')
    if p['revision']!=rev:raise HTTPException(409,'Conversation changed in another window. Reopen it before continuing.')
def create(c,module,key):
    p={'id':uuid4().hex,'module':module,'workspace':key,'title':'New conversation','created':now(),'updated':now(),'revision':1,'turns':[],'review_ids':[]}
    c.execute('INSERT INTO conversations VALUES(?,?)',(p['id'],json.dumps(p)))
    return public(p,key)
def append(c,cid,q,key):
    p=read(c,cid);check(p,key,q.revision)
    if len(p['turns'])>=200:raise HTTPException(422,'Conversation has 200 turns. Start a new chat; this history remains available.')
    t=q.turn.model_dump();t['question']=clean(t['question']);t['answer']=clean(t['answer']);t['focus_key']=clean(t['focus_key'])
    if t['pending_id'] and (p['module'] not in ('od','unified','data') or t['scope']!='od' or not c.execute('SELECT 1 FROM od_pending WHERE id=?',(t['pending_id'],)).fetchone()):raise HTTPException(422,'Invalid pending proposal link.')
    if t['scenario_id']:
        if p['module'] not in ('od','unified','data') or t['scope']!='od' or not c.execute('SELECT 1 FROM scenarios WHERE id=?',(t['scenario_id'],)).fetchone():raise HTTPException(422,'Invalid scenario link.')
    if t.get('retention_context'):
        from agent import Advice
        if p['module'] not in ('retention','unified','data') or t['scope']!='retention' or t['retention_context']['workspace_revision']!=key:raise HTTPException(409,'Retention analysis data changed.')
        try:t['retention_context']['analysis']=Advice.model_validate(t['retention_context']['analysis']).model_dump()
        except ValueError:raise HTTPException(422,'Invalid retention analysis.') from None
        t['retention_context']=json.loads(clean(json.dumps(t['retention_context'],ensure_ascii=False)))
    allowed={'od':('od',),'retention':('retention',),'ask':('general','workforce'),'unified':('od','retention','general','workforce'),'data':('od','retention','general','workforce')}
    if t['scope'] not in allowed[p['module']]:raise HTTPException(422,'Conversation context mismatch.')
    from agent import concrete_chart_change
    change=concrete_chart_change(t.get('chart_change')) if p['module'] in ('od','unified','data') and t['scope']=='od' else None
    if change:change={k:clean(v) for k,v in change.items()}
    t['sources']=[clean(x)[:400] for x in t['sources'] if x.strip()];t['provider']=clean(t['provider'])
    t['chart_change']=change;t['offer_chart']=bool(t['offer_chart'] and change and not t['scenario_id'])
    t['setup_options']=[clean(x)[:500] for x in t['setup_options']];t['created']=now();p['turns'].append(t)
    if p['title']=='New conversation':p['title']=' '.join(t['question'].split())[:70]
    p['revision']+=1;p['updated']=now();write(c,p);return public(p,key)
