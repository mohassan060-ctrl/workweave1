'''Usage: python catalogue_pipeline.py BACKEND CATALOGUE.md OUTPUT.csv. Simulated provider only.'''
import sys,os,re,csv,json,tempfile
from pathlib import Path
from contextlib import contextmanager
from io import BytesIO
from unittest.mock import patch
from collections import Counter
from docx import Document
import subprocess
backend,cat,out=sys.argv[1:4];sys.path.insert(0,backend)
tmp=tempfile.TemporaryDirectory();os.environ.update(WW_DB_PATH=tmp.name+'/test.db',WW_AI_PROVIDER='claude',WW_AI_MODEL='test-model',WW_AI_KEY='fictional-test-key')
import main,agent,redesign
from fastapi.testclient import TestClient
c=TestClient(main.app,base_url='http://127.0.0.1:8000');assert c.post('/api/hr-sample?confirm=true').status_code==200
roles=main.get_data()[0];base=c.get('/api/workspace').json()['workspace_hash'];idx={r['role_id']:r for r in roles}
items=[(int(i),q) for i,q in re.findall(r'^\|\s*(\d+)\s*\|\s*(.*?)\s*\|\s*$',Path(cat).read_text(),re.M)];assert [i for i,q in items]==list(range(1,167))
def new(id,title,dep,parent='R001',sub=''):return dict(role_id=id,job_title=title,department=dep,reports_to=parent,sub_department=sub)
def ch(id,**kw):return dict(role_id=id,**kw)
def dep(old,n):return [ch(r['role_id'],department=n) for r in roles if r['department']==old]
def unit(d,s,n):
 ids={r['role_id'] for r in roles if r['department']==d and r['sub_department']==s}
 return [ch(r['role_id'],department=n,**({'reports_to':'R001'} if r['reports_to'] not in ids else {})) for r in roles if r['role_id'] in ids]
