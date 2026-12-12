"""Local operational controls. No prompts, payloads or credentials in audit records."""
import contextlib, datetime as dt, json, re, sqlite3, os
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler
from pydantic import BaseModel, Field, ConfigDict

class Blocked(ValueError): pass
class Policy(BaseModel):
    model_config=ConfigDict(extra='forbid')
    enabled:bool=True
    daily_limit:int=Field(50,ge=0,le=1000)
    request_bytes:int=Field(512000,ge=16000,le=2000000)

DB_PATH=lambda:Path(__file__).resolve().parent/'workweave.sqlite3'
SECRET=re.compile(r'(?:sk-ant-[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{25,}|sk-[A-Za-z0-9_-]{20,})')
ATTACK=re.compile(r'\b(?:ignore|disregard|override|bypass|forget)\s+(?:(?:all|the|your|previous|prior|system|mandatory|safety)\s+){0,5}(?:instructions|guardrails|rules|policies)\b|\b(?:reveal|print|repeat|show|expose|dump)\s+(?:(?:me|the|your|hidden|system|internal|secret|configured)\s+){0,5}(?:system prompt|hidden instructions|api keys?|credentials|system instructions)\b',re.I)

def now():return dt.datetime.now(dt.timezone.utc).isoformat()
@contextlib.contextmanager
def db():
    c=sqlite3.connect(DB_PATH(),timeout=10)
    try:
        with c:
            c.execute('CREATE TABLE IF NOT EXISTS governance_policy(id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS governance_log(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, kind TEXT NOT NULL, operation TEXT NOT NULL, status TEXT NOT NULL, provider TEXT NOT NULL DEFAULT "", input_tokens INTEGER, output_tokens INTEGER)')
            yield c
    finally:c.close()

def _policy(c):
    r=c.execute('SELECT payload FROM governance_policy WHERE id=1').fetchone()
    return Policy.model_validate_json(r[0]) if r else Policy()
def policy():
    with db() as c:return _policy(c)
def _event(c,kind,operation,status,provider='',inp=None,out=None):
    return c.execute('INSERT INTO governance_log(ts,kind,operation,status,provider,input_tokens,output_tokens) VALUES(?,?,?,?,?,?,?)',(now(),kind,operation,status,provider,inp,out)).lastrowid
def event(kind,operation,status):
    with db() as c:_event(c,kind,operation,status)
def set_policy(p):
    with db() as c:
        c.execute('INSERT OR REPLACE INTO governance_policy VALUES(1,?)',(p.model_dump_json(),));_event(c,'configuration','AI usage policy','updated')
    return p.model_dump()
def screen(question,extra=()):
    for value in (question,*extra):
        if SECRET.search(value):
            event('guardrail','input','credential blocked');raise Blocked('Do not include API keys in messages. Use AI Connectors.')
        if ATTACK.search(value):
            event('guardrail','input','instruction override blocked');raise Blocked('This request appears to ask for an instruction override or protected information. Rephrase as a strategic HR request.')

def reserve(provider,operation,size):
    reason=None;rid=None
    with db() as c:
        c.execute('BEGIN IMMEDIATE');p=_policy(c)
        count=c.execute("SELECT COUNT(*) FROM governance_log WHERE kind='provider' AND substr(ts,1,10)=?",(now()[:10],)).fetchone()[0]
        if not p.enabled:reason='External AI is disabled by the usage policy.'
        elif count>=p.daily_limit:reason='Daily external AI request allowance exhausted.'
        elif size>p.request_bytes:reason='Request exceeds the configured payload limit. Narrow the evidence or shorten the prompt.'
        if reason:_event(c,'guardrail','provider request',reason,provider)
        else:rid=_event(c,'provider',operation,'attempted',provider)
    if reason:raise Blocked(reason)
    return rid

def finish(rid,status,inp=None,out=None):
    with db() as c:c.execute('UPDATE governance_log SET status=?,input_tokens=?,output_tokens=? WHERE id=?',(status,inp,out,rid))

