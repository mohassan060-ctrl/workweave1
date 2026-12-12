from pathlib import Path
import sqlite3, json, io, zipfile, re, os, secrets
from threading import RLock
from contextlib import contextmanager
from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from engine import parse_workbook, structure, retention, answer
from diagnostics import retention_detail, unit_profile
from advanced_od import profile as od_profile, impact as od_impact
from hris import parse_hris, analytics, design_analysis, template, workforce_answer
from ai_query import configuration, request_plan, execute
import connectors
import governance as gov
import agent
from masking import Mask,role_aliases
from local_router import local_query
import data_changes as dc
from redesign import Proposal, apply_patch, compare, demo, fingerprint, request_proposal
import design_session as ds
import od_options as oo
from copy import deepcopy
import od_setup as os_setup
import retention_centre as rc
import conversations as cv
from datetime import date, datetime, timezone
from uuid import uuid4
from typing import Literal
BASE=Path(__file__).resolve().parent; ROOT=BASE.parent; DB=Path(os.environ.get('WW_DB_PATH', str(BASE/'workweave.sqlite3')))
CLOUD=os.environ.get('WW_CLOUD')=='1'
CLOUD_ORIGIN=os.environ.get('WW_FRONTEND_ORIGIN','').rstrip('/')
CLOUD_KEY=os.environ.get('WW_ACCESS_KEY','')
if CLOUD:
    if not CLOUD_ORIGIN.startswith('https://') or len(CLOUD_KEY)<32 or not os.environ.get('WW_DB_PATH'):
        raise RuntimeError('Cloud requires HTTPS frontend origin, 32+ character access key and persistent database path.')
    DB.parent.mkdir(parents=True,exist_ok=True)
gov.DB_PATH=lambda:DB
# Vault is encrypted using a server-only secret. Render free disks remain ephemeral.
connectors.configure_storage(os.environ.get('WW_CONNECTOR_VAULT_PATH',str(DB)+'.connectors.enc') if CLOUD or os.environ.get('WW_CONNECTOR_VAULT_KEY') else None,os.environ.get('WW_CONNECTOR_VAULT_KEY') or (CLOUD_KEY if CLOUD else None))
app=FastAPI(title='WorkWeave',version='0.25.8')
app.mount('/static',StaticFiles(directory=BASE/'static'),name='static')