F={}
def f(i,changes=(),adds=(),note=''):F[i]=(list(changes),list(adds),note)
f(1,adds=[new('DT','Head of Digital Transformation','Digital Transformation')],note='Role-backed department; head assumed.')
f(3,adds=[new('COMP','Head of Compliance','Compliance')],note='Peer of Finance; role-backed department.')
f(4,adds=[new('RD','Head of Research and Development','Research and Development')],note='Division represented as department label.')
f(5,adds=[new('BE','Head of Business Excellence','Business Excellence')],note='Vacant role proxy; empty entity unavailable.')
f(7,adds=[new('RISK','Head of Risk Management','Risk Management')]);f(9,adds=[new('HR_'+str(j),'Unit Head','Human Resources','R017',s) for j,s in enumerate(['Talent Acquisition','Learning and Development','HR Operations'])],note='Vacant unit heads used as proxy.')
f(10,[ch(r['role_id'],sub_department='Corporate Communications') for r in roles if r['department']=='Marketing' and r['sub_department']=='Communications'],note='Reuses existing unit; not a new parallel unit.')
f(12,adds=[new('FIN_'+str(j),'Unit Head','Finance','R002',s) for j,s in enumerate(['Treasury','Taxation','Financial Planning','Accounts'])],note='Existing Financial Planning label reused; role proxy.')
f(17,adds=[new('SMCC','Senior Manager Corporate Communications','Marketing','R027','Communications')]);f(18,adds=[new('DS','Deputy Head','Sales','R045')]);f(20,adds=[new('EA','Executive Assistant','Executive Office')]);f(22,adds=[new('CTO','Chief Technology Officer','Executive Office')]);f(33,dep('Marketing','Marketing and Communications'),note='Communications already a Marketing subunit; relabelling only.')
f(41,unit('Marketing','Brand Management','Brand Management')+unit('Marketing','Communications','Corporate Communications'),note='Head of Marketing and Digital Marketing retained; incomplete allocation.')
f(42,unit('Finance','Accounting','Financial Operations')+unit('Finance','Financial Planning','Financial Strategy'),note='Head of Finance retained; partial split.')
f(44,sum([unit('Sales',s,d) for s,d in [('Enterprise Sales','Islamic Business'),('SME Sales','Digital Business'),('Channel Sales','Conventional Business')]],[]),note='Illustrative allocation; suitability unverified.')
f(59,[ch(r['role_id'],reports_to='DIR') for r in roles if r['reports_to']=='R001'],[new('DIR','Director','Executive Office')]);f(60,[ch(r['role_id'],reports_to='SUP_'+r['reports_to']) for r in roles if r['reports_to'] in ('R071','R072','R073')],[new('SUP_'+r,'Supervisor','Operations',r,idx[r]['sub_department']) for r in ('R071','R072','R073')]);f(61,[ch(r['role_id'],reports_to='R045') for r in roles if r['department']=='Sales' and r['reports_to'] in ('R046','R047','R048')],note='Three levels including CEO; increases span.')
f(65,dep('Human Resources','People and Culture'));f(70,unit('Marketing','Communications','Corporate Communications'),note='Standalone department not distinct division type.');f(74,[ch('R003',sub_department='Financial Planning')],note='Assumes Accounting manager.');f(77,[ch('R029',reports_to='R001')],note='Example reporting adjustment.');f(80,adds=[new('NEW','Proposed Role','Sales','R045')],note='Vacancy invariant only.');f(81,[ch('R029',reports_to='R001')],note='Headcount invariant only.');f(83,adds=[new('SALES_'+str(j),'Sales Officer','Sales','R045') for j in range(5)]);f(89,[ch(r['role_id'],department='Sales',sub_department='Enterprise Sales',reports_to='R046') for r in roles if r['department'] in ('Finance','Human Resources') and 'Specialist' in r['job_title']][:15],note='Role transfers; skills suitability not tested.');f(94,[ch('R098',reports_to='R073'),ch('R099',reports_to='R073')],note='Example redistribution, not optimality proof.');f(96,[ch('R098',reports_to='R073')],note='No new roles; not optimisation proof.');f(103,sum([unit('Sales',s,d) for s,d in [('Enterprise Sales','Enterprise'),('SME Sales','SME'),('Channel Sales','Retail')]],[]),note='Illustrative mapping.');f(105,[ch(r,reports_to='SS') for r in ['R002','R017','R100','R124']],[new('SS','Head of Shared Services','Shared Services')],note='Selected support functions only.');f(109,[ch('R029',reports_to='R001')],note='One branch shortened.');f(125,[ch('R029',reports_to='R001')]);f(126,[ch('R029',reports_to='R001')]);f(161,adds=[new('AI_HEAD','Head of AI Enablement','AI Enablement')],note='Illustrative strategic option only.');f(162,adds=[new('RISK_HEAD','Head of Risk Governance','Risk Governance')],note='Illustrative strategic option only.')
f(19,adds=[new('ANA_'+str(j),'Analyst','Finance','R003') for j in range(2)],note='Assumes Accounting manager as Finance Manager.')
f(21,adds=[new('COMP_M','Manager','Compliance'),*[new('COMP_'+str(j),'Officer','Compliance','COMP_M') for j in range(4)]],note='Compliance absent from sample; creates role-backed department.')
f(53,[ch('R018',secondary_reports_to='R001')],note='Functional link tested; regional HR managers absent from sample.')
f(54,[ch('R029',secondary_reports_to='R001')],note='Functional CEO link; existing Communications Manager title used.')
f(86,adds=[new('EXP_'+str(j),'Expansion Officer','Expansion') for j in range(100)],note='100-slot capacity only; phased plan not implemented.')
f(101,[ch('R029',secondary_reports_to='R001')],note='Single secondary line, not full matrix transformation.')
G={25:'Existing-role deletion unavailable',27:'Sample has no vacant roles; removal requires a separate vacancy fixture',28:'Position abolition and redeployment unavailable',29:'Occupied manager removal remains unsupported',30:'Branch deletion unavailable',31:'Independent department removal unavailable',53:'Secondary reporting field unavailable',54:'Dual reporting unavailable',58:'Existing position deletion unavailable',62:'Layer deletion unavailable',78:'Individual suitability assessment not supported',82:'Existing position reduction unavailable',84:'Existing position reduction unavailable',86:'50 additions maximum per patch; phased plan not executable',87:'Payroll constraint not enforced',90:'Cost assumptions required through separate endpoint',101:'Matrix reporting unsupported',106:'Independent subsidiaries/multiple roots unsupported',130:'One scenario per AI request',133:'Cost assumptions separate from AI comparison',135:'Selective bulk approval not exposed to AI',136:'No scheduled effective-date AI operation',142:'Multi-revision undo not exposed to AI',**{i:'File import or reconciliation operation not exposed to AI chat' for i in range(145,157)}}
A={32,39,85,88,91,93,97,98,*range(111,125),127,128,129,131,132,139,140,141,144,158,166}
rows=[];calls=[];current=None
@contextmanager
def fake_advice(req,timeout=60):
 p=json.loads(req.data);data=json.loads(p['messages'][0]['content']);calls.append(('advice',data));i,q=current
 a={'summary':'Synthetic response for case '+str(i)}
 if i in F:a['chart_change']={'operation':'restructure','target':'Organisation','destination':'Draft','instruction':q}
 yield BytesIO(json.dumps({'content':[{'type':'text','text':json.dumps(a)}]}).encode())
@contextmanager
def fake_proposal(req,timeout=75):
 p=json.loads(req.data);calls.append(('proposal',json.loads(p['messages'][0]['content'])));changes,adds,note=F[current[0]]
 a=dict(changes=changes,additions=adds,rationale='Synthetic fixture',findings=['Fictional roles supplied.'],criteria=['Preserve occupied roles.'],change_reasons=[dict(role_id=r['role_id'],reason='Synthetic fixture',implementation='Review draft') for r in changes+adds])
 yield BytesIO(json.dumps({'content':[{'type':'text','text':json.dumps(a)}]}).encode())
