"""Server-side connector registry with optional authenticated encrypted persistence. Keys never returned."""
import os, re, json, base64, tempfile, hashlib
from pathlib import Path
from urllib.request import Request
from governance import urlopen, Blocked
from urllib.error import HTTPError, URLError
from threading import RLock
from pydantic import BaseModel, Field, SecretStr, field_validator
from typing import Literal
from uuid import uuid4
from ai_query import configuration
lock=RLock()
verified=False

def clean_api_key(raw):
    # Only strip copy/paste artefacts, never guess or complete a missing secret.
    s=raw.strip().strip('\ufeff\u200b\u200c\u200d\u2060').strip()
    s=re.sub(r'^Bearer\s+', '', s, flags=re.I).strip()
    if len(s)>=2 and (s[0],s[-1]) in ((chr(34),chr(34)),(chr(39),chr(39)),('“','”'),('‘','’')):
        s=s[1:-1].strip()
    s=re.sub(r'[\ufeff\u200b\u200c\u200d\u2060]', '', s)
    # Known key prefixes permit removal of line-wrap/spacing artefacts.
    # Unknown token formats retain the original internal characters.
    compact=re.sub(r'\s+', '', s)
    if compact.startswith(('sk-ant-', 'AIza')):
        s=compact
    if len(s)<8: raise ValueError('API key is empty or too short. Copy the full secret key from the provider console.')
    if len(s)>2048: raise ValueError('API key is too long. Paste only the secret key, not a code snippet.')
    if not s.isascii() or any(c.isspace() or ord(c)<33 or ord(c)>126 for c in s) or '...' in s or not re.fullmatch(r'[A-Za-z0-9._~+/=-]+',s):
        raise ValueError('API key contains unexpected characters or spaces. Copy the full raw key, not a masked preview or code snippet.')
    return s

class Connector(BaseModel):
    provider:Literal['claude','gemini']
    model:str=Field(min_length=1,max_length=100,pattern=r'^[A-Za-z0-9._-]+$')
    key:SecretStr
    consent:bool=False
    @field_validator('key')
    @classmethod
    def validate_key(cls,v):
        return SecretStr(clean_api_key(v.get_secret_value()))

def storage_status():
    return 'encrypted server vault (requires retained disk)' if _vault else 'process memory; environment-managed keys survive deployment' if _environment else 'process memory only'

def status():
    with lock: return {**configuration(),'verified':verified and configuration()['enabled'],'storage':storage_status(),'storage_warning':_vault_warning}


def connect(c):
    global verified,active_id
    with lock:
        active_id=uuid4().hex
        registry[active_id]={'label':c.provider.title(),'provider':c.provider,'model':c.model,'key':c.key.get_secret_value(),'verified':False,'error':None}
        os.environ.update(WW_AI_PROVIDER=c.provider,WW_AI_MODEL=c.model,WW_AI_KEY=c.key.get_secret_value()); verified=False
        _persist()
    return status()

def disconnect():
    global verified,active_id
    with lock:
        active_id=None
        for k in ('WW_AI_PROVIDER','WW_AI_MODEL','WW_AI_KEY'): os.environ.pop(k,None)
        verified=False
        _persist()
    return status()

def completion_test(p,m,key):
    if p=='claude':
        url='https://api.anthropic.com/v1/messages'; headers={'x-api-key':key,'anthropic-version':'2023-06-01'}; body={'model':m,'max_tokens':64,'messages':[{'role':'user','content':'Reply OK.'}]}
    else:
        url=f'https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent'; headers={'x-goog-api-key':key}; body={'contents':[{'parts':[{'text':'Reply OK.'}]}],'generationConfig':{'maxOutputTokens':256}}
    try:
        with urlopen(Request(url,data=json.dumps(body).encode(),headers={**headers,'Content-Type':'application/json'},method='POST'),timeout=30) as response: raw=json.loads(response.read(1000000))
        if p=='claude': parts=raw.get('content',[])
        else: parts=[part for c in raw.get('candidates',[]) for part in c.get('content',{}).get('parts',[])]
        if not any(isinstance(x.get('text'),str) and x['text'].strip() and not x.get('thought') for x in parts): raise ValueError('Provider returned no visible text. Select a compatible text model.')
    except HTTPError as e:
        explanations={400:'Request or billing configuration rejected',401:'Authentication failed',403:'Permission denied',404:'Model not found or unavailable',429:'Rate limit, quota or credits exhausted'}
        raise ValueError(f'HTTP {e.code}: {explanations.get(e.code,"Provider error")}. Check provider console. No automatic retry.') from None
    except (URLError,TimeoutError,OSError): raise ValueError('Provider unreachable. No automatic retry.') from None
    except (TypeError,KeyError,AttributeError,json.JSONDecodeError): raise ValueError('Unexpected provider response.') from None

