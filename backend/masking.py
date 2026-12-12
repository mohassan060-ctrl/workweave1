"""Request-local pseudonymisation. No mapping is persisted or sent to a provider.
Known direct identifiers are removed from prompts, configuration and selected evidence.
This is not a general-purpose anonymisation or data loss prevention engine.
"""
import re
from uuid import uuid4

FIELDS=('employee_name','first_name','last_name','employee_id','work_email','work_phone','date_of_birth','contract_end_date','probation_end_date')
EMAIL=re.compile(r'\b[A-Za-z0-9.!#$%&\'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')
PHONE=re.compile(r'(?<!\w)(?:\+\d{1,3}[ -]?)?(?:\(?\d{3,4}\)?[ -])\d{3,4}[ -]?\d{3,4}(?!\w)|(?<!\w)\+?\d{10,15}(?!\w)')
TOKEN=re.compile(r'WWPRIVATE_[0-9a-f]{12}_\d{5}')

def role_aliases(roles):
    ids={r['role_id'] for r in roles}; result={}; n=0
    for r in roles:
        n+=1
        while f'WW{n:05d}' in ids:n+=1
        result[r['role_id']]=f'WW{n:05d}'
    return result

class Mask:
    def __init__(self,roles=(),role_map=None):
        self.roles=role_map or {};self.reverse={v:k for k,v in self.roles.items()}; self.prefix='WWPRIVATE_'+uuid4().hex[:12]+'_';self.private={};self.lookup={};self.links={};self.kinds={}
        for r in roles:
            for k in FIELDS:
                v=str(r.get(k) or '').strip()
                if len(v)<3:continue
                key=v.casefold()
                if key not in self.lookup:
                    token=self.prefix+f'{len(self.private)+1:05d}';self.lookup[key]=token;self.private[token]=v;self.kinds[token]=k
                if k in ('employee_name','employee_id'):
                    self.links.setdefault(self.lookup[key],set()).add(self.roles.get(r['role_id'],r['role_id']))
        # Role references take precedence when position ID equals employee ID.
        self.role_lookup={k.casefold():v for k,v in self.roles.items() if k!=v}
        terms=sorted(set(self.lookup)|set(self.role_lookup),key=len,reverse=True)
        self.pattern=re.compile(r'(?<!\w)(?:'+'|'.join(re.escape(t) for t in terms)+r')(?!\w)',re.I) if terms else None
    def text(self,s,link=False):
        def replace(m):
            k=m.group().casefold()
            if k in self.role_lookup:return self.role_lookup[k]
            t=self.lookup[k]; refs=self.links.get(t,set())
            return t+(' (position '+next(iter(refs))+')' if link and len(refs)==1 else '')
        s=self.pattern.sub(replace,s) if self.pattern else s
        # Unknown contact details have no legitimate reconstruction mapping.
        s=EMAIL.sub('[redacted email]',s);return PHONE.sub('[redacted phone]',s)
    def mask(self,obj):
        if isinstance(obj,str):return self.text(obj)
        if isinstance(obj,list):return [self.mask(x) for x in obj]
        if isinstance(obj,tuple):return tuple(self.mask(x) for x in obj)
        if isinstance(obj,dict):return {self.text(k) if isinstance(k,str) else k:self.mask(v) for k,v in obj.items()}
        return obj
    def restore_text(self,s,private=False):
        # Restore only exact issued references, never infer identities or expose unknown contacts.
        s=TOKEN.sub(lambda m:self.private.get(m.group(),'[private reference]') if private and self.kinds.get(m.group()) in ('employee_name','first_name','last_name','employee_id') else '[private reference]',s)
        return re.sub(r'(?<!\w)WW\d{5}(?!\w)',lambda m:self.reverse.get(m.group(),'[unknown position reference]'),s)
    def restore(self,obj,private=False):
        if isinstance(obj,str):return self.restore_text(obj,private)
        if isinstance(obj,list):return [self.restore(x,private) for x in obj]
        if isinstance(obj,dict):return {k:self.restore(v,private) for k,v in obj.items()}
        return obj