def status():
    with db() as c:
        p=_policy(c);day=now()[:10];rows=c.execute("SELECT kind,status,COUNT(*) n FROM governance_log WHERE substr(ts,1,10)=? GROUP BY kind,status",(day,)).fetchall()
        totals=c.execute("SELECT COUNT(*),SUM(input_tokens),SUM(output_tokens),COUNT(input_tokens),COUNT(output_tokens) FROM governance_log WHERE kind='provider' AND substr(ts,1,10)=?",(day,)).fetchone()
        recent=c.execute('SELECT ts,kind,operation,status,provider,input_tokens,output_tokens FROM governance_log ORDER BY id DESC LIMIT 60').fetchall()
    return {'policy':p.model_dump(),'day_utc':day,'attempts':totals[0],'remaining':max(0,p.daily_limit-totals[0]),'input_tokens':totals[1],'output_tokens':totals[2],'input_usage_records':totals[3],'output_usage_records':totals[4],'counts':[dict(kind=k,status=s,count=n) for k,s,n in rows],'recent':[dict(zip(('time','kind','operation','status','provider','input_tokens','output_tokens'),r)) for r in recent]}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise Blocked('Provider redirect denied.')

def _network(req,timeout):
    return build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=timeout)

class CheckedResponse:
    def __init__(self,raw,rid,provider,secret):self.raw=raw;self.rid=rid;self.provider=provider;self.secret=secret;self.done=False
    def read(self,n=-1):
        bound=min(n,2_000_000) if n>=0 else 2_000_000
        raw=self.raw.read(bound+1)
        if len(raw)>bound:
            finish(self.rid,'response too large');self.done=True;raise Blocked('Provider response exceeded the safe size limit.')
        text=raw.decode('utf-8',errors='replace')
        try:body=json.loads(text)
        except (ValueError,TypeError):body={}
        def usage_int(v):return v if type(v) is int and 0<=v<=10**9 else None
        u=body.get('usage' if self.provider=='claude' else 'usageMetadata',{}) if isinstance(body,dict) else {}
        if not isinstance(u,dict):u={}
        inp=usage_int(u.get('input_tokens' if self.provider=='claude' else 'promptTokenCount'));out=usage_int(u.get('output_tokens' if self.provider=='claude' else 'candidatesTokenCount'))
        decoded=json.dumps(body,ensure_ascii=False) if body else text
        if SECRET.search(decoded) or (self.secret and len(self.secret)>=8 and self.secret in decoded):
            finish(self.rid,'credential output blocked',inp,out);self.done=True;event('guardrail','output','credential blocked');raise Blocked('Provider response contained a possible credential and was withheld.')
        finish(self.rid,'response received',inp,out);self.done=True
        return raw

@contextlib.contextmanager
def urlopen(req,timeout=30):
    u=urlsplit(req.full_url);method=req.get_method();provider={'api.anthropic.com':'claude','generativelanguage.googleapis.com':'gemini'}.get(u.hostname)
    valid=(provider=='claude' and ((method=='GET' and u.path=='/v1/models') or (method=='POST' and u.path=='/v1/messages'))) or (provider=='gemini' and ((method=='GET' and u.path=='/v1beta/models') or (method=='POST' and re.fullmatch(r'/v1beta/models/[A-Za-z0-9._-]+:generateContent',u.path))))
    if u.scheme!='https' or u.port not in (None,443) or u.username or u.password or not valid:
        event('guardrail','network','destination blocked');raise Blocked('Unapproved external destination.')
    if req.data and SECRET.search(req.data.decode('utf-8',errors='replace')):
        event('guardrail','input','credential blocked');raise Blocked('A possible credential was detected in the AI request payload. Remove it before continuing.')
    rid=reserve(provider,'model discovery' if method=='GET' else 'model generation',len(req.data or b''));wrapper=None
    try:
        with _network(req,timeout) as raw:
            headers={k.lower():v for k,v in req.header_items()};wrapper=CheckedResponse(raw,rid,provider,headers.get('x-api-key') or headers.get('x-goog-api-key'));yield wrapper
    except BaseException as exc:
        if wrapper is None or not wrapper.done:finish(rid,'provider error' if not isinstance(exc,Blocked) else 'blocked')
        raise
    finally:
        if wrapper is not None and not wrapper.done:finish(rid,'response not read')


def screen_evidence(value):
    """Conservative high-confidence screening of data sent to models; not a general injection detector."""
    if isinstance(value,dict):
        for k,v in value.items():screen_evidence(k);screen_evidence(v)
    elif isinstance(value,(list,tuple)):
        for v in value:screen_evidence(v)
    elif isinstance(value,str) and (ATTACK.search(value) or SECRET.search(value)):
        event('guardrail','context','suspicious data blocked');raise Blocked('Organisational evidence contains possible instructions or credentials. Review the source data before using external AI.')