def test():
    global verified
    with lock:
        cfg=configuration(); verified=False
        if not cfg['enabled']: raise ValueError('Connect a provider first.')
        completion_test(cfg['provider'],cfg['model'],os.environ['WW_AI_KEY'])
        verified=True
        if active_id in registry:registry[active_id].update(verified=True,error=None)
        _persist()
        return status()

# Multiple named connections. Exactly one can be active.
registry={}
active_id=None
_vault=None
_cipher=None
_vault_warning=''
_environment=False

def configure_storage(path=None,secret=None):
    """Initialise once at application startup. Derive a separate encryption key from a strong server secret."""
    global _vault,_cipher,_vault_warning,_environment,active_id,verified
    with lock:
        initial=configuration()
        env_record={'label':'Render environment connector','provider':initial['provider'],'model':initial['model'],'key':os.environ.get('WW_AI_KEY',''),'verified':False,'error':None} if initial['enabled'] else None
        _environment=bool(env_record)
        if path and secret and len(secret)>=32:
            from cryptography.fernet import Fernet
            from cryptography.hazmat.primitives import hashes
            from cryptography.hazmat.primitives.kdf.hkdf import HKDF
            _cipher=Fernet(base64.urlsafe_b64encode(HKDF(algorithm=hashes.SHA256(),length=32,salt=b'WorkWeave connector vault v1',info=b'connector encryption').derive(secret.encode())))
            _vault=Path(path)
            if _vault.exists():
                try:
                    saved=json.loads(_cipher.decrypt(_vault.read_bytes()))
                    rows=saved['connections'];selected=saved.get('active_id')
                    if not isinstance(rows,dict) or len(rows)>20:raise ValueError('Invalid vault')
                    restored={}
                    for i,r in rows.items():
                        if i=='environment':continue
                        v=SavedConnector.model_validate({k:r[k] for k in ('provider','model','key','label')})
                        restored[i]={'label':v.label,'provider':v.provider,'model':v.model,'key':v.key.get_secret_value(),'verified':bool(r.get('verified')),'error':None}
                    registry.clear();registry.update(restored)
                    if env_record:registry['environment']=env_record
                    active_id=selected if selected in registry else None
                    for k in ('WW_AI_PROVIDER','WW_AI_MODEL','WW_AI_KEY'):os.environ.pop(k,None)
                    if active_id:
                        r=registry[active_id];os.environ.update(WW_AI_PROVIDER=r['provider'],WW_AI_MODEL=r['model'],WW_AI_KEY=r['key']);verified=r['verified']
                    else:verified=False
                    # Render environment credentials are authoritative if explicitly configured; an offline vault choice is respected while the vault remains.
                    if env_record:registry['environment']=env_record
                    if active_id=='environment' and env_record:
                        os.environ.update(WW_AI_PROVIDER=env_record['provider'],WW_AI_MODEL=env_record['model'],WW_AI_KEY=env_record['key']);verified=False
                    return
                except Exception:
                    _vault_warning='Encrypted connector vault could not be restored. Check the server secret and retained storage; the previous vault has not been overwritten.'
                    _vault=None;_cipher=None
        if env_record:
            registry['environment']=env_record;active_id='environment';verified=False

def _persist():
    global _vault_warning
    if not _vault or not _cipher:return
    path=None
    try:
        _vault.parent.mkdir(parents=True,exist_ok=True)
        fd,path=tempfile.mkstemp(prefix='.ww-connector-',dir=_vault.parent)
        with os.fdopen(fd,'wb') as f:
            f.write(_cipher.encrypt(json.dumps({'connections':{i:r for i,r in registry.items() if i!='environment'},'active_id':active_id},ensure_ascii=False).encode()));f.flush();os.fsync(f.fileno())
        os.replace(path,_vault);_vault_warning=''
    except OSError:
        _vault_warning='Connector is available in this process, but encrypted storage could not be saved.'
    finally:
        if path and os.path.exists(path):os.unlink(path)