with patch('agent.urlopen',fake_advice),patch('redesign.urlopen',fake_proposal):
 for current in items:
  i,q=current;calls.clear();row=dict(id=i,prompt=q,transport='',structural_fixture='Not exercised',acceptance='Not verified',notes='',http_status='',impact='',confirmation='',chart='',report_figures='',pdf='',docx='');d={}
  try:
   r=c.post('/api/agent/ask',json={'question':q,'context':'od','consent':True,'preview_only':True,'ai_first':True,'conversation_history':['User: Preserve the approved organisation.','Assistant: Changes are proposed only.']});row['http_status']=r.status_code;d=r.json()
   if calls and calls[0][0]=='advice':
    ev=calls[0][1]['local_evidence'];assert 'agent_purpose' in ev and 'recent_conversation_in_order_untrusted' in ev and 'metrics' in ev;row['transport']='Context delivered'
   else:row['transport']='Not delivered'
   if i in F:
    changes,adds,note=F[i];row['notes']=note;assert r.status_code==200,str(d)[:250];assert d.get('pending_id'),str(d)[:250]
    p=c.get('/api/od/pending/'+d['pending_id']);assert p.status_code==200;expected=redesign.apply_patch(roles,redesign.Proposal(rationale='Expected fixture',changes=changes,additions=adds));got={x['role_id']:x for x in p.json()['proposed_roles']};assert set(got)=={x['role_id'] for x in expected}
    for x in expected:
     for k in redesign.FIELDS:assert got[x['role_id']].get(k,'')==x.get(k,''),(x['role_id'],k)
    assert not c.get('/api/scenarios').json()
    row['structural_fixture']='Passed: expected patch and preview'
    assert p.json()['verified_impact']==d['verified_impact']
    vi=d['verified_impact'];assert vi['metrics']['positions']['after']==len(expected);assert vi['added_positions']==len(set(got)-set(idx));assert vi['removed_positions']==len(set(idx)-set(got));row['impact']='Passed'
    saved=c.post('/api/od/pending/'+d['pending_id'],json={'confirm':True});assert saved.status_code==200,saved.text[:250];saved=saved.json();assert saved['verified_impact']==vi;assert saved['scenario_fingerprint']==d['scenario_fingerprint'];row['confirmation']='Passed'
    check=subprocess.run(['node',str(Path(backend)/'catalogue_chart_check.js')],input=json.dumps(d),text=True,capture_output=True,timeout=15);assert check.returncode==0,check.stderr[-500:];row['chart']='Passed: original, proposed and focused SVG nodes'
    report=c.post('/api/executive-drafts',json={'module':'od','scenario_id':saved['id'],'scenario_revision':saved['revision']});assert report.status_code==200,report.text[:250];report=report.json();assert len(report['figures'])>=2;row['report_figures']=len(report['figures'])
    edit={'title':report['title'],'text':report['text']};url='/api/executive-drafts/'+report['id']
    pdf=c.post(url+'/export/pdf',json=edit);assert pdf.status_code==200,pdf.text[:250];assert pdf.content.startswith(b'%PDF');row['pdf']='Passed'
    doc=c.post(url+'/export/docx',json=edit);assert doc.status_code==200,doc.text[:250];assert len(Document(BytesIO(doc.content)).inline_shapes)>=2;row['docx']='Passed'
    row['acceptance']='Partial pipeline fixture' if note else 'Pipeline fixture passed'
    with main.connect() as db:db.execute('DELETE FROM scenarios')
   elif i in G:row['acceptance']='Known gap or untested';row['notes']=G[i]
   elif i in A:row['acceptance']='Advisory transport only';row['notes']='Synthetic response, accuracy not evaluated.'
   else:row['acceptance']='Needs operation fixture';row['notes']='Synthetic neutral response; specific operation not tested.'
   if r.status_code!=200 or row['transport']!='Context delivered':row['notes']+=' | '+str(d.get('detail',d.get('answer','')))[:250]
   assert c.get('/api/workspace').json()['workspace_hash']==base
  except Exception as e:
   row['structural_fixture']='Failed' if i in F else row['structural_fixture'];row['acceptance']='Test failure';row['notes']+=' | '+repr(e)[:400]
   if d.get('pending_id'):c.post('/api/od/pending/'+d['pending_id'],json={'confirm':False})
   with main.connect() as db:db.execute('DELETE FROM scenarios')
  rows.append(row)
with open(out,'w',newline='',encoding='utf-8-sig') as fp:
 w=csv.DictWriter(fp,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print('Acceptance:',Counter(x['acceptance'] for x in rows));print('Transport:',Counter(x['transport'] for x in rows));print('Structural:',Counter(x['structural_fixture'] for x in rows));print('Baseline unchanged:',c.get('/api/workspace').json()['workspace_hash']==base)