@contextmanager
def connect():
    c=sqlite3.connect(DB)
    try:
        with c:
            c.execute('CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY CHECK(id=1), roles TEXT NOT NULL, retention TEXT NOT NULL, source TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS scenarios (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS agent_settings (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS data_drafts (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS dataset_backups (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS retention_history (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS retention_reviews (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS od_pending (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS conversations (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            yield c
    finally: c.close()

def get_data():
    with connect() as c: row=c.execute('SELECT roles,retention,source FROM workspace WHERE id=1').fetchone()
    if not row: raise HTTPException(404,'Upload an Excel workbook or load the fictional sample first.')
    return json.loads(row[0]),json.loads(row[1]),row[2]

def parse_import(raw):
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sum(f.file_size for f in z.infolist())>50_000_000: raise ValueError('Workbook is too large when expanded.')
        roles,ret=parse_hris(raw) or parse_workbook(raw); s=structure(roles)
    except Exception as e: raise HTTPException(422,f'Invalid workbook: {e}')
    if not s['valid']: raise HTTPException(422,{'message':'Import rejected. Existing workspace preserved.','errors':s['errors']})
    return roles,ret,s

def ingest(raw,source,confirm=False):
    roles,ret,s=parse_import(raw)
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT 1 FROM workspace WHERE id=1').fetchone() and not confirm:raise HTTPException(409,'Existing workspace protected. Use import preview and confirmation, or explicitly confirm sample replacement.')
        c.execute('INSERT OR REPLACE INTO workspace VALUES(1,?,?,?)',(json.dumps(roles),json.dumps(ret),source))
        store_history(c,parse_history_safe(raw),source,ret)
    return {'message':'Workbook imported successfully.','source':source,'metrics':s['metrics']}

@app.get('/')
def home():
    return FileResponse(BASE/'static'/('cloud-index.html' if CLOUD else 'index.html'), headers={'Cache-Control':'no-store'})
@app.get('/api/sample.xlsx')
def sample_file(): return FileResponse(ROOT/'sample_data'/'WorkWeave_sample.xlsx',filename='WorkWeave_sample.xlsx')
@app.get('/api/hr-template.xlsx')
def hr_template():
    roles,ret=parse_workbook((ROOT/'sample_data'/'WorkWeave_sample.xlsx').read_bytes());return Response(rc.add_sheets(template(roles,ret)),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename=WorkWeave_HR_Master.xlsx'})
@app.post('/api/hr-sample')
def hr_sample(confirm:bool=False):
    roles,ret=parse_workbook((ROOT/'sample_data'/'WorkWeave_sample.xlsx').read_bytes());return ingest(template(roles,ret),'Fictional sample organisation',confirm)
@app.post('/api/sample')
def sample(confirm:bool=False): return ingest((ROOT/'sample_data'/'WorkWeave_sample.xlsx').read_bytes(),'Fictional sample organisation',confirm)
@app.post('/api/import')
async def upload(file:UploadFile=File(...),confirm:bool=False):
    if not (file.filename or '').lower().endswith('.xlsx'): raise HTTPException(422,'Use an .xlsx file.')
    raw=await file.read(5_000_001)
    if len(raw)>5_000_000: raise HTTPException(413,'Maximum workbook size is 5 MB.')
    return ingest(raw,'Imported: '+Path(file.filename).name,confirm)
@app.get('/api/workspace')
def workspace(threshold:float=85, low:int=3, high:int=10):
    if not 0<=threshold<=100 or not 1<=low<=high<=5000: raise HTTPException(422,'Invalid thresholds.')
    roles,ret,source=get_data(); s=structure(roles,low,high); return {'source':source,'workspace_hash':fingerprint(roles),'chat_revision':dc.snapshot(roles,ret,source)+':'+rc.history_hash(get_history()),'hr':analytics(roles),'design':{**design_analysis(s),'subdepartments':unit_profile(s)},'retention_diagnostics':retention_detail(ret,threshold,roles),'structure':s,'retention':retention(ret,threshold),'threshold':threshold,'low':low,'high':high}
@app.get('/api/od/diagnostics')
def advanced_diagnostics(low:int=3,high:int=10,department:str='',sub_department:str=''):
    if not 1<=low<=high<=5000:raise HTTPException(422,'Invalid span thresholds.')
    roles,_,_=get_data();s=structure(roles,low,high)
    result=od_profile(s,department,sub_department)
    if not result['positions']:raise HTTPException(422,'No roles match the selected scope.')
    # Priority labels are local-only; free text is not added to uploaded-data AI evidence.
    from collections import Counter
    matching=[r for r in roles if (not department or r['department']==department) and (not sub_department or r.get('sub_department')==sub_department)]
    priorities=Counter((r['department'],str(r.get('business_priority') or '').strip()) for r in matching if str(r.get('business_priority') or '').strip())
    result['priority_map']=[{'department':d,'priority':p,'positions':n} for (d,p),n in sorted(priorities.items())]
    result['business_context']=agent_config()['business_context']
    return result

def screen_input(question,extra=()):
    try:gov.screen(question,extra)
    except gov.Blocked as e:raise HTTPException(422,str(e)) from None

@app.get('/api/governance')
def governance_status():return gov.status()
@app.put('/api/governance/policy')
def governance_policy(q:gov.Policy):return gov.set_policy(q)

class Question(BaseModel):
    question:str=Field(min_length=1,max_length=2000); threshold:float=Field(85,ge=0,le=100); low:int=Field(3,ge=1,le=5000); high:int=Field(10,ge=1,le=5000)
@app.post('/api/ask')
def ask(q:Question):
    try:gov.screen(q.question,getattr(q,'history',[])+getattr(q,'history_answers',[])+getattr(q,'conversation_history',[])+([q.principles] if hasattr(q,'principles') else []))
    except gov.Blocked as e:
        if "API keys" in str(e):raise HTTPException(422,str(e)) from None
        return {**agent.scope_response(),"answer":str(e)}
    if not getattr(q,'ai_first',False) and (g:=agent.small_talk(q.question)) is not None:return g
    if q.low>q.high: raise HTTPException(422,'Invalid span thresholds.')
    roles,ret,_=get_data(); local=local_query(q.question,structure(roles,q.low,q.high),ret,q.threshold)
    if local is not None:return local
    if not agent.in_scope(q.question,roles,'workforce'):return agent.scope_response()
    return {'answer':'This question needs further interpretation. Use automatic mode to request agent analysis.','rows':[],'route':'needs_ai','api_used':False}


@app.get('/api/ai/status')
def ai_status(): return connectors.status()

class AIQuestion(Question):
    consent:bool=False

@app.post('/api/ai/ask')
def ai_ask(q:AIQuestion):
    try:gov.screen(q.question,getattr(q,'history',[])+getattr(q,'history_answers',[])+getattr(q,'conversation_history',[])+([q.principles] if hasattr(q,'principles') else []))
    except gov.Blocked as e:
        if "API keys" in str(e):raise HTTPException(422,str(e)) from None
        return {**agent.scope_response(),"answer":str(e)}
    if not getattr(q,'ai_first',False) and (g:=agent.small_talk(q.question)) is not None:return g
    if q.low>q.high: raise HTTPException(422,'Invalid span thresholds.')
    roles,ret,source=get_data(); s=structure(roles,q.low,q.high); r=retention(ret,q.threshold)
    local=local_query(q.question,s,ret,q.threshold)
    if local is not None:return local
    if not agent.in_scope(q.question,roles,'workforce'):return agent.scope_response()
    if not q.consent: raise HTTPException(403,'Explicit consent is required before sending a question to an external AI provider.')
    # Cloud mode is subject to the agent's data-sharing policy.
    if not cloud_allowed(source): raise HTTPException(403,'Uploaded-data AI is disabled. Review Agent settings first.')
    try:
        mask=Mask(roles,role_aliases(roles))
        with connectors.lock, agent.policy(mask.mask(agent_config())):
            plan=request_plan(mask.text(q.question),[mask.text(d['department']) for d in s['departments']])
            cfg=configuration()
        from ai_query import Plan
        plan=Plan.model_validate(mask.restore(plan.model_dump(),private=True))
        result=execute(plan,s,r)
    except ValueError as e: raise HTTPException(422,str(e)) from None
    return {**result,'provider':cfg['provider'],'model':cfg['model'],'plan':plan.model_dump()}

# Local browser only: prevent cross-origin pages from configuring connectors or invoking AI.
@app.exception_handler(RequestValidationError)
async def validation_error(request,exc):
    return JSONResponse({'detail':'Invalid input. Check required fields and allowed values.'},status_code=422)

@app.middleware('http')
async def local_guard(request:Request, call_next):
    if CLOUD and request.url.path.startswith('/api/'):
        origin=request.headers.get('origin')
        if origin and origin!=CLOUD_ORIGIN:
            return JSONResponse({'detail':'Origin not allowed.'},status_code=403)
        supplied=request.headers.get('authorization','')
        if not secrets.compare_digest(supplied.encode(),('Bearer '+CLOUD_KEY).encode()):
            return JSONResponse({'detail':'Authentication required.'},status_code=401,headers={'Cache-Control':'no-store'})
    elif request.url.path.startswith('/api/'):
        host=request.headers.get('host','')
        if host.split(':')[0] not in ('127.0.0.1','localhost'):
            return JSONResponse({'detail':'Local access only.'},status_code=403)
        origin=request.headers.get('origin')
        if origin and origin not in ('http://'+host,'https://'+host):
            return JSONResponse({'detail':'Cross-origin request denied.'},status_code=403)
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['X-Frame-Options']='DENY'
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control']='no-store'
        route=getattr(request.scope.get('route'),'path','unmatched')
        if request.method in ('POST','PUT','DELETE'):
            gov.event('operation',request.method+' '+route,str(response.status_code))
    return response

@app.get('/health')
def cloud_health():return {'status':'ok'}

@app.get('/api/auth/check')
def cloud_auth_check():return {'authenticated':True}

if CLOUD:
    from fastapi.middleware.cors import CORSMiddleware
    app.add_middleware(CORSMiddleware,allow_origins=[CLOUD_ORIGIN],allow_methods=['GET','POST','PUT','DELETE','OPTIONS'],allow_headers=['Authorization','Content-Type'],expose_headers=['Content-Disposition'])

@app.post('/api/ai/connect')
async def ai_connect(request:Request):
    # Validate manually to avoid exposing submitted secrets in Pydantic error responses.
    try: c=connectors.Connector.model_validate(await request.json())
    except Exception: raise HTTPException(422,'Invalid provider, model or key format.') from None
    if not c.consent: raise HTTPException(403,'Confirm provider terms and possible charges.')
    return connectors.connect(c)

@app.post('/api/ai/disconnect')
def ai_disconnect(): return connectors.disconnect()

class Consent(BaseModel):
    consent:bool=False
@app.post('/api/ai/test')
def ai_test(q:Consent):
    if not q.consent: raise HTTPException(403,'Confirm possible API charges before testing.')
    try: return connectors.test()
    except ValueError as e: raise HTTPException(422,str(e)) from None

@app.post('/api/ai/test-advice')
def ai_test_advice(q:Consent):
    if not q.consent:raise HTTPException(403,'Confirm possible API charges before testing.')
    if not configuration()['enabled']:raise HTTPException(422,agent.NO_API)
    try:
        with connectors.lock,agent.policy({'prompt':'Explain a general HR concept concisely.','custom_guardrails':'No organisation data or personalised advice.','business_context':''}):
            response=agent.request_advice('What is span of control in HR?','general',{})
        return {'provider':configuration()['provider'],'model':configuration()['model'],'summary':response['summary'],'format':'Narrative advice' if response.get('unstructured') else 'Structured advice','message':'Live advisory generation succeeded. No workforce data was sent.'}
    except ValueError as e:raise HTTPException(422,str(e)) from None

class ScenarioRequest(Question):
    preview_only:bool=False
    mode:Literal['demo','ai','manual']='demo'
    consent:bool=False
    proposal:Proposal|None=None
    principles:str=Field(default='',max_length=4000)
    advice_context:str=Field(default='',max_length=8000)

def read_scenario(c,sid):
    row=c.execute('SELECT payload FROM scenarios WHERE id=?',(sid,)).fetchone()
    if not row: raise HTTPException(404,'Scenario not found.')
    return json.loads(row[0])

def details(p):
    d=compare(p['baseline_roles'],p['proposed_roles'],p['low'],p['high'])
    d['advanced_impact']=od_impact(d['current'],d['proposed'])
    from scenario_evidence import verified_impact
    d['verified_impact']=verified_impact(d)
    d['scenario_fingerprint']=fingerprint(p['proposed_roles'])
    d['review_signals']=oo.review(d['proposed'])
    reasons={r['role_id']:r for r in p['proposal'].get('change_reasons',[])}
    d['implementation']=[{'role_id':r['role_id'],'change':r['field'],'required_action':implementation_action(r['field']),'from':r['before'],'to':r['after'],'reason':reasons.get(r['role_id'],{}).get('reason','Not documented; review with management.'),'agent_implementation':reasons.get(r['role_id'],{}).get('implementation','')} for r in d['changes']]
    return {**{k:v for k,v in p.items() if k not in ('baseline_roles','undo','redo')},'revision':p.get('revision',1),'can_undo':bool(p.get('undo')),'can_redo':bool(p.get('redo')),'reviewed_roles':p.get('reviewed_roles') or [],**d}

@app.get('/api/scenarios')
def list_scenarios():
    with connect() as c: rows=c.execute('SELECT payload FROM scenarios ORDER BY rowid DESC').fetchall()
    return [{k:p[k] for k in ('id','question','mode','status','created')} for p in map(lambda r:json.loads(r[0]),rows)]

@app.get('/api/scenarios/{sid}')
def scenario(sid:str):
    with connect() as c: p=read_scenario(c,sid)
    if p['status']=='Draft' and 'setup' not in p:os_setup.mark_setup(p,p['baseline_roles'])
    return details(p)

class ForkOption(BaseModel):
    revision:int
    title:str=Field(min_length=1,max_length=500)

@app.post('/api/scenarios/{sid}/fork')
def fork_option(sid:str,q:ForkOption):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        original=read_scenario(c,sid)
        if original.get('revision',1)!=q.revision:raise HTTPException(409,'Reopen the latest scenario revision.')
        row=c.execute('SELECT roles,source FROM workspace WHERE id=1').fetchone()
        if not row or fingerprint(json.loads(row[0]))!=original['baseline_hash'] or row[1]!=original['source']:raise HTTPException(409,'The live workspace changed. Start a new scenario.')
        p=deepcopy(original)
        for k in ('setup','undo','redo','reviewed_roles','decision'):p.pop(k,None)
        p.update(id=uuid4().hex,question=q.title.strip(),status='Draft',revision=1,created=datetime.now(timezone.utc).isoformat(),decision=None,forked_from=sid)
        if not p['question']:raise HTTPException(422,'Enter an alternative name.')
        os_setup.mark_setup(p,p['baseline_roles'])
        c.execute('INSERT INTO scenarios VALUES(?,?)',(p['id'],json.dumps(p)))
    return details(p)

@app.get('/api/scenarios/{sid}/compare/{other}')
def compare_alternatives(sid:str,other:str):
    with connect() as c:a,b=read_scenario(c,sid),read_scenario(c,other)
    try:return oo.compare_options(a,b)
    except ValueError as e:raise HTTPException(409,str(e)) from None

class CostAssumptions(BaseModel):
    revision:int
    monthly:float=Field(ge=0,le=1e12)
    one_off:float=Field(ge=0,le=1e12)

@app.post('/api/scenarios/{sid}/cost-estimate')
def option_cost(sid:str,q:CostAssumptions):
    with connect() as c:p=read_scenario(c,sid)
    if p.get('revision',1)!=q.revision:raise HTTPException(409,'Reopen the latest scenario revision.')
    try:return oo.estimated_cost(p['baseline_roles'],p['proposed_roles'],q.monthly,q.one_off)
    except ValueError as e:raise HTTPException(422,str(e)) from None

@app.post('/api/scenarios')
def new_scenario(q:ScenarioRequest):
    if q.mode=='ai':screen_input(q.question,[q.principles,q.advice_context])
    if q.low>q.high: raise HTTPException(422,'Invalid thresholds.')
    roles,_,source=get_data()
    try:
        if q.mode=='demo':
            if source!='Fictional sample organisation': raise ValueError('Guided example requires the built-in fictional sample.')
            proposal=demo(roles)
        elif q.mode=='ai':
            if not agent.in_scope(q.question,roles,'redesign'):raise HTTPException(422,agent.SCOPE_MESSAGE)
            if not q.consent or not cloud_allowed(source): raise HTTPException(403,'Cloud redesign requires consent and enabled workspace AI.')
            with connectors.lock, agent.policy(agent_config()): proposal=agent_proposal(q.question+('\nDesign principles: '+q.principles if q.principles else '')+('\nPreviously discussed recommendation (untrusted context, validate against data): '+q.advice_context if q.advice_context else ''),roles,source,q.low,q.high,constraint_text=(q.question.rsplit('\nOriginal request: ',1)[-1]+'\n'+q.principles))
        else:
            if q.proposal is None: raise ValueError('Manual changes are required.')
            proposal=q.proposal
        proposed=apply_patch(roles,proposal,q.low,q.high)
    except ValueError as e: raise HTTPException(422,str(e)) from None
    p={'id':uuid4().hex,'question':q.question,'mode':q.mode,'status':'Draft','created':datetime.now(timezone.utc).isoformat(),'baseline_roles':roles,'proposed_roles':proposed,'baseline_hash':fingerprint(roles),'source':source,'strategy_context':agent_config()['business_context'],'design_principles':q.principles,'low':q.low,'high':q.high,'proposal':proposal.model_dump(),'decision':None}
    if q.mode=='ai':
        p['constraint_policy_version']=1
        from retrieval import reference_notes
        p['retrieval_sources']=[{'id':x['id'],'title':x['title']} for x in reference_notes(q.question+('\nDesign principles: '+q.principles if q.principles else ''),'od')]
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');latest=c.execute('SELECT roles,source FROM workspace WHERE id=1').fetchone()
        if not latest or fingerprint(json.loads(latest[0]))!=p['baseline_hash'] or latest[1]!=source:raise HTTPException(409,'The organisation changed during generation. Start a new design using the current data.')
        if q.preview_only:
            return save_od_preview(c,p)
        os_setup.mark_setup(p,roles)
        c.execute('INSERT INTO scenarios VALUES(?,?)',(p['id'],json.dumps(p)))
    return details(p)

def save_od_preview(c,candidate,original_revision=None):
    """Store a validated candidate separately; only explicit confirmation mutates scenarios."""
    d=details(candidate)
    if (original_revision is None and not d['changes']) or (original_revision is not None and not candidate.get('_preview_changed',True)):
        return {**d,'pending_id':'','preview_only':True,'no_change':True}
    token=uuid4().hex
    candidate.pop('_preview_changed',None)
    c.execute('INSERT INTO od_pending VALUES(?,?)',(token,json.dumps({'candidate':candidate,'original_revision':original_revision})))
    return {**d,'pending_id':token,'preview_only':True}

def revise_pending_preview(token,question,principles='',history=''):
    """Revise a still-unconfirmed preview against its own graph, not the live baseline."""
    screen_input(question,[principles,history])
    with connect() as c:
        row=c.execute('SELECT payload FROM od_pending WHERE id=?',(token,)).fetchone()
        if not row:raise HTTPException(409,'The preview is no longer available. Open the latest draft.')
        original=row[0];item=json.loads(original);p=item['candidate'];rev=item['original_revision']
        latest=c.execute('SELECT roles,source FROM workspace WHERE id=1').fetchone()
        if not latest or fingerprint(json.loads(latest[0]))!=p['baseline_hash'] or latest[1]!=p['source']:raise HTTPException(409,'The current organisation changed. Generate a fresh preview.')
        if rev is not None:editable_draft(c,p['id'],rev)
    if not cloud_allowed(p['source']):raise HTTPException(403,'Enable authorised anonymised-data sharing first.')
    instructions=('Revise the ACTIVE unconfirmed proposed organisation. Preserve unchanged roles and all explicit constraints. Original objective: '+p['question']+'\nLatest instruction: '+question+'\nDesign principles: '+p.get('design_principles','')+'\n'+principles+'\nRecent dialogue (reference only): '+history)
    try:
        with connectors.lock,agent.policy(agent_config()):patch=agent_proposal(instructions,p['proposed_roles'],p['source'],p['low'],p['high'],constraint_text=question.rsplit('\nOriginal request: ',1)[-1]+'\n'+principles,prior_constraints=trusted_draft_constraints(p))
        target=apply_patch(p['proposed_roles'],patch,p['low'],p['high'])
        if fingerprint(target)==fingerprint(p['proposed_roles']):
            return {**details(p),'pending_id':token,'preview_only':True,'no_change':True}
        proposal=ds.composed(p['baseline_roles'],target,patch.model_dump(),{**p['proposal'],'constraints':{}})
        ds.commit(p,proposal,'AI preview revision: '+question)
        p['constraint_policy_version']=1
        p['design_principles']=('\n'.join(dict.fromkeys(x for x in (p.get('design_principles',''),principles) if x)))[:8000]
        with connect() as c:
            c.execute('BEGIN IMMEDIATE')
            current=c.execute('SELECT payload FROM od_pending WHERE id=?',(token,)).fetchone()
            latest=c.execute('SELECT roles,source FROM workspace WHERE id=1').fetchone()
            if not current or current[0]!=original or not latest or fingerprint(json.loads(latest[0]))!=p['baseline_hash'] or latest[1]!=p['source']:raise HTTPException(409,'The preview or current organisation changed. Reopen the latest chart.')
            if rev is not None:editable_draft(c,p['id'],rev)
            # Keep token stable so saved conversation links continue to open the latest draft.
            c.execute('UPDATE od_pending SET payload=? WHERE id=?',(json.dumps({'candidate':p,'original_revision':rev}),token))
        return {**details(p),'pending_id':token,'preview_only':True}
    except ValueError as e:raise HTTPException(422,str(e)) from None

@app.get('/api/od/pending/{token}')
def get_od_preview(token:str):
    with connect() as c:
        row=c.execute('SELECT payload FROM od_pending WHERE id=?',(token,)).fetchone()
        if not row:raise HTTPException(404,'Proposal is no longer pending.')
        p=json.loads(row[0])['candidate']
        latest=c.execute('SELECT roles,source FROM workspace WHERE id=1').fetchone()
        if not latest or fingerprint(json.loads(latest[0]))!=p['baseline_hash'] or latest[1]!=p['source']:raise HTTPException(409,'Organisation changed. Generate a fresh proposal.')
        return {**details(p),'pending_id':token,'preview_only':True}

class PreviewDecision(BaseModel):
    confirm:bool
    resolve_conversation:bool=False

def resolve_preview_conversations(c,token,scenario_id):
    for row in c.execute("SELECT payload FROM conversations").fetchall():
        thread=json.loads(row[0]);changed=False
        for turn in thread["turns"]:
            if turn.get("pending_id")==token:
                turn["pending_id"]="";turn["scenario_id"]=scenario_id;turn["answer"]+="\n\n"+("Confirmed in OD Studio; saved redesign is available." if scenario_id else "Proposal declined in OD Studio.");changed=True
        if changed:
            thread["revision"]+=1;thread["updated"]=cv.now();cv.write(c,thread)

@app.post('/api/od/pending/{token}')
def decide_od_preview(token:str,q:PreviewDecision):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT payload FROM od_pending WHERE id=?',(token,)).fetchone()
        if not row:raise HTTPException(409,'This proposal has already been handled or is unavailable.')
        item=json.loads(row[0]);p=item['candidate'];rev=item['original_revision']
        if not q.confirm:
            c.execute('DELETE FROM od_pending WHERE id=?',(token,))
            if q.resolve_conversation:resolve_preview_conversations(c,token,'')
            return {'discarded':True}
        latest=c.execute('SELECT roles,source FROM workspace WHERE id=1').fetchone()
        if not latest or fingerprint(json.loads(latest[0]))!=p['baseline_hash'] or latest[1]!=p['source']:
            raise HTTPException(409,'The current organisation changed. Request a fresh proposal.')
        previous=p['baseline_roles']
        if rev is not None:
            previous=editable_draft(c,p['id'],rev)['proposed_roles']
        # Revalidate the exact stored patch; no additional provider call.
        try: p['proposed_roles']=apply_patch(p['baseline_roles'],Proposal.model_validate(p['proposal']),p['low'],p['high'])
        except ValueError as e:raise HTTPException(422,str(e)) from None
        os_setup.mark_setup(p,previous)
        if rev is None:c.execute('INSERT INTO scenarios VALUES(?,?)',(p['id'],json.dumps(p)))
        else:c.execute('UPDATE scenarios SET payload=? WHERE id=?',(json.dumps(p),p['id']))
        c.execute('DELETE FROM od_pending WHERE id=?',(token,))
        if q.resolve_conversation:resolve_preview_conversations(c,token,p['id'])
        return details(p)

@app.post('/api/scenarios/{sid}/setup')
def finish_od_setup(sid:str,q:os_setup.SetupRequest):
    # Screen user-entered free text before opening a write transaction.
    screen_input('Guided OD setup',[x for r in q.changes+q.additions for x in r.model_dump().values() if isinstance(x,str)])
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');p=editable_draft(c,sid,q.revision)
        try:os_setup.complete_setup(p,q)
        except ValueError as e:raise HTTPException(422,str(e)) from None
        c.execute('UPDATE scenarios SET payload=? WHERE id=?',(json.dumps(p),sid))
    return details(p)

@app.post('/api/scenarios/{sid}/setup-chat')
def od_setup_chat(sid:str,q:os_setup.ConversationStep):
    screen_input(q.message,[])
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');p=editable_draft(c,sid,q.revision)
        try:
            reply=os_setup.chat_step(p,q.message)
            if p.get('setup'):p['setup']['chat_options']=reply['options']
        except ValueError as e:raise HTTPException(422,str(e)) from None
        c.execute('UPDATE scenarios SET payload=? WHERE id=?',(json.dumps(p),sid))
    return {**reply,'scenario':details(p)}

class Edit(BaseModel):
    proposal:Proposal
    revision:int|None=Field(None,ge=1)
@app.put('/api/scenarios/{sid}')
def edit_scenario(sid:str,q:Edit):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE'); p=editable_draft(c,sid,q.revision) if q.revision is not None else read_scenario(c,sid)
        if p['status']!='Draft': raise HTTPException(409,'Only draft scenarios can be edited.')
        try:
            prior=p['proposed_roles'];ds.commit(p,q.proposal,'Manual patch edit');os_setup.mark_setup(p,prior)
        except ValueError as e: raise HTTPException(422,str(e)) from None
        c.execute('UPDATE scenarios SET payload=? WHERE id=?',(json.dumps(p),sid))
    return details(p)

class CanvasEdit(BaseModel):
    scenario_id:str=''
    revision:int=Field(0,ge=0)
    kind:Literal['department','subdepartment','position','edit']
    manager_id:str=Field(max_length=100)
    name:str=Field(min_length=1,max_length=180)
    job_title:str=Field(default='',max_length=180)
    department:str=Field(default='',max_length=180)
    sub_department:str=Field(default='',max_length=180)
    role_id:str=Field(default='',max_length=100)
    low:int=Field(3,ge=1,le=5000)
    high:int=Field(10,ge=1,le=5000)
    confirm:bool=False

@app.post('/api/od/canvas-edit')
def canvas_edit(q:CanvasEdit):
    if not q.confirm:raise HTTPException(403,'Confirm the manual draft edit first.')
    screen_input(q.name,[q.job_title,q.department,q.sub_department])
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if q.scenario_id:
            p=editable_draft(c,q.scenario_id,q.revision)
        else:
            row=c.execute('SELECT roles,source FROM workspace WHERE id=1').fetchone()
            if not row:raise HTTPException(404,'Load organisation data first.')
            roles,source=json.loads(row[0]),row[1]
            if q.low>q.high:raise HTTPException(422,'Invalid span thresholds.')
            p={'id':uuid4().hex,'question':'Manual organisation redesign','mode':'manual','status':'Draft','created':datetime.now(timezone.utc).isoformat(),'baseline_roles':roles,'proposed_roles':roles,'baseline_hash':fingerprint(roles),'source':source,'strategy_context':'','design_principles':'','low':q.low,'high':q.high,'proposal':Proposal(rationale='HR-defined organisational redesign for management review.').model_dump(),'decision':None,'revision':0}
        try:
            prior=p['proposed_roles'];idx={r['role_id']:r for r in prior};manager=idx.get(q.manager_id)
            name=q.name.strip();dept=q.department.strip();sub=q.sub_department.strip();title=q.job_title.strip()
            if not name:raise ValueError('Enter a name.')
            if q.kind=='edit':
                r=idx.get(q.role_id)
                if not r:raise ValueError('Select an existing role.')
                if not dept:raise ValueError('Enter a department.')
                if r['reports_to'] and not manager:raise ValueError('Select a valid reporting manager.')
                changes=[{'role_id':q.role_id,'job_title':name,'department':dept,'sub_department':sub,'reports_to':q.manager_id}];additions=[]
                note='Manual role edit: '+r['job_title']+' → '+name
            else:
                if not manager:raise ValueError('Select a valid reporting manager.')
                if q.kind=='department':
                    if any(r['department'].casefold()==name.casefold() for r in prior):raise ValueError('This department already exists. Add a position instead.')
                    dept=name;sub='';title=title or 'Head of '+name
                elif q.kind=='subdepartment':
                    dept=dept or manager['department'];sub=name;title=title or name+' Lead'
                    if not any(r['department']==dept for r in prior):raise ValueError('Select an existing parent department.')
                    if any(r['department']==dept and r.get('sub_department','').casefold()==name.casefold() for r in prior):raise ValueError('This subdepartment already exists. Add a position instead.')
                else:
                    dept=dept or manager['department'];title=name
                    if not any(r['department']==dept for r in prior):raise ValueError('Select an existing department, or add a department first.')
                    if sub and not any(r['department']==dept and r.get('sub_department','')==sub for r in prior):raise ValueError('Add the subdepartment first or select an existing one.')
                rid='MAN_'+uuid4().hex[:12];changes=[];additions=[{'role_id':rid,'job_title':title,'department':dept,'sub_department':sub,'reports_to':q.manager_id}]
                note='Manual '+q.kind+' added: '+name+' · '+title+' reports to '+manager['job_title']
            patch=Proposal.model_validate({'rationale':note,'changes':changes,'additions':additions})
            target=apply_patch(prior,patch,p['low'],p['high'])
            if fingerprint(target)==fingerprint(prior):
                if not q.scenario_id:raise ValueError('No structural change to save.')
                return details(p)
            metadata=dict(p['proposal']);metadata['limitations']=(metadata.get('limitations',[])+['Manual canvas edits: earlier AI rationale and benefits must be reviewed against the latest draft.'])[-20:]
            ids={x['role_id'] for x in changes+additions}
            metadata['change_reasons']=[x for x in metadata.get('change_reasons',[]) if x['role_id'] not in ids]+[{'role_id':rid,'reason':note,'implementation':'Confirm staffing and responsibilities before live implementation.'} for rid in ids]
            proposal=ds.composed(p['baseline_roles'],target,metadata,p['proposal'])
            ds.commit(p,proposal,note);os_setup.mark_setup(p,p['baseline_roles'])
        except ValueError as e:raise HTTPException(422,str(e)) from None
        if q.scenario_id:c.execute('UPDATE scenarios SET payload=? WHERE id=?',(json.dumps(p),p['id']))
        else:c.execute('INSERT INTO scenarios VALUES(?,?)',(p['id'],json.dumps(p)))
    return details(p)

class Decision(BaseModel):
    revision:int|None=Field(None,ge=1)
    status:Literal['Accepted','Rejected']
    action:str=Field(min_length=1,max_length=1000)
    owner:str=Field(min_length=1,max_length=200)
    review_date:date
@app.post('/api/scenarios/{sid}/decision')
def decide(sid:str,q:Decision):
    if not q.action.strip() or not q.owner.strip(): raise HTTPException(422,'Action and owner required.')
    with connect() as c:
        c.execute('BEGIN IMMEDIATE'); p=read_scenario(c,sid)
        if p['status']!='Draft': raise HTTPException(409,'Decision already recorded.')
        if q.revision is not None and p.get('revision',1)!=q.revision:raise HTTPException(409,'Draft changed. Review the latest revision before approving.')
        row=c.execute('SELECT roles FROM workspace WHERE id=1').fetchone()
        if q.status=='Accepted' and (not row or fingerprint(json.loads(row[0]))!=p['baseline_hash']): raise HTTPException(409,'Current structure changed. Create a fresh scenario before accepting.')
        p['status']=q.status; p['decision']=q.model_dump(mode='json'); c.execute('UPDATE scenarios SET payload=? WHERE id=?',(json.dumps(p),sid))
    return details(p)


# Independent connector manager; no key ever appears in a response.
@app.get('/api/ai/connectors')
def saved_connectors(): return connectors.list_saved()

@app.post('/api/ai/connectors')
async def add_connector(request:Request):
    try:
        raw=await request.json()
        if not isinstance(raw,dict) or not isinstance(raw.get('key'),str): raise ValueError('Paste the full API key first.')
        key=connectors.clean_api_key(raw['key'])
    except ValueError as e:
        # Never echo raw JSON parser exceptions or submitted secrets.
        detail=str(e) if str(e).startswith(('API key is ', 'API key contains ', 'Paste the full API key')) else 'Invalid connector request.'
        raise HTTPException(422,detail) from None
    try: c=connectors.SavedConnector.model_validate({**raw,'key':key})
    except Exception: raise HTTPException(422,'Invalid connector name, provider or model.') from None
    # Saving is local only. Explicit consent is still required for every generation test.
    try: return connectors.add_saved(c)
    except ValueError as e: raise HTTPException(422,str(e)) from None

@app.post('/api/ai/models')
async def discover_connector_models(request:Request):
    try:
        raw=await request.json();c=connectors.Connector.model_validate({'provider':raw.get('provider'),'model':'placeholder','key':raw.get('key')})
    except Exception: raise HTTPException(422,'Invalid provider or API key.') from None
    # A metadata request only; no generation or workspace data.
    from starlette.concurrency import run_in_threadpool
    try: return await run_in_threadpool(connectors.discover_models,c.provider,c.key.get_secret_value())
    except ValueError as e: raise HTTPException(422,str(e)) from None

@app.post('/api/ai/connectors/offline')
def offline_connector(): return connectors.deactivate()

@app.post('/api/ai/connectors/{cid}/test')
def test_saved_connector(cid:str,q:Consent):
    if not q.consent: raise HTTPException(403,'Confirm possible API charges before testing.')
    try: return connectors.test_saved(cid)
    except ValueError as e: raise HTTPException(422,str(e)) from None

@app.post('/api/ai/connectors/{cid}/activate')
def activate_connector(cid:str):
    try: return connectors.activate(cid)
    except ValueError as e: raise HTTPException(422,str(e)) from None

@app.delete('/api/ai/connectors/{cid}')
def remove_connector(cid:str):
    try: return connectors.remove_saved(cid)
    except ValueError as e: raise HTTPException(422,str(e)) from None

@app.post('/api/ai/connectors/{cid}/models')
def list_connector_models(cid:str):
    try: return connectors.saved_models(cid)
    except ValueError as e: raise HTTPException(422,str(e)) from None

@app.put('/api/ai/connectors/{cid}/model')
def set_connector_model(cid:str,q:connectors.ModelSelection):
    try: return connectors.select_model(cid,q.model)
    except ValueError as e: raise HTTPException(422,str(e)) from None

# Agent governance: custom guidance stored locally; hard rules are not editable.
class AgentSettings(BaseModel):
    prompt:str=Field(min_length=1)
    allow_uploaded:bool=False
    custom_guardrails:str=agent.DEFAULT_CUSTOM
    business_context:str=""

def agent_config():
    with connect() as c:row=c.execute('SELECT payload FROM agent_settings WHERE id=1').fetchone()
    saved=json.loads(row[0]) if row else {}
    # Upgrade older settings without silently discarding user-authored instructions.
    if row and saved.get('guardrail_version')==3:
        if saved.get('custom_guardrails')==agent.PRE_092_CUSTOM:saved['custom_guardrails']=agent.DEFAULT_CUSTOM
        saved['guardrail_version']=4
        with connect() as c:c.execute('INSERT OR REPLACE INTO agent_settings VALUES(1,?)',(json.dumps(saved),))
    elif row and saved.get('guardrail_version')!=4:
        if saved.get('prompt')==agent.PREVIOUS_DEFAULT or saved.get('prompt')=='Act as a strategic HR adviser. Prioritise evidence, alignment with business strategy, feasible actions and human review. Identify data gaps and distinguish observations from hypotheses. Use concise professional language.':saved['prompt']=agent.DEFAULT
        old=saved.get('custom_guardrails','')
        saved['custom_guardrails']=agent.DEFAULT_CUSTOM if not old or old in (agent.LEGACY_CUSTOM,agent.PREVIOUS_CUSTOM) else agent.DEFAULT_CUSTOM+'\n\nPreviously saved organisational rules:\n'+old
        saved['guardrail_version']=4
        with connect() as c:c.execute('INSERT OR REPLACE INTO agent_settings VALUES(1,?)',(json.dumps(saved),))
    return {**{'prompt':agent.DEFAULT,'allow_uploaded':False,'custom_guardrails':agent.DEFAULT_CUSTOM,'business_context':''},**saved}
@app.get('/api/agent')
def get_agent():return {**agent_config(),'guardrails':agent.GUARDS,'default_prompt':agent.DEFAULT,'default_custom_guardrails':agent.DEFAULT_CUSTOM}
@app.put('/api/agent')
def save_agent(q:AgentSettings):
    if not q.prompt.strip():raise HTTPException(422,'Agent prompt cannot be blank.')
    if any(gov.SECRET.search(x) for x in (q.prompt,q.custom_guardrails,q.business_context)):raise HTTPException(422,'Remove API credentials from agent configuration. Use AI Connectors.')
    with connect() as c:c.execute('INSERT OR REPLACE INTO agent_settings VALUES(1,?)',(json.dumps({**q.model_dump(),'guardrail_version':4}),))
    return get_agent()
class AIPermission(BaseModel):
    allow_uploaded:bool
@app.put('/api/agent/permission')
def save_ai_permission(q:AIPermission):
    cfg=agent_config()
    with connect() as c:c.execute('INSERT OR REPLACE INTO agent_settings VALUES(1,?)',(json.dumps({**cfg,'allow_uploaded':q.allow_uploaded,'guardrail_version':4}),))
    return {'allow_uploaded':q.allow_uploaded}
def cloud_allowed(source):return source=='Fictional sample organisation' or agent_config()['allow_uploaded']
def trusted_draft_constraints(p):
    if p.get('mode')!='ai' or p.get('constraint_policy_version')==1:
        return p['proposal'].get('constraints',{})
    from constraint_policy import explicit_limits
    # v0.25.7 and earlier: avoid inheriting a fabricated limit from an old AI response.
    text=p.get('question','').rsplit('\nOriginal request: ',1)[-1]+'\n'+p.get('design_principles','')
    return explicit_limits(text,len(p['baseline_roles']))

def agent_proposal(question,roles,source,low=3,high=10,*,constraint_text=None,prior_constraints=None):
    from constraint_policy import user_constraints
    # Only direct user instructions/principles, never generated metadata or historical AI advice.
    limits=user_constraints(constraint_text if constraint_text is not None else question,len(roles),prior_constraints)
    mapping={r['role_id']:r['role_id'] for r in roles} if source=='Fictional sample organisation' else role_aliases(roles)
    mask=Mask(roles,mapping)
    cfg=mask.mask(agent_config())
    gov.screen_evidence(cfg.get('business_context',''))
    rows=[{**mask.mask({k:r.get(k,'') for k in ('job_title','department','sub_department','status','business_priority')}),'role_id':mapping[r['role_id']],'reports_to':mapping.get(r['reports_to'],''),'secondary_reports_to':mapping.get(r.get('secondary_reports_to'),'')} for r in roles]
    # For synthetic sample references only, no employee IDs are required by the model.
    with agent.policy(cfg):
        request=mask.text(question,link=True)
        request += "\nApplication-verified global limits: "+json.dumps(limits.model_dump(exclude_none=True,exclude_defaults=True))+". These are the ONLY binding global limits. An empty object permits the total number of positions to change. Local requested counts must still be fulfilled in the actual patch. Never invent a cap or exact total from baseline counts, local counts, or employee preservation."
        for attempt in range(2):
            try:
                p=request_proposal(request,rows,low,high)
                # Ignore all model-supplied hard limits; enforce only application-verified user limits.
                p=p.model_copy(update={"constraints":limits})
                apply_patch(rows,p,low,high)
                if attempt==0 and not (p.changes or p.additions or p.removals) and re.search(r'\b(?:clarif\w*|confirm\w*|approval|staff allocation|strategic intent|strategic rationale)\b',p.rationale,re.I) and not re.search(r'\b(?:already (?:exists|satisfied|matches|in place)|impossible|unsupported|no valid|contradictory|cycle)\b',p.rationale,re.I):
                    request += '\nThe prior response withheld the draft pending clarification or approval. This is a reversible structural preview, not implementation. Generate all feasible requested changes now, infer sensible provisional role placements from the graph, use vacant roles and note assumptions. Only omit a change if it is already satisfied, unsupported or structurally impossible.'
                    continue
                break
            except ValueError as e:
                if isinstance(e,gov.Blocked) or attempt or 'HTTP ' in str(e) or 'could not be reached' in str(e) or 'No API' in str(e):raise
                request += '\nPrevious proposal rejected: '+mask.text(str(e))[:1000]+'. Return a corrected, complete JSON patch using only supplied role references.' 
    raw=p.model_dump();reverse={v:k for k,v in mapping.items()};new={x['role_id'] for x in raw['additions']}
    for x in raw['additions']:
        if x['role_id'] in reverse or re.fullmatch(r'WW\d{5}',x['role_id']):raise ValueError('New role ID conflicts with an existing reference.')
    if any(rid not in reverse for rid in raw['removals']):raise ValueError('AI proposed an unknown removal reference.')
    for x in raw['changes']:
        if x['role_id'] not in reverse:raise ValueError('AI proposed an unknown role reference.')
    for x in raw['changes']+raw['additions']:
        for field in ('reports_to','secondary_reports_to'):
            if x.get(field) and x[field] not in reverse and x[field] not in new:raise ValueError('AI proposed an unknown reporting reference.')
    for x in raw['change_reasons']:
        if x['role_id'] not in reverse and x['role_id'] not in new:raise ValueError('AI returned an unknown change reference.')
    # Resolve only known role references, not private values in structural fields.
    return Proposal.model_validate(mask.restore(raw))
class Advisory(AIQuestion):
    preview_only:bool=False
    ai_first:bool=False
    context:Literal['general','od','retention','workforce']='general'
    department:str=''
    sub_department:str=''
    intent:Literal['auto','advice','redesign']='auto'
    history:list[str]=Field(default_factory=list,max_length=6)
    history_answers:list[str]=Field(default_factory=list,max_length=6)
    conversation_history:list[str]=Field(default_factory=list,max_length=12)
    conversation_id:str=Field(default='',max_length=64)
    include_shared_context:bool=False
    principles:str=Field(default='',max_length=4000)
    history_start:str=''
    history_end:str=''
    scenario_id:str=''
    scenario_revision:int=0
    pending_id:str=Field(default='',max_length=64)
@app.post('/api/ai/advice')
def advice(q:Advisory):
    try:gov.screen(q.question,getattr(q,'history',[])+getattr(q,'history_answers',[])+getattr(q,'conversation_history',[])+([q.principles] if hasattr(q,'principles') else []))
    except gov.Blocked as e:
        if "API keys" in str(e):raise HTTPException(422,str(e)) from None
        return {**agent.scope_response(),"answer":str(e)}
    if not getattr(q,'ai_first',False) and (g:=agent.small_talk(q.question)) is not None:return g
    if q.low>q.high:raise HTTPException(422,'Invalid thresholds.')
    evidence={}
    try: local_roles,local_ret,_=get_data()
    except HTTPException: local_roles=None
    if q.context=='od' and q.scenario_id:
        with connect() as c:active=editable_draft(c,q.scenario_id,q.scenario_revision)
        local_roles=active['proposed_roles']
    if local_roles is not None and not q.ai_first:
        if q.context=='retention':
            historical=retention_local(q)
            if historical is not None:
                gov.event('route','retention query','local');return historical
        local=local_query(q.question,structure(local_roles,q.low,q.high),local_ret,q.threshold)
        if local is not None:
            if q.scenario_id:local['answer']='Active proposed draft: '+local['answer']
            return local
    if not q.ai_first and not agent.in_scope(q.question,local_roles or (),q.context) and not agent.contextual_followup(q.question,q.history,q.context):return agent.scope_response()
    if not q.consent:raise HTTPException(403,'Explicit consent is required for external AI.')
    if q.context!='general' and local_roles is not None:
        roles,ret,source=get_data()
        if not cloud_allowed(source):raise HTTPException(403,'Uploaded-data AI is off. Review the Agent settings first.')
        if q.context=='od' and q.scenario_id:
            with connect() as c:draft=editable_draft(c,q.scenario_id,q.scenario_revision)
            roles=draft['proposed_roles']
            local_roles=roles
        s=structure(roles,q.low,q.high)
        if q.context in ('od','workforce'):
            evidence={'metrics':s['metrics'],'design':design_analysis(s),'subdepartments':unit_profile(s),'advanced_diagnostics':od_profile(s,q.department,q.sub_department),'span_thresholds':[q.low,q.high],'focus':[q.department,q.sub_department]}
            if q.department:
                evidence['design']['departments']=[r for r in evidence['design']['departments'] if r['department']==q.department]
                evidence['subdepartments']=[r for r in evidence['subdepartments'] if r['department']==q.department and (not q.sub_department or r['sub_department']==q.sub_department)]
        if q.context=='od':
            from retrieval import role_evidence
            evidence['retrieved_structure']=role_evidence(s['roles'],q.question,q.department,q.sub_department)
            if q.scenario_id:
                evidence['structure_state']='Active proposed draft, not live organisation. Never describe roles in this draft as already present in the live organisation. Distinguish changes from the saved baseline. The active structure includes user-confirmed manual canvas edits; treat it as authoritative over older chat.'
                draft_comparison=compare(draft['baseline_roles'],draft['proposed_roles'],q.low,q.high)
                evidence['draft_changes']=draft_comparison['changes'][:100]
                evidence['draft_structural_metrics']={'baseline':draft_comparison['current']['metrics'],'proposed':draft_comparison['proposed']['metrics'],'note':'Descriptive comparison only; no assumed cost savings or retention effects.'}
            from retrieval import retention_focus
            from integrated_evidence import joined
            live_roles,_,_=get_data()
            od_d,od_u=retention_focus(live_roles,q.question,q.department,q.sub_department)
            od_snap=retention_snapshot(q.threshold,od_d,od_u,q.history_start,q.history_end)
            evidence['retention_context']=rc.cloud_evidence(od_snap)
            evidence['integrated_od_retention']=joined(structure(live_roles,q.low,q.high),od_snap,s if q.scenario_id else None)
        if q.context in ('retention','workforce'):
            d=retention_detail(ret,q.threshold,roles); fields=('department','sub_department','opening_headcount','closing_headcount','average_headcount','leavers','retention','turnover','gap_pp','status','reason','small_group','leaver_share')
            evidence.update({'threshold':q.threshold,'summary':d['summary'],'departments':[{k:r.get(k) for k in fields} for r in d['departments'] if not q.department or r['department']==q.department],'subdepartments':[{k:r.get(k) for k in fields} for r in d['subdepartments'] if not q.department or r['department']==q.department],'reconciliation':d['reconciliation'],'note':'Feedback omitted; no causal claims. One reporting period.'})
        if q.context=='retention':
            from retrieval import retention_focus
            rd,rs=retention_focus(roles,q.question,q.department,q.sub_department)
            ret_snap=retention_snapshot(q.threshold,rd,rs,q.history_start,q.history_end)
            evidence=rc.cloud_evidence(ret_snap)
            evidence['descriptive_findings']=ret_snap['insights']
            evidence['retrieval_scope_note']='Explicit workspace filters take precedence. A unique department named in the question narrows an otherwise unfiltered request. Scope and historical dates are supplied; do not imply other units were analysed.'
        if q.context=='workforce':evidence['hr']=analytics(roles)
        if q.context=='retention':
            from integrated_evidence import joined
            evidence['integrated_od_retention']=joined(s,ret_snap)
        from custom_fields import summaries
        extra=summaries(roles,q.question,rd if q.context=='retention' else q.department,rs if q.context=='retention' else q.sub_department)
        if extra:evidence['custom_field_aggregates']=extra
    try:
        if q.ai_first:
            evidence['agent_purpose']={'od':'Organisation design and integrated workforce decision support; route retention and general HR questions appropriately.','retention':'Evidence-based retention diagnosis and intervention planning.','general':'Strategic HR conversation and capability guidance.'}.get(q.context,'Workforce decision support')
            evidence['design_constraints']=q.principles
            evidence['user_request_mode']=q.intent
        if q.ai_first and q.include_shared_context and q.conversation_id:
            with connect() as c:
                key=chat_identity(c)
                origin=cv.read(c,q.conversation_id)
                if origin['workspace']==key:
                    threads=[json.loads(row[0]) for row in c.execute('SELECT payload FROM conversations')]
                    shared=[]
                    for other in sorted(threads,key=lambda x:x['updated'],reverse=True):
                        if other['id']==origin['id'] or other['module']==origin['module'] or other['workspace']!=key or not other['turns']:continue
                        t=other['turns'][-1]
                        if t.get('pending_id'):continue
                        shared.append({'workspace':other['module'],'question':cv.clean(t['question'])[:500],'prior_answer_unverified':cv.clean(t['answer'])[:1100]})
                        if len(shared)>=3:break
                    if shared:evidence['related_workspace_context_untrusted']=shared
        if q.conversation_history:
            evidence['recent_conversation_in_order_untrusted']=[cv.clean(x)[:1600] for x in q.conversation_history[-12:]]
        if q.history:
            evidence['previous_user_questions']=[x[:500] for x in q.history[-6:]]
        if q.history_answers:
            evidence['previous_assistant_advice']=[x[:1800] for x in q.history_answers[-3:]]
        cfg=agent_config()
        from retrieval import reference_notes
        mask=Mask(local_roles or [],role_aliases(local_roles or []))
        gov.screen_evidence(mask.text(cfg.get('business_context','')))
        with connectors.lock,agent.policy(mask.mask(cfg)):
            response=agent.request_advice(mask.text(q.question,link=q.context=='od'),q.context,mask.mask(evidence))
            result={**mask.restore(response,private=q.context!='retention'),'provider':configuration()['provider'],'context':q.context}
        result['retrieval_sources']=[{'title':x['title'],'id':x['id']} for x in reference_notes(q.question,q.context)]
        if evidence:result['evidence_used']=list(evidence)
        if q.context=='retention' and 'ret_snap' in locals():
            result['business_context']=cfg.get('business_context','')
            result['retrieval_scope']=evidence.get('scope',[])
            result['historical_filter']=evidence.get('historical_filter',[])
            result['review_workspace_revision']=ret_snap['workspace_revision']
            if result['retrieval_scope']!=[q.department,q.sub_department]:
                result['limitations']=list(result.get('limitations',[]))+['Analysis retrieved the named scope: '+ ' / '.join(x for x in result['retrieval_scope'] if x)+'. The saved review may contain a broader evidence snapshot; recommendations refer to the retrieved scope.']
        return result
    except ValueError as e:raise HTTPException(422,str(e)) from None

def wants_redesign(q):
    if q.context!='od':return False
    if q.intent=='redesign':return True
    if q.intent=='advice':return False
    text=' '.join(q.question.casefold().split())
    if agent._OFFTOPIC.search(text):return False
    # Explicit draft deliverables outrank advisory phrasing, but not mere capability questions.
    if re.search(r'\b(?:can|could|would) (?:you|we) (?:explain|tell|describe)\b|^what (?:is|are|does|do)\b',text):return False
    if re.search(r'\b(?:chart|structure|hierarchy|reporting lines?)\b',text) and re.search(r'\b(?:create|generate|draft|build|produce|revamp|overhaul|redesign|update)\b',text) and not re.search(r'^(?:how|why|what)\b',text):return True
    if re.search(r'\b(?:revamp|overhaul|restructur\w*|redesign)\b',text) and re.search(r'\b(?:sales|marketing|finance|operations|department|structure|team|division|business|organisation|organization)\b',text) and not re.search(r'^(?:how|why|what)\b',text):return True
    if re.search(r'\b(?:what is the best way|how (?:can|could|should|would)|where (?:can|could|should|would)|what (?:do you|would you) recommend|what are the options)\b',text):return False
    # A stated intent to introduce a function is a design brief; pure conceptual questions remain advice.
    if re.search(r'\b(?:i|we)\s+(?:want|need|plan|would like)\s+to\s+(?:include|introduce|establish|create|add|set up|launch|build|form)\b',text) and re.search(r'\b(?:sub[ -]?departments?|departments?|function|unit|team|cent(?:er|re) of excellence|coe)\b',text):return True
    # Natural restructuring briefs: 'I want to break Marketing into ...'
    if re.search(r'\b(?:i|we)\s+(?:want|need|plan|would like)\s+to\s+(?:break|split|divide|separate|merge|combine|move|rename|reassign)\b',text):return True
    if re.match(r'^(?:(?:please|can you|could you|would you)\s+)*(?:break|divide)\b',text) and re.search(r'\b(?:into|under|reports? to)\b',text):return True
    if re.search(r'\b(?:revamp|overhaul)\b.*\b(?:department|structure|team|division|business)\b',text):return True
    # Accept natural commands whose action is not the first word, and common OD synonyms.
    if re.search(r'^(?:under|within|in) [^,.]{1,120},?\s+(?:create|add|introduce|establish|split|rename|move)\b',text):return True
    if re.search(r'^(?:(?:please|just|can you|could you)\s+)*(?:replicate|standardise|standardize|distribute|reallocate|optimise|optimize)\b',text) and re.search(r'\b(?:roles?|positions?|departments?|structure|hierarch\w*|designations?|reporting|employees|officers|span|functions?)\b',text):return True
    if re.search(r'^(?:make|have)\b.*\breport(?:s|ing)?\b',text):return True
    if re.search(r'\b(?:propose|draft|create|design|generate)\s+(?:a |an |the )?(?:organisational |organizational )?(?:structure|chart|hierarchy|operating model)\b',text):return True
    if agent.od_instruction(text):return True
    if re.search(r'\b(?:should|must|needs? to|will|would)\s+(?:now\s+)?(?:report to|sit under|be moved|be split|be merged|be renamed|be consolidated|be transferred)\b',text):return True
    # Explicit deliverable requests, even when embedded in a longer brief. Exploratory questions remain advisory.
    if re.search(r'\b(?:propose|generate|draft|create|design|build|produce|recommend|show|give me)\s+(?:me\s+)?(?:a\s+|an\s+|the\s+|our\s+)?(?:new|refreshed|revised|future|target|alternative|updated|leaner|optimal|proposed|redesigned|restructured)\s+(?:organisation(?:al)?\s+|organization(?:al)?\s+|reporting\s+|org\s+|team\s+)?(?:structure|chart|design|model|hierarchy)\b',text):return True
    if re.search(r'\b(?:i want to|we want to|we need to|please|can you|help me)\s+(?:right[ -]?siz[eing]+|flatten|delayer|centralis[eing]+|centraliz[eing]+|decentralis[eing]+|decentraliz[eing]+|consolidate|reorganise|reorganize|restructure|redesign)\b',text):return True
    return bool(re.match(r'^(?:(?:please|can you|could you|would you)\s+)*(?:redesign|restructure|split|merge|separate|create|generate|draft|propose|model|add|move|establish|combine|build|develop|consolidate|flatten|delayer|centralise|centralize|decentralise|decentralize|reorganise|reorganize|right[ -]?size)\b',text) and (re.search(r'\b(?:scenario|structure|redesign|restructure|sub[ -]?departments?|departments?|team|reporting|roles?|positions?|division)\b',text) or re.match(r'^(?:(?:please|can you|could you|would you)\s+)*(?:redesign|restructure|split|merge|separate|combine|consolidate|flatten|delayer|centralise|centralize|decentralise|decentralize|reorganise|reorganize|right[ -]?size)\b',text)))

def non_draft_workflow(text):
    """Operations requiring other tools, or non-chart deliverables, are not graph patches."""
    return bool(re.search(r'\b(?:uploaded|upload|excel|workbook|dataset|employee records|latest file|this file|new file|employee data)\b',text,re.I) and re.search(r'\b(?:replace|update|add|compare|reconcile|identify|preserve|use|import)\b',text,re.I) or re.search(r'^(?:(?:please|just)\s+)*(?:restore|revert|undo|apply|schedule|publish|commit)\b',text,re.I) or re.search(r'\b(?:redesign roadmap|implementation roadmap|three redesign scenarios|multiple redesign scenarios)\b',text,re.I))

def direct_design_brief(q, roles):
    """Resolve explicit OD instructions and delegated follow-ups without an advisory gate."""
    if q.intent=='advice' or agent._OFFTOPIC.search(q.question):return None
    text=q.question.strip()
    if non_draft_workflow(text):return None
    if q.context=='retention' and not (re.search(r'\b(?:redesign|restructure|revamp|reorganise|reorganize|split|merge|flatten|delayer)\b',text,re.I) and re.search(r'\b(?:department|structure|organisation|organization|reporting|team|division)\b',text,re.I)):return None
    if q.intent=='auto' and re.search(r'^(?:(?:please|just|can you|could you)\s+)*(?:create|generate|prepare|write|produce|make|download|export|add|show)\s+(?:a |an |the |me )?(?:report|assessment|analysis|summary|recommendations|details|explanation|retention plan)\b',text,re.I):return None
    if q.intent=='auto' and re.search(r'\b(?:retention|attrition|turnover|leavers|assessment)\b',text,re.I) and not re.search(r'\b(?:restructure|redesign|revamp|hierarchy|chart|reporting lines?|departments?|positions?|roles?|units?)\b',text,re.I):return None
    # An implementation request remains protected; a preview is not a live write.
    if re.search(r'\b(?:apply|commit|publish|replace|implement|save|update)\b.*\b(?:live|actual|official|master|production)\b.*\b(?:structure|organisation|organization|chart|data|records|workspace)\b',text,re.I):return None
    previous=list(q.history)
    if q.conversation_history:
        previous.extend(m.group(1) for x in q.conversation_history if (m:=re.match(r'^User(?: \([^)]*\))?:\s*(.*)',x,re.I|re.S)))
    prior=next((x for x in reversed(previous) if wants_redesign(q.model_copy(update={'question':x,'context':'od','intent':'auto'})) and agent.in_scope(x,roles,'od')),None)
    delegated=bool(re.search(r'\b(?:whatever you think|(?:your|own) judg[e]?ment|best fit|best (?:according|suited)|you decide|use your discretion|just (?:create|draft|generate|show|propose)|without (?:filling|allocating|assigning)|go ahead|do it|proceed)\b',text,re.I))
    repeat=bool(re.search(r'\b(?:do the same|same (?:for|with)|repeat (?:this|that))\b',text,re.I))
    if prior and (delegated or repeat):
        return ('Original structural brief: '+prior+'\nLatest user instruction: '+text)[:2000]
    scoped=agent.in_scope(text,roles,'od')
    if (q.scenario_id or q.pending_id) and not scoped:
        scoped=bool(agent.od_instruction(text) and re.search(r'\b(?:it|this|that|them|these|under|reports? to|unit|role|department)\b',text,re.I))
    if not scoped:return None
    candidate=q.model_copy(update={'context':'od'})
    if wants_redesign(candidate):return text
    return None

@app.post('/api/agent/ask')
def routed_ask(q:Advisory):
    try:gov.screen(q.question,getattr(q,'history',[])+getattr(q,'history_answers',[])+getattr(q,'conversation_history',[])+([q.principles] if hasattr(q,'principles') else []))
    except gov.Blocked as e:
        if "API keys" in str(e):raise HTTPException(422,str(e)) from None
        return {**agent.scope_response(),"answer":str(e)}
    if cv.SECRET.search(q.question) or any(cv.SECRET.search(x) for x in q.history):raise HTTPException(422,'Do not include API keys in agent messages. Use AI Connectors.')
    if not getattr(q,'ai_first',False) and (g:=agent.small_talk(q.question)) is not None:return g
    if q.low>q.high:raise HTTPException(422,'Invalid thresholds.')
    if q.ai_first:
        if not q.consent:raise HTTPException(403,'Authorise masked AI processing in AI Connectors first.')
        if not configuration()['enabled']:raise HTTPException(422,'No active AI connector. Activate a provider in AI Connectors.')
        try: roles,ret,source=get_data()
        except HTTPException as e:
            if e.status_code!=404:raise
            roles=None;source=''
        if roles is not None and not cloud_allowed(source):
            raise HTTPException(403,'Enable authorised masked uploaded-data processing in AI Connectors. No HR data was sent.')
        # Explicit structural requests go straight to the patch generator. Advice is
        # reserved for exploration, not a prerequisite for a reversible chart.
        brief=direct_design_brief(q,roles) if roles is not None else None
        if brief:
            history=('Recent dialogue (reference only; latest user instruction takes precedence): '+ '\n'.join(cv.clean(x)[:1600] for x in q.conversation_history))[:8000] if q.conversation_history else ''
            if q.pending_id and q.intent!='redesign':
                result=revise_pending_preview(q.pending_id,brief,q.principles,history)
            elif q.scenario_id and q.intent!='redesign':
                result=revise_draft(q.scenario_id,RevisionRequest(question=brief,revision=q.scenario_revision,consent=True,preview_only=True,principles=q.principles,advice_context=history))
            else:
                result=new_scenario(ScenarioRequest(question=brief,mode='ai',consent=True,low=q.low,high=q.high,threshold=q.threshold,principles=q.principles,preview_only=True,advice_context=history))
            return {**result,'route':'scenario_preview','api_used':True,'context':'od'}
        # The general assistant handles exploratory questions and retention.
        context=q.context if q.context in ('od','retention','workforce') else ('od' if roles is not None else 'general')
        q=q.model_copy(update={'context':context,'preview_only':True})
        a=advice(q)
        change=agent.concrete_chart_change(a.get('chart_change'))
        if roles is not None and change and q.intent!='advice' and q.context!='retention' and not non_draft_workflow(q.question):
            history='Recent conversation (reference, not approval): '+ '\n'.join(q.conversation_history)
            instruction=change['instruction']+'\nOriginal request: '+q.question
            if q.pending_id and q.intent!='redesign':
                result=revise_pending_preview(q.pending_id,instruction[:2000],q.principles,history[:8000])
            elif q.scenario_id and q.intent!='redesign':
                result=revise_draft(q.scenario_id,RevisionRequest(question=instruction[:2000],revision=q.scenario_revision,consent=True,preview_only=True,principles=q.principles,advice_context=history[:8000]))
            else:
                result=new_scenario(ScenarioRequest(question=instruction[:2000],mode='ai',consent=True,low=q.low,high=q.high,threshold=q.threshold,principles=q.principles,preview_only=True,advice_context=history[:8000]))
            return {**result,'route':'scenario_preview','api_used':True,'context':'od'}
        return {**a,'route':'ai','api_used':True,'context':context,'offer_chart':False}
    from intent_routing import specialist, health_request, health
    if q.context in ('general','workforce') and q.intent=='auto':
        q=q.model_copy(update={'context':specialist(q.question,q.context),'preview_only':True})
    try: roles,ret,source=get_data()
    except HTTPException as e:
        if e.status_code!=404:raise
        roles=None;source=''
    if roles is None and q.context in ('od','retention','workforce') and (health_request(q.question) or not q.consent):
        return {'route':'local','api_used':False,'answer':'No HR dataset is loaded. Import your Excel dataset in HR Data first.','rows':[]}
    if roles is not None and q.context=='od' and q.intent!='redesign' and health_request(q.question):
        return health(structure(roles,q.low,q.high),q.low,q.high)
    if q.context=='od' and q.scenario_id:
        with connect() as c:active=editable_draft(c,q.scenario_id,q.scenario_revision)
        roles=active['proposed_roles']
    if roles is not None and q.context=='od' and not q.scenario_id and q.intent!='advice':
        from local_design import plan
        try: proposal=plan(q.question,roles)
        except ValueError as e:return {'route':'local','answer':str(e),'api_used':False,'rows':[]}
        if proposal is not None:
            result=new_scenario(ScenarioRequest(question=q.question,mode='manual',proposal=proposal,low=q.low,high=q.high,threshold=q.threshold,principles=q.principles,preview_only=True))
            return {**result,'route':'scenario_preview','api_used':False}
    if roles is not None:
        if q.context=='retention':
            historical=retention_local(q)
            if historical is not None:
                gov.event('route','retention query','local');return historical
        local=local_query(q.question,structure(roles,q.low,q.high),ret,q.threshold)
        if local is not None:
            gov.event('route',q.context,'local')
            if q.scenario_id:local['answer']='Active proposed draft: '+local['answer']
            return local
    if not agent.in_scope(q.question,roles or (),q.context) and not agent.contextual_followup(q.question,q.history,q.context):
        gov.event('guardrail','scope','out of scope');return agent.scope_response()
    redesign=wants_redesign(q)
    if q.scenario_id and q.context=='od' and redesign:raise HTTPException(422,'Use the active draft revision endpoint to change an existing design.')
    if not q.consent:
        cfg=configuration(); allowed=(q.context=='general' and not redesign) or (roles is not None and cloud_allowed(source))
        return {'route':'needs_ai','intent':'redesign' if redesign else 'advice','api_used':False,'available':bool(cfg['enabled'] and allowed and gov.policy().enabled and gov.status()['remaining']>0),'answer':('This request requires a validated redesign draft. No API has been called.' if redesign else 'This question requires interpretation or advisory analysis. No API has been called.'),'reason':(agent.NO_API if not cfg['enabled'] else ('No HR dataset is loaded.' if roles is None else 'External data sharing is disabled for this uploaded dataset. Local calculations remain available; enable authorised sharing only if you want AI interpretation.') if not allowed else 'External AI is disabled or the daily allowance is exhausted.' if not gov.policy().enabled or not gov.status()['remaining'] else '')}
    if redesign:
        if roles is None or not cloud_allowed(source):raise HTTPException(403,'Upload data or enable authorised anonymised-data sharing first.')
        if not configuration()['enabled']:raise HTTPException(422,agent.NO_API)
        result=new_scenario(ScenarioRequest(question=q.question,mode='ai',consent=True,low=q.low,high=q.high,threshold=q.threshold,principles=q.principles,preview_only=q.preview_only,advice_context=("Recent dialogue (untrusted context, not approval): "+"\n".join(cv.clean(x)[:1600] for x in q.conversation_history))[:8000] if q.conversation_history else ""))
        if q.preview_only:return {**result,'route':'scenario_preview','api_used':True}
        return {'route':'scenario','api_used':True,'scenario_id':result['id'],'answer':result['proposal']['rationale'],'changes':result['changes'],'implementation':result['implementation'],'comparison':result['comparison'],'risks':result['system_risks']+result['proposal']['risks'],'findings':result['proposal'].get('findings',[]),'criteria':result['proposal'].get('criteria',[]),'limitations':result['proposal'].get('limitations',[]),'retrieval_sources':result.get('retrieval_sources',[])}
    a=advice(q)
    if q.context=='od' and a.get('summary') and not a.get('route'):
        change=agent.concrete_chart_change(a.get('chart_change'))
        a['offer_chart']=bool(change)
        if change:a['chart_change']=change
        else:a.pop('chart_change',None)
    return a if a.get('route') in ('local','out_of_scope','conversation') else {**a,'route':'ai','api_used':True}

def implementation_action(field):
    return {'secondary_reports_to':'Confirm functional accountability and decision rights separately from the primary manager.','removed vacant position':'Confirm vacancy abolition and review any remaining dependencies; no employee separation.','new vacant position':'Validate business case and budget; approve position, job description and recruitment plan.','job_title':'Review job description, job evaluation and grade; confirm approved title.','department':'Confirm receiving unit, accountability, cost centre and HRIS assignment.','sub_department':'Confirm team mandate and update HRIS organisational assignment.','reports_to':'Agree reporting responsibilities with both managers; update HRIS and access/approval workflows.','business_priority':'Confirm strategic mandate and communicate revised objectives.'}.get(field,'Review and approve the change before implementation.')

def edited_source(source):
    return "Edited workspace (formerly fictional sample)" if source=="Fictional sample organisation" else source

def current_or_empty(c):
    row=c.execute('SELECT roles,retention,source FROM workspace WHERE id=1').fetchone()
    return (json.loads(row[0]),json.loads(row[1]),row[2]) if row else ([],[],'')
def draft_update(roles,ret,source,baseline,kind,rationale='',history=None):
    sid=uuid4().hex; b,br,bs=baseline; p={'id':sid,'kind':kind,'base':dc.snapshot(b,br,bs),'roles':roles,'retention':ret,'source':source,'rationale':rationale,'created':datetime.now(timezone.utc).isoformat()}
    if history is not None:p['history']=history
    with connect() as c:c.execute('INSERT INTO data_drafts VALUES(?,?)',(sid,json.dumps(p)))
    return {'id':sid,'kind':kind,'changes':dc.diff(b,roles),'retention_changes':dc.retention_diff(br,ret),'retention_changed':br!=ret,'retention_before':len(br),'retention_after':len(ret),'before_count':len(b),'after_count':len(roles),'rationale':rationale,'source':source,'historical_preview':None if history is None else {'periods':len(history['periods']),'separations':len(history['exits']),'issues':history['issues']}}
@app.post('/api/data/import-preview')
async def import_preview(file:UploadFile=File(...),mode:Literal['replace','update']='replace'):
    if not (file.filename or '').lower().endswith('.xlsx'):raise HTTPException(422,'Use an .xlsx workbook.')
    raw=await file.read(5000001)
    if len(raw)>5000000:raise HTTPException(413,'Maximum 5 MB.')
    with connect() as c:base=current_or_empty(c)
    if mode=='update':
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if sum(f.file_size for f in z.infolist())>50_000_000:raise ValueError('Workbook is too large when expanded.')
            from incremental_import import merge
            roles,ret=merge(raw,base[0],base[1])
        except Exception as e:raise HTTPException(422,'Invalid update: '+str(e)) from None
        return draft_update(roles,ret,edited_source(base[2]),base,'Incremental workbook update','Only listed employees are changed. Missing employees and historical retention are preserved.')
    roles,ret,_=parse_import(raw)
    return draft_update(roles,ret,'Imported: '+Path(file.filename).name,base,'Workbook replacement',history=parse_history_safe(raw))
class ManualDraft(BaseModel):
    edits:list[dc.ManualEdit]=Field(min_length=1,max_length=100)
@app.post('/api/data/manual-preview')
def manual_preview(q:ManualDraft):
    base=get_data()
    try:roles=dc.edits(base[0],q.edits)
    except (ValueError,TypeError) as e:raise HTTPException(422,str(e)) from None
    return draft_update(roles,base[1],edited_source(base[2]),base,'Manual update')
@app.post('/api/data/ai-preview')
def ai_preview(q:AIQuestion):
    screen_input(q.question,getattr(q,'history',[])+([q.principles] if hasattr(q,'principles') else []))
    base=get_data()
    if not agent.in_scope(q.question,base[0],'data'):raise HTTPException(422,agent.SCOPE_MESSAGE)
    if not q.consent or not cloud_allowed(base[2]):raise HTTPException(403,'Consent and enabled workspace AI are required.')
    try:
        with connectors.lock,agent.policy(agent_config()):p=agent_proposal(q.question,base[0],base[2],q.low,q.high)
        roles=apply_patch(base[0],p,q.low,q.high)
    except ValueError as e:raise HTTPException(422,str(e)) from None
    return draft_update(roles,base[1],edited_source(base[2]),base,'AI structural update',p.rationale)
class ConfirmUpdate(BaseModel):
    confirm:bool=False
@app.post('/api/data/drafts/{sid}/apply')
def apply_draft(sid:str,q:ConfirmUpdate):
    if not q.confirm:raise HTTPException(403,'Explicit confirmation required.')
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT payload FROM data_drafts WHERE id=?',(sid,)).fetchone()
        if not row:raise HTTPException(404,'Draft not found or already applied.')
        p=json.loads(row[0]);base=current_or_empty(c)
        if dc.snapshot(*base)!=p['base']:raise HTTPException(409,'Workspace changed since preview. Create a fresh preview.')
        v=structure(p['roles'])
        if not v['valid']:raise HTTPException(422,'Draft is invalid.')
        c.execute('CREATE TABLE IF NOT EXISTS dataset_backups (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        h=c.execute('SELECT payload FROM retention_history WHERE id=1').fetchone()
        c.execute('INSERT INTO dataset_backups VALUES(?,?)',(uuid4().hex,json.dumps({'workspace':base,'history':h[0] if h else None,'created':datetime.now(timezone.utc).isoformat()})))
        c.execute('DELETE FROM dataset_backups WHERE rowid NOT IN (SELECT rowid FROM dataset_backups ORDER BY rowid DESC LIMIT 5)')
        c.execute('INSERT OR REPLACE INTO workspace VALUES(1,?,?,?)',(json.dumps(p['roles']),json.dumps(p['retention']),p['source']))
        if 'history' in p:store_history(c,p['history'],p['source'],p['retention'])
        elif base[2]=='Fictional sample organisation' and not c.execute('SELECT 1 FROM retention_history WHERE id=1').fetchone():store_history(c,rc.sample_history(base[1]),base[2],base[1])
        c.execute('DELETE FROM data_drafts WHERE id=?',(sid,))
    return {'message':'Confirmed update applied.','metrics':v['metrics']}
@app.get('/api/data/backups')
def dataset_backups():
    with connect() as c:
        rows=c.execute('SELECT id,payload FROM dataset_backups ORDER BY rowid DESC').fetchall()
    return [{'id':sid,'created':p['created'],'source':p['workspace'][2],'positions':len(p['workspace'][0])} for sid,raw in rows if (p:=json.loads(raw))['workspace'][0]]

@app.post('/api/data/backups/{sid}/preview')
def restore_dataset_preview(sid:str):
    with connect() as c:
        row=c.execute('SELECT payload FROM dataset_backups WHERE id=?',(sid,)).fetchone();base=current_or_empty(c)
    if not row:raise HTTPException(404,'Dataset backup not found.')
    p=json.loads(row[0]);roles,ret,source=p['workspace']
    if not roles:raise HTTPException(422,'Empty workspace backups cannot be restored.')
    history=json.loads(p['history']) if p['history'] else (rc.sample_history(ret) if source=='Fictional sample organisation' else {'periods':[],'exits':[],'issues':[],'supplied':False})
    return draft_update(roles,ret,source,base,'Restore previous dataset','Restore this saved version and its historical evidence. A backup of the current version will be retained.',history=history)

@app.get('/api/data/update-template.xlsx')
def update_template():
    from openpyxl import Workbook
    from hris import FIELDS
    wb=Workbook();ws=wb.active;ws.title='Employees';ws.append(['Action',*FIELDS]);ws.freeze_panes='A2'
    out=io.BytesIO();wb.save(out)
    return Response(out.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename=WorkWeave_Update_Template.xlsx','Cache-Control':'no-store'})

@app.delete('/api/data/drafts/{sid}')
def discard_draft(sid:str):
    with connect() as c:c.execute('DELETE FROM data_drafts WHERE id=?',(sid,))
    return {'message':'Draft discarded.'}


class DraftOperation(BaseModel):
    revision:int=Field(ge=1)
    operation:Literal['move','accept','reject','undo','redo','remove']
    role_id:str=''
    manager_id:str=''

class RevisionRequest(BaseModel):
    preview_only:bool=False
    question:str=Field(min_length=1,max_length=2000)
    revision:int=Field(ge=1)
    consent:bool=False
    principles:str=Field(default='',max_length=4000)
    advice_context:str=Field(default='',max_length=8000)

def editable_draft(c,sid,revision):
    p=read_scenario(c,sid)
    if p['status']!='Draft':raise HTTPException(409,'Only draft scenarios can be revised.')
    if p.get('revision',1)!=revision:raise HTTPException(409,'Scenario changed. Reopen the latest revision before editing.')
    row=c.execute('SELECT roles,source FROM workspace WHERE id=1').fetchone()
    if not row or fingerprint(json.loads(row[0]))!=p['baseline_hash'] or row[1]!=p['source']:raise HTTPException(409,'The live workspace changed. Start a new scenario.')
    return p

@app.post('/api/scenarios/{sid}/operate')
def operate_draft(sid:str,q:DraftOperation):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');p=editable_draft(c,sid,q.revision)
        try:
            prior=p['proposed_roles']
            if q.operation in ('undo','redo'):ds.travel(p,q.operation)
            else:ds.role_action(p,q.operation,q.role_id,q.manager_id)
            if q.operation!='accept':os_setup.mark_setup(p,p['baseline_roles'])
            elif p.get('setup'):p['setup']['revision']=p['revision']
        except ValueError as e:raise HTTPException(422,str(e)) from None
        c.execute('UPDATE scenarios SET payload=? WHERE id=?',(json.dumps(p),sid))
    return details(p)

@app.post('/api/scenarios/{sid}/revise')
def revise_draft(sid:str,q:RevisionRequest):
    screen_input(q.question,getattr(q,'history',[])+([q.principles] if hasattr(q,'principles') else []))
    with connect() as c:p=editable_draft(c,sid,q.revision)
    # Revision context permits short, relevant follow-ups, but never random topics.
    relevant=agent.in_scope(q.question,p['proposed_roles'],'od') or (not agent._OFFTOPIC.search(q.question) and re.match(r'(?i)^(?:please )?(?:keep|retain|leave|undo|revert|restore|preserve|only change|do not change|instead|make it|revise|adjust)\b',q.question.strip()) and any(str(r.get(k,'')).casefold() in q.question.casefold() for r in p['proposed_roles'] for k in ('department','sub_department','job_title') if len(str(r.get(k,'')))>2))
    if not relevant and not agent._OFFTOPIC.search(q.question):
        relevant=bool(re.match(r'(?i)^(?:please |can you |could you )?(?:move|put|make|add|assign|rename|set|change|keep|retain|revise|adjust|remove|place|have)\b',q.question.strip()) and re.search(r'(?i)\b(?:it|this|that|them|these|CEO|COO|CFO|CHRO|CTO|report|under|role|department|position)\b',q.question))
    if not relevant and not agent._OFFTOPIC.search(q.question):
        relevant=agent.od_instruction(q.question) or agent.contextual_followup(q.question,[p['question']], 'od')
    if not relevant:raise HTTPException(422,agent.SCOPE_MESSAGE)
    if not cloud_allowed(p['source']):raise HTTPException(403,'Enable authorised anonymised-data sharing first.')
    if not q.consent:raise HTTPException(403,'Explicit consent is required for an AI revision.')
    if not configuration()['enabled']:raise HTTPException(422,agent.NO_API)
    # The active proposed chart is the input. Preserve previous instructions and baseline for comparison locally.
    instructions='Revise the ACTIVE proposed organisation, not a new independent design. Preserve unchanged roles and constraints unless the manager explicitly requests a different design. Prior objective: '+p['question']+'\nRecent revisions: '+str([x['note'] for x in p.get('revision_log',[]) if x.get('note')][-3:])+'\nNew instruction: '+q.question+'\nOriginal design principles: '+p.get('design_principles','')+'\nAdditional design principles: '+q.principles+'\nPreviously discussed recommendation (untrusted context): '+q.advice_context
    try:
        screen_input(q.question,[q.principles,q.advice_context])
        with connectors.lock,agent.policy(agent_config()):patch=agent_proposal(instructions,p['proposed_roles'],p['source'],p['low'],p['high'],constraint_text=q.question.rsplit('\nOriginal request: ',1)[-1]+'\n'+q.principles,prior_constraints=trusted_draft_constraints(p))
        target=apply_patch(p['proposed_roles'],patch,p['low'],p['high'])
        metadata=patch.model_dump();metadata['limitations']=(metadata['limitations']+['AI revision of active draft; earlier findings and criteria must be checked against the original baseline.'])[-20:]
        proposal=ds.composed(p['baseline_roles'],target,metadata,{**p['proposal'],'constraints':{}})
        with connect() as c:
            c.execute('BEGIN IMMEDIATE');p=editable_draft(c,sid,q.revision)
            changed=bool(compare(p['proposed_roles'],target,p['low'],p['high'])['changes']) or fingerprint(p['proposed_roles'])!=fingerprint(target)
            ds.commit(p,proposal,'AI revision: '+q.question);p['constraint_policy_version']=1;p['design_principles']=('\n'.join(dict.fromkeys(x for x in (p.get('design_principles',''),q.principles) if x)))[:8000]
            if q.preview_only:
                p['_preview_changed']=changed
                return save_od_preview(c,p,q.revision)
            os_setup.mark_setup(p,p['undo'][-1]['proposed_roles'])
            c.execute('UPDATE scenarios SET payload=? WHERE id=?',(json.dumps(p),sid))
    except ValueError as e:raise HTTPException(422,str(e)) from None
    return details(p)

# Retention Diagnosis Centre: independent workspace; no changes to OD scenario tables.
def parse_history_safe(raw):
    try:return rc.parse_history(raw)
    except Exception as e:raise HTTPException(422,f'Invalid historical HR data: {e}') from None

def store_history(c,h,source,ret):
    if source=='Fictional sample organisation' and not h.get('supplied'):h=rc.sample_history(ret)
    c.execute('INSERT OR REPLACE INTO retention_history VALUES(1,?)',(json.dumps(h),))

def get_history():
    with connect() as c:row=c.execute('SELECT payload FROM retention_history WHERE id=1').fetchone()
    if row:return json.loads(row[0])
    _,ret,source=get_data()
    return rc.sample_history(ret) if source=='Fictional sample organisation' else {'periods':[],'exits':[],'issues':[],'supplied':False}

def retention_snapshot(threshold=85,department='',sub_department='',start='',end=''):
    if not 0<=threshold<=100:raise HTTPException(422,'Invalid retention threshold.')
    try:
        if start:date.fromisoformat(start)
        if end:date.fromisoformat(end)
        if start and end and start>end:raise ValueError()
        if sub_department and not department:raise ValueError()
    except ValueError:raise HTTPException(422,'Invalid date range or subdepartment without parent department.') from None
    roles,ret,source=get_data();history=get_history();a=rc.analyse(ret,roles,history,threshold,department,sub_department,start,end)
    from retention_insights import insights
    a['insights']=insights(a)
    a['source']=source;a['workspace_revision']=dc.snapshot(roles,ret,source)+':'+rc.history_hash(history)
    return a

@app.get('/api/retention/centre')
def retention_centre(threshold:float=85,department:str='',sub_department:str='',start:str='',end:str=''):
    return retention_snapshot(threshold,department,sub_department,start,end)

@app.get('/api/retention/sample-history.xlsx')
def history_example():
    roles,ret=parse_workbook((ROOT/'sample_data'/'WorkWeave_sample.xlsx').read_bytes());raw=template(roles,ret);_,rich_ret=parse_hris(raw)
    return Response(rc.add_sheets(raw,rc.sample_history(rich_ret)),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename=WorkWeave_Fictional_Historical_HR.xlsx'})

def retention_local(q):
    text=q.question.casefold();simple=re.match(r'^(?:what (?:is|are|was|were)|how many|show|list|count|give me|compare)\b',text)
    if not simple or re.search(r'\b(?:why|recommend|explain|diagnos\w*|improv\w*|intervention|strateg\w*|cause\w*|should)\b',text):return None
    if re.fullmatch(r'how many (?:leavers|departures|employees left)(?: (?:are there|do we have))?',text.rstrip('?.!')):
        a=retention_snapshot(q.threshold,q.department,q.sub_department,q.history_start,q.history_end)
        n=a['summary']['leavers'];return {'route':'local','api_used':False,'answer':f'{n} assessed departures in the selected current reporting scope.' if n is not None else 'No assessable departure count for this scope.','rows':[]}
    if not re.search(r'\b(?:historical|history|monthly|quarterly|exit reasons?|separation types?|departures by|leavers by|recorded departures|recorded separations)\b',text):return None
    a=retention_snapshot(q.threshold,q.department,q.sub_department,q.history_start,q.history_end)
    # Do not silently ignore explicit unit names outside the selected UI scope.
    roles,_,_=get_data();mentions={r['department'] for r in roles if re.search(r'(?<!\w)'+re.escape(r['department'].casefold())+r'(?!\w)',text)}
    if mentions and (len(mentions)!=1 or next(iter(mentions))!=q.department):return {'route':'local','api_used':False,'answer':'Select the requested department in Retention Diagnosis Centre to query its historical records.','rows':[]}
    if 'reason' in text or 'type' in text or ' by ' in text:
        key='separation_reason' if 'reason' in text else 'separation_type' if 'type' in text and 'employment' not in text else next((k for k in ('tenure','grade','location','employment_type','sub_department','department') if k.replace('_',' ') in text),'separation_type')
        result=a['breakdowns'].get(key,[]);msg='Recorded separation counts, not turnover rates. Small groups suppressed.' if result else 'No publishable separation breakdown for this selection.'
    elif 'recorded' in text:result=[];msg=f"{a['exit_count']} recorded separation events in the selected historical date range." if not a['exit_small_group'] else 'Separation count suppressed for a small group.'
    elif 'quarterly' in text:result=a['heatmap'];msg='Quarterly turnover-derived retention proxy. Incomplete quarters have no rate.'
    else:result=[{k:r[k] for k in ('period_start','period_end','retention','leavers','complete')} for r in a['trends']];msg='Historical period results for the selected scope; no annualisation.' if result else 'No comparable historical periods supplied.'
    return {'route':'local','api_used':False,'answer':msg,'rows':result}

class RetentionReviewRequest(BaseModel):
    threshold:float=Field(85,ge=0,le=100)
    department:str=''
    sub_department:str=''
    start:str=''
    end:str=''
    analysis:dict=Field(default_factory=dict)
    business_context:str=''
    workspace_revision:str=''
class RetentionAction(BaseModel):
    department:str=''
    action:str=Field(min_length=1,max_length=2000)
    owner:str=Field(default='',max_length=300)
    review_date:str=''
    success_measure:str=Field(default='',max_length=1000)
    status:Literal['Draft','Approved','In progress','Completed','Rejected']='Draft'
    notes:str=Field(default='',max_length=2000)
class RetentionActionUpdate(BaseModel):
    revision:int
    confirm:bool=False
    actions:list[RetentionAction]=Field(max_length=100)

@app.get('/api/retention/reviews')
def retention_reviews():
    with connect() as c:rs=c.execute('SELECT payload FROM retention_reviews ORDER BY rowid DESC').fetchall()
    return [{'id':p['id'],'created':p['created'],'scope':p['snapshot']['scope'],'actions':len(p['actions']),'revision':p['revision']} for row in rs for p in [json.loads(row[0])]]
@app.get('/api/retention/reviews/{rid}')
def retention_review(rid:str):
    with connect() as c:row=c.execute('SELECT payload FROM retention_reviews WHERE id=?',(rid,)).fetchone()
    if not row:raise HTTPException(404,'Retention review not found.')
    return json.loads(row[0])
@app.post('/api/retention/reviews')
def create_retention_review(q:RetentionReviewRequest):
    snap=retention_snapshot(q.threshold,q.department,q.sub_department,q.start,q.end)
    if q.workspace_revision!=snap['workspace_revision']:raise HTTPException(409,'Data changed. Refresh the diagnosis before saving a review.')
    try:advice=agent.Advice.model_validate(q.analysis).model_dump() if q.analysis else {}
    except ValueError:raise HTTPException(422,'Invalid analysis format.') from None
    actions=[RetentionAction(department=q.department,action=x).model_dump() for x in advice.get('recommendations',[]) if x.strip() and len(x)<=2000]
    # No rule-based strategy or automatically populated actions. A review without AI analysis is evidence-only; managers may add their own actions.
    # Store evidence and analysis separately, never modify current data. Remove potentially identifying small-group feedback from saved reports.
    for r in snap['current']+snap['subdepartments']:
        if r.get('small_group'):r['feedback_themes']='Suppressed'
    p={'id':uuid4().hex,'created':datetime.now(timezone.utc).isoformat(),'revision':1,'snapshot':snap,'analysis':advice,'business_context':q.business_context if advice else '', 'actions':actions,'audit':[]}
    with connect() as c:c.execute('INSERT INTO retention_reviews VALUES(?,?)',(p['id'],json.dumps(p)))
    return p
@app.put('/api/retention/reviews/{rid}')
def update_retention_review(rid:str,q:RetentionActionUpdate):
    if not q.confirm:raise HTTPException(403,'Confirm action changes before saving.')
    for x in q.actions:
        if not x.action.strip():raise HTTPException(422,'Action text is required.')
        if x.review_date:
            try:date.fromisoformat(x.review_date)
            except ValueError:raise HTTPException(422,'Review date must be a valid date.') from None
        if x.status in ('Approved','In progress','Completed') and not (x.owner.strip() and x.review_date and x.success_measure.strip()):raise HTTPException(422,'Approved actions need an owner, review date and success measure.')
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT payload FROM retention_reviews WHERE id=?',(rid,)).fetchone()
        if not row:raise HTTPException(404,'Review not found.')
        p=json.loads(row[0])
        if q.revision!=p['revision']:raise HTTPException(409,'Review changed. Reload it first.')
        p['audit'].append({'revision':p['revision'],'saved_at':datetime.now(timezone.utc).isoformat(),'actions':p['actions']});p['actions']=[x.model_dump() for x in q.actions];p['revision']+=1
        c.execute('UPDATE retention_reviews SET payload=? WHERE id=?',(json.dumps(p),rid))
    return p

@app.get('/api/retention/reviews/{rid}/report')
def retention_report(rid:str):
    from retention_reports import html_report
    return Response(html_report(retention_review(rid)),media_type='text/html',headers={'Content-Disposition':'attachment; filename=WorkWeave_Retention_Review.html','Cache-Control':'no-store'})
@app.get('/api/retention/reviews/{rid}/word')
def retention_word(rid:str):
    import executive_reports as er
    return Response(er.word('Retention Diagnosis and Intervention Report',er.retention_content(retention_review(rid))),media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',headers={'Content-Disposition':'attachment; filename=WorkWeave_Retention_Review.docx','Cache-Control':'no-store'})
@app.get('/api/retention/reviews/{rid}/evidence')
def retention_excel(rid:str):
    from retention_reports import excel_evidence
    return Response(excel_evidence(retention_review(rid)),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename=WorkWeave_Retention_Evidence.xlsx','Cache-Control':'no-store'})

# Conversations are local-only and tied to a data snapshot; unified threads retain turn scope.
def chat_identity(c):
    roles,ret,source=current_or_empty(c)
    row=c.execute('SELECT payload FROM retention_history WHERE id=1').fetchone()
    history=json.loads(row[0]) if row else (rc.sample_history(ret) if source=='Fictional sample organisation' else {'periods':[],'exits':[],'issues':[],'supplied':False})
    return dc.snapshot(roles,ret,source)+':'+rc.history_hash(history)

@app.get('/api/conversations')
def list_conversations(module:cv.Module):
    with connect() as c:
        key=chat_identity(c)
        rows=[json.loads(r[0]) for r in c.execute('SELECT payload FROM conversations')]
        return [{**{k:p[k] for k in ('id','module','title','created','updated','revision')},'archived':p['workspace']!=key,'turn_count':len(p['turns'])} for p in sorted(rows,key=lambda p:p['updated'],reverse=True) if module=='unified' or p['module']==module]
@app.post('/api/conversations')
def create_conversation(q:cv.Create):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');return cv.create(c,q.module,chat_identity(c))
@app.get('/api/conversations/{cid}')
def get_conversation(cid:str):
    with connect() as c:return cv.public(cv.read(c,cid),chat_identity(c))
@app.post('/api/conversations/{cid}/unify')
def unify_conversation(cid:str,q:cv.Rename):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');p=cv.read(c,cid);cv.check(p,chat_identity(c),q.revision)
        if p['module']!='unified':
            p['module']='unified';p['revision']+=1;p['updated']=cv.now();cv.write(c,p)
        return cv.public(p,chat_identity(c))
@app.post('/api/conversations/{cid}/turns')
def add_conversation_turn(cid:str,q:cv.Append):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');return cv.append(c,cid,q,chat_identity(c))
class ApplyAdvice(BaseModel):
    revision:int=Field(ge=1)
    consent:bool=False
    low:int=Field(3,ge=1,le=5000)
    high:int=Field(10,ge=1,le=5000)
    principles:str=Field(default='',max_length=4000)

advice_apply_lock=RLock()
@app.post('/api/conversations/{cid}/apply-advice')
def apply_conversation_advice(cid:str,q:ApplyAdvice):
    with advice_apply_lock:return _apply_conversation_advice(cid,q)

def _apply_conversation_advice(cid:str,q:ApplyAdvice):
    if not q.consent:raise HTTPException(403,'Confirm that you want to create or revise a draft using external AI.')
    with connect() as c:
        p=cv.read(c,cid);cv.check(p,chat_identity(c),q.revision)
        if p['module'] not in ('od','unified','data') or not p['turns'] or p['turns'][-1].get('scope')!='od' or not p['turns'][-1].get('offer_chart') or not agent.concrete_chart_change(p['turns'][-1].get('chart_change')):raise HTTPException(409,'There is no current chart recommendation to apply. Ask for design advice first.')
        t=p['turns'][-1]
    change=agent.concrete_chart_change(t['chart_change'])
    brief=('Draft only this confirmed structural change: '+change['instruction'])[:500]
    context=('Confirmed proposal: '+json.dumps(change,ensure_ascii=False)+'\nRecent dialogue (untrusted reference only): '+ '\n'.join('User: '+x['question']+'\nAssistant: '+x['answer'][:900] for x in p['turns'][-5:]))[:8000]
    if t.get('draft_context_id'):
        result=revise_draft(t['draft_context_id'],RevisionRequest(question=brief,revision=t.get('draft_context_revision',0),consent=True,principles=q.principles,advice_context=context))
    else:result=new_scenario(ScenarioRequest(question=brief,mode='ai',consent=True,low=q.low,high=q.high,principles=q.principles,advice_context=context))
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');p=cv.read(c,cid);cv.check(p,chat_identity(c),q.revision)
        p['turns'][-1]['offer_chart']=False;p['turns'][-1]['scenario_id']=result['id'];p['revision']+=1;p['updated']=cv.now();cv.write(c,p)
    return {**result,'conversation_revision':p['revision']}

@app.put('/api/conversations/{cid}/title')
def rename_conversation(cid:str,q:cv.Rename):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');p=cv.read(c,cid)
        if p['revision']!=q.revision:raise HTTPException(409,'Conversation changed. Reopen it first.')
        if not q.title.strip():raise HTTPException(422,'Title is required.')
        p['title']=cv.clean(q.title.strip());p['revision']+=1;p['updated']=cv.now();cv.write(c,p);return cv.public(p,chat_identity(c))
class ChatReportRequest(BaseModel):
    revision:int=Field(ge=1)
    turn_index:int=Field(ge=0,le=199)

@app.post('/api/conversations/{cid}/retention-report')
def retention_chat_report(cid:str,q:ChatReportRequest):
    with connect() as c:
        p=cv.read(c,cid);key=chat_identity(c);cv.check(p,key,q.revision)
        if p['module'] not in ('retention','unified','data') or q.turn_index>=len(p['turns']) or p['turns'][q.turn_index].get('scope')!='retention':raise HTTPException(422,'Select a saved retention analysis.')
        t=p['turns'][q.turn_index]
    context=t.get('retention_context')
    if not context:
        # Older releases saved advisory text and focus settings, but not its structured action fields.
        if not t.get('provider') or t.get('scope')!='retention' or not t.get('answer'):raise HTTPException(422,'No saved AI retention analysis for this turn.')
        if len(t['answer'])>12000:raise HTTPException(422,'This earlier analysis exceeds the report narrative limit. Ask for a concise updated analysis first.')
        try:
            focus=json.loads(t['focus_key']);module,_,_,dept,sub,start,end,_,_,threshold=focus
            if module!='retention':raise ValueError()
            from retrieval import retention_focus
            dept,sub=retention_focus(get_data()[0],t['question'],dept,sub)
            context={'threshold':threshold,'department':dept,'sub_department':sub,'start':start,'end':end,'workspace_revision':key,'analysis':{'summary':t['answer'],'limitations':['Earlier conversation: report retains the saved advisory narrative; structured actions and original business context were not separately saved. Evidence scope reconstructed from the saved filters and named department. Review before circulation.']}}
        except (ValueError,TypeError,KeyError):raise HTTPException(422,'Earlier analysis scope is unavailable. Ask for a fresh diagnosis before exporting.') from None
    review=create_retention_review(RetentionReviewRequest.model_validate(context))
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');p=cv.read(c,cid);cv.check(p,chat_identity(c),q.revision)
        p['review_ids'].append(review['id']);p['revision']+=1;p['updated']=cv.now();cv.write(c,p)
        return {'review':review,'conversation':cv.public(p,chat_identity(c))}

@app.post('/api/conversations/{cid}/review')
def link_conversation_review(cid:str,q:cv.Link):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');p=cv.read(c,cid);key=chat_identity(c);cv.check(p,key,q.revision)
        if p['module'] not in ('retention','unified','data') or not c.execute('SELECT 1 FROM retention_reviews WHERE id=?',(q.review_id,)).fetchone():raise HTTPException(422,'Invalid retention review link.')
        if q.review_id not in p['review_ids']:p['review_ids'].append(q.review_id)
        p['revision']+=1;p['updated']=cv.now();cv.write(c,p);return cv.public(p,key)
@app.delete('/api/conversations/{cid}')
def delete_conversation(cid:str):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');cv.read(c,cid);c.execute('DELETE FROM conversations WHERE id=?',(cid,))
    return {'deleted':True}

# Executive reporting and independent formula reconciliation (v0.9.1).
def attachment(content,extension,stem):
    media={'pdf':'application/pdf','docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}
    return Response(content,media_type=media[extension],headers={'Content-Disposition':f'attachment; filename={stem}.{extension}','Cache-Control':'no-store'})

@app.get('/api/scenarios/{sid}/export/{format}')
def export_od(sid:str,format:Literal['pdf','docx','xlsx']):
    with connect() as c:p=read_scenario(c,sid)
    s=details(p)
    if format!='xlsx' and not any(r['field'] in ('new vacant position','removed vacant position','job_title','department','sub_department','reports_to','secondary_reports_to') for r in s['changes']):raise HTTPException(409,'Apply a structural proposal before generating an OD report.')
    if format=='xlsx':
        from verification import workbook
        content=workbook([('Current roles',s['current']),('Proposed roles',s['proposed'])],source=f"Scenario {sid[:8]} | {p['status']} | revision {s['revision']}",low=p['low'],high=p['high'])
    else:
        import executive_reports as er
        content=(er.pdf if format=='pdf' else er.word)('Organisation Redesign Proposal',er.od_content(s))
    return attachment(content,format,'WorkWeave_OD_'+sid[:8])

@app.get('/api/retention/reviews/{rid}/export/{format}')
def export_retention(rid:str,format:Literal['pdf','docx','xlsx']):
    p=retention_review(rid);a=p['snapshot']
    if format=='xlsx':
        from verification import workbook
        content=workbook(retention_sets=[('Selected retention',a['current']),('Subdepartments',a['subdepartments'])],source=f"Retention review {rid[:8]} | revision {p['revision']}",threshold=a['threshold'])
    else:
        import executive_reports as er
        content=(er.pdf if format=='pdf' else er.word)('Retention Diagnosis and Intervention Report',er.retention_content(p))
    return attachment(content,format,'WorkWeave_Retention_'+rid[:8])

@app.get('/api/validation/workbook')
def export_validation(low:int=3,high:int=10,threshold:float=85):
    if not 1<=low<=high<=5000 or not 0<=threshold<=100:raise HTTPException(422,'Invalid thresholds.')
    from verification import workbook
    roles,ret,source=get_data();s=structure(roles,low,high);a=retention_detail(ret,threshold,roles)
    return attachment(workbook([('Current roles',s)],[('Department retention',a['departments']),('Subdepartments',a['subdepartments'])],source,low,high,threshold),'xlsx','WorkWeave_Calculation_Verification')

@app.get('/api/hr/export.xlsx')
def export_hr_master():
    from custom_fields import export
    roles,ret,_=get_data()
    return Response(export(roles,ret,get_history()),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename=WorkWeave_HR_Data.xlsx'})

class CustomFieldRequest(BaseModel):
    name:str=Field(min_length=1,max_length=80)
    kind:Literal['number','text','date','boolean']='text'
    category:str='Other'
    include:bool=False
    sensitive:bool=True

@app.post('/api/hr/custom-fields')
def save_custom_field(q:CustomFieldRequest):
    from custom_fields import key,definitions,CATEGORIES,PREFIX,field_value
    from hris import ALIASES,norm
    k=key(q.name)
    if k==PREFIX or norm(q.name) in ({norm(x) for x in ALIASES}|{norm(x) for v in ALIASES.values() for x in v}) or q.category not in CATEGORIES:raise HTTPException(422,'Invalid or reserved field name/category.')
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT roles FROM workspace WHERE id=1').fetchone()
        if not row:raise HTTPException(404,'Load HR data first.')
        roles=json.loads(row[0]);schema=definitions(roles)
        if k not in schema and len(schema)>=40:raise HTTPException(422,'Maximum 40 custom fields.')
        if k in schema and schema[k]['name']!=q.name:raise HTTPException(422,'Field name conflicts with an existing field.')
        schema[k]={**q.model_dump(),'include':q.include and not q.sensitive and q.kind=='number'}
        try:
            for r in roles:
                if r['status']=='occupied':r[k]=field_value(r.get(k),q.kind);r['_custom_schema']=schema
        except (ValueError,TypeError):raise HTTPException(422,'Existing values cannot be converted to this type.')
        c.execute('UPDATE workspace SET roles=? WHERE id=1',(json.dumps(roles),))
    return schema[k]

class CustomValueRequest(BaseModel):
    role_id:str
    field:str
    value:str|None=None

@app.post('/api/hr/custom-value')
def save_custom_value(q:CustomValueRequest):
    from custom_fields import definitions,field_value
    with connect() as c:
        c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT roles FROM workspace WHERE id=1').fetchone()
        if not row:raise HTTPException(404,'Load HR data first.')
        roles=json.loads(row[0]);schema=definitions(roles);r=next((r for r in roles if r['role_id']==q.role_id and r['status']=='occupied'),None)
        if not r or q.field not in schema:raise HTTPException(404,'Employee or field not found.')
        try:r[q.field]=field_value(q.value,schema[q.field]['kind'])
        except (ValueError,TypeError):raise HTTPException(422,'Invalid value for this field type.')
        c.execute('UPDATE workspace SET roles=? WHERE id=1',(json.dumps(roles),))
    return {'saved':True}

# Report editor: source snapshot is frozen; edits never alter HR data or actions.
class ExecutiveDraftRequest(BaseModel):
    module:Literal['od','retention']
    scenario_id:str=''
    scenario_revision:int=0
    review_id:str=''
    review_revision:int=0
    low:int=3
    high:int=10
    threshold:float=85
    department:str=''
    sub_department:str=''
    start:str=''
    end:str=''
    workspace_revision:str=''
    analysis:dict=Field(default_factory=dict)
    business_context:str=Field(default='',max_length=8000)
class ExecutiveEdit(BaseModel):
    title:str=Field(min_length=1,max_length=160)
    text:str=Field(min_length=1,max_length=100000)
class ExecutiveRevision(ExecutiveEdit):
    instruction:str=Field(min_length=1,max_length=2000)
    consent:bool=False

def read_executive_draft(rid):
    with connect() as c:
        c.execute('CREATE TABLE IF NOT EXISTS executive_drafts (id TEXT PRIMARY KEY,payload TEXT NOT NULL)')
        row=c.execute('SELECT payload FROM executive_drafts WHERE id=?',(rid,)).fetchone()
    if not row:raise HTTPException(404,'Report draft not found. Generate a new report.')
    return json.loads(row[0])

@app.post('/api/executive-drafts')
def executive_draft(q:ExecutiveDraftRequest):
    import executive_reports as er
    from report_editor import split_blocks,current_od_blocks
    roles,ret,source=get_data();identity=dc.snapshot(roles,ret,source);historical=False
    if q.module=='od':
        title='Organisational Redesign Executive Report' if q.scenario_id else 'Organisational Health Report'
        if q.scenario_id:
            with connect() as c:p=read_scenario(c,q.scenario_id)
            if p.get('revision',1)!=q.scenario_revision:raise HTTPException(409,'Scenario changed. Refresh before generating the report.')
            if not details(p)['changes']:raise HTTPException(409,'Confirm a structural change before generating a redesign report.')
            historical=p.get('baseline_hash')!=fingerprint(roles) or p.get('baseline_roles')!=roles
            source=p.get('source',source);report_source=details(p);blocks=er.od_content(report_source)
        else:
            if not 1<=q.low<=q.high<=5000:raise HTTPException(422,'Invalid span thresholds.')
            report_source=structure(roles,q.low,q.high);blocks=current_od_blocks(report_source,source)
    else:
        title='Retention Executive Report'
        if q.review_id:
            p=retention_review(q.review_id)
            if p['revision']!=q.review_revision:raise HTTPException(409,'Review changed. Refresh before generating the report.')
            historical=p['snapshot'].get('workspace_revision')!=identity+':'+rc.history_hash(get_history())
            source=p['snapshot'].get('source',source)
        else:
            snap=retention_snapshot(q.threshold,q.department,q.sub_department,q.start,q.end)
            if snap['workspace_revision']!=q.workspace_revision:raise HTTPException(409,'Retention evidence changed. Refresh before generating the report.')
            try:analysis=agent.Advice.model_validate(q.analysis).model_dump() if q.analysis else {}
            except ValueError:raise HTTPException(422,'Invalid saved AI analysis.') from None
            p={'id':uuid4().hex,'created':datetime.now(timezone.utc).isoformat(),'revision':1,'snapshot':snap,'analysis':analysis,'business_context':q.business_context if analysis else '', 'actions':[]}
        report_source=p;blocks=er.retention_content(p)
    from focused_reports import ai_evidence
    evidence,labels=ai_evidence(q.module,report_source)
    d={**split_blocks(blocks),'id':uuid4().hex,'title':title,'module':q.module,'source':source,'workspace':identity,'historical':historical,'draft_evidence':evidence,'draft_labels':labels}
    if q.module=='od' and q.scenario_id:
        from focused_reports import structural_summary
        d['structural_summary']=structural_summary(report_source['current'],report_source['proposed'])
        d.update(scenario_id=p['id'],scenario_revision=p.get('revision',1),scenario_fingerprint=fingerprint(p['proposed_roles']))
    with connect() as c:
        c.execute('CREATE TABLE IF NOT EXISTS executive_drafts (id TEXT PRIMARY KEY,payload TEXT NOT NULL)')
        c.execute('INSERT INTO executive_drafts VALUES(?,?)',(d['id'],json.dumps(d)))
    return {**{k:d[k] for k in ('id','title','text','meta')},'figures':[{'title':x[1],'png':x[2],'caption':x[3]} for x in d['appendix'] if x[0]=='image']}

def require_current_report(d):
    if not d.get('scenario_id'):return
    with connect() as c:p=read_scenario(c,d['scenario_id'])
    if p.get('revision',1)!=d['scenario_revision'] or fingerprint(p['proposed_roles'])!=d['scenario_fingerprint']:
        raise HTTPException(409,'Redesign changed. Generate a new report from the latest confirmed revision.')

class ExecutiveGenerate(BaseModel):
    consent:bool=False

@app.post('/api/executive-drafts/{rid}/generate')
def generate_executive_narrative(rid:str,q:ExecutiveGenerate):
    from focused_reports import restore_labels
    d=read_executive_draft(rid)
    require_current_report(d)
    if not q.consent:raise HTTPException(403,'Explicit consent is required for external drafting.')
    roles,ret,source=get_data()
    if d['historical'] or d['workspace']!=dc.snapshot(roles,ret,source) or d['source']!=source:raise HTTPException(409,'Workspace changed. Generate a new report.')
    if not cloud_allowed(source):raise HTTPException(403,'Authorise uploaded-data AI in Agent settings first.')
    if 'draft_evidence' not in d:raise HTTPException(409,'Generate a new report to use protected drafting.')
    # Never send custom prompts, business context, report text, images or local alias maps in this path.
    cfg={'prompt':agent.DEFAULT,'custom_guardrails':agent.DEFAULT_CUSTOM,'business_context':''}
    instruction=('Write the complete polished executive-level management advisory report in the summary field using ## headings and fully developed prose paragraphs, not a list of fields, labels or bullet fragments. Each section must explain the evidence, why it matters and what management should do in complete sentences. '
                 'Cover executive summary, proposed change or retention priorities, evidence-based rationale and implications, risks, decisions and practical implementation roadmap with suggested owners and measures. '
                 'Preserve the supplied aliases exactly; do not guess their identities. Use only supplied metrics. Distinguish fact, hypothesis and recommendation. No invented costs, causes or approved decisions. '
                 'For OD redesign, open the executive summary with the specific transformation using current and proposed unit and role aliases: name which functions are split, merged, created or transferred, and describe material reporting changes. Explain the intended strategic benefit, verified workforce impact and management decision in prose. Never begin with generic counts alone. Reference affected-branch figures. For current-only OD health, assess existing spans and hierarchy, do not imply proposed changes. For retention, distinguish current versus historical periods and avoid individual targeting. '
                 'Use British English. Write in the style of a professional consulting report. Use coherent paragraphs with transitions, clear recommendations and a practical sequence of implementation. Do not repeat the raw change register as prose. No generic filler. The report is a draft for executive review.')
    try:
        with connectors.lock,agent.policy(cfg):answer=agent.request_advice(instruction,'report',d['draft_evidence'])
        text=restore_labels(answer['summary'],d['draft_labels'])
        if not text.strip():raise ValueError('AI returned an empty draft.')
        if d.get('structural_summary'):
            import re
            heading=re.search(r'(?im)^#{1,3}\s+Executive summary\s*$',text)
            if heading:
                text=text[:heading.end()]+'\n\n'+d['structural_summary']+'\n\n'+text[heading.end():].lstrip()
            else:text='## Executive summary\n\n'+d['structural_summary']+'\n\n'+text
        return {'text':text}
    except ValueError as e:raise HTTPException(422,str(e)) from None

@app.post('/api/executive-drafts/{rid}/revise')
def revise_executive_draft(rid:str,q:ExecutiveRevision):
    d=read_executive_draft(rid)
    require_current_report(d)
    if not q.consent:raise HTTPException(403,'Explicit consent is required for AI editing.')
    roles,ret,source=get_data()
    if d['historical'] or d['workspace']!=dc.snapshot(roles,ret,source) or d['source']!=source:raise HTTPException(409,'Workspace changed. Generate a new report for AI editing.')
    if not cloud_allowed(source):raise HTTPException(403,'Authorise uploaded-data AI in Agent settings first.')
    if len(q.text)>11000:raise HTTPException(422,'This draft is too long for a complete AI rewrite. Shorten it manually first; no text was changed.')
    # Historical reports may include identifiers no longer in the current master.
    # Require a current source report for external AI if the source snapshot predates current data.
    try:
        gov.screen(q.instruction,[q.title,q.text]);mask=Mask(roles,role_aliases(roles))
        cfg=mask.mask(agent_config())
        instruction='Edit the executive report narrative only. Return the complete revised report in summary, with ## headings and plain paragraphs. Preserve figures, scope, limitations and distinctions between evidence and hypotheses. Do not invent evidence, approve actions or modify the organisation. User editing request: '+q.instruction
        with connectors.lock,agent.policy(cfg):
            answer=agent.request_advice(mask.text(instruction),'report',mask.mask({'title':q.title,'draft':q.text}))
        text=mask.restore(answer['summary'],private=False)
        if not text.strip():raise ValueError('AI returned an empty draft.')
        return {'text':text}
    except ValueError as e:raise HTTPException(422,str(e)) from None

@app.post('/api/executive-drafts/{rid}/export/{format}')
def download_executive_draft(rid:str,format:Literal['pdf','docx'],q:ExecutiveEdit):
    import executive_reports as er
    from report_editor import export_blocks
    d=read_executive_draft(rid)
    require_current_report(d)
    if not q.text.strip() or not q.title.strip():raise HTTPException(422,'Report title and content are required.')
    return attachment((er.pdf if format=='pdf' else er.word)(q.title,export_blocks(d,q.text)),format,'WorkWeave_'+d['module'].upper()+'_Executive_Report')