class SavedConnector(Connector):
    model:str=Field(default='',max_length=100,pattern=r'^[A-Za-z0-9._-]*$')
    label:str=Field(default='',max_length=80)
    @field_validator('label')
    @classmethod
    def clean_label(cls,v):
        return v.strip()

class ModelSelection(BaseModel):
    model:str=Field(min_length=1,max_length=100,pattern=r'^[A-Za-z0-9._-]+$')

def list_saved():
    with lock:
        return {'active_id':active_id,'storage':storage_status(),'storage_warning':_vault_warning,'connections':[{'id':i,'label':r['label'],'provider':r['provider'],'model':r['model'],'verified':r['verified'],'active':i==active_id,'error':r['error']} for i,r in registry.items()]}

def add_saved(c):
    with lock:
        if len(registry)>=20: raise ValueError('Maximum 20 connections per session.')
        i=uuid4().hex; registry[i]={'label':c.label or ('Claude' if c.provider=='claude' else 'Gemini'),'provider':c.provider,'model':c.model,'key':c.key.get_secret_value(),'verified':False,'error':None}
        _persist()
        return list_saved()

def get_saved(i):
    if i not in registry: raise ValueError('Connection not found.')
    return registry[i]

def test_saved(i):
    global active_id,verified
    with lock:
        r=get_saved(i)
        if not r['model']: raise ValueError('Select a model before testing this connector.')
        r['verified']=False;r['error']=None
        try: completion_test(r['provider'],r['model'],r['key'])
        except ValueError as e:
            r['error']=str(e)
            if active_id==i:verified=False
            _persist()
            raise
        r['verified']=True
        if active_id==i:verified=True
        _persist()
        return list_saved()

def activate(i):
    global active_id,verified
    with lock:
        r=get_saved(i)
        if not r['verified']: raise ValueError('Test this connection successfully before activating it.')
        os.environ.update(WW_AI_PROVIDER=r['provider'],WW_AI_MODEL=r['model'],WW_AI_KEY=r['key']); active_id=i;verified=True
        _persist()
        return list_saved()

def deactivate():
    global active_id
    with lock:
        disconnect();active_id=None
        return list_saved()

def remove_saved(i):
    with lock:
        get_saved(i)
        if active_id==i: deactivate()
        del registry[i]
        _persist()
        return list_saved()

def discover_models(provider,key):
    if provider=='claude': url='https://api.anthropic.com/v1/models?limit=100'; headers={'x-api-key':key,'anthropic-version':'2023-06-01'}
    else: url='https://generativelanguage.googleapis.com/v1beta/models?pageSize=100';headers={'x-goog-api-key':key}
    try:
        with urlopen(Request(url,headers=headers,method='GET'),timeout=30) as response: raw=json.loads(response.read(2_000_000))
        if provider=='claude': models=[x['id'] for x in raw.get('data',[])]
        else: models=[x['name'].removeprefix('models/') for x in raw.get('models',[]) if 'generateContent' in x.get('supportedGenerationMethods',[])]
        return {'models':[m for m in models if re.fullmatch(r'[A-Za-z0-9._-]{1,100}',m)],'more':bool(raw.get('has_more') or raw.get('nextPageToken'))}
    except HTTPError as e:
        detail={400:'Provider rejected the request; check key and project configuration',401:'Authentication failed; check that the full key is valid and active',403:'Permission denied; check provider project or key restrictions',429:'Rate limit or quota reached'}.get(e.code,'Provider error')
        raise ValueError(f'Model discovery HTTP {e.code}: {detail}.') from None
    except (URLError,TimeoutError,OSError,TypeError,KeyError,AttributeError,json.JSONDecodeError): raise ValueError('Could not retrieve models. Enter the model manually.') from None


def saved_models(i):
    with lock:
        r=get_saved(i); provider,key=r['provider'],r['key']
    return discover_models(provider,key)

def select_model(i,model):
    with lock:
        r=get_saved(i)
        if active_id==i: deactivate()
        r.update(model=model,verified=False,error=None)
        _persist()
        return list_saved()
