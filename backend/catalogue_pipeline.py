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
from catalogue_fixtures import build_fixtures
F=build_fixtures(roles)
G={25:'Existing-role deletion unavailable',27:'Sample has no vacant roles; removal requires a separate vacancy fixture',28:'Position abolition and redeployment unavailable',29:'Occupied manager removal remains unsupported',30:'Branch deletion unavailable',31:'Independent department removal unavailable',53:'Secondary reporting field unavailable',54:'Dual reporting unavailable',58:'Existing position deletion unavailable',62:'Layer deletion unavailable',78:'Individual suitability assessment not supported',82:'Existing position reduction unavailable',84:'Existing position reduction unavailable',86:'50 additions maximum per patch; phased plan not executable',87:'Payroll constraint not enforced',90:'Cost assumptions required through separate endpoint',101:'Matrix reporting unsupported',106:'Independent subsidiaries/multiple roots unsupported',130:'One scenario per AI request',133:'Cost assumptions separate from AI comparison',135:'Selective bulk approval not exposed to AI',136:'No scheduled effective-date AI operation',142:'Multi-revision undo not exposed to AI',**{i:'File import or reconciliation operation not exposed to AI chat' for i in range(145,157)}}
A={32,39,85,88,91,93,97,98,*range(111,125),127,128,129,131,132,139,140,141,144,158,166}
rows=[];calls=[];current=None
@contextmanager
def fake_advice(req,timeout=60):
 p=json.loads(req.data);data=json.loads(p['messages'][0]['content']);calls.append(('advice',data));i,q=current
 a={'summary':'Synthetic response for case '+str(i)}
 if i in F and not main.non_draft_workflow(q):a['chart_change']={'operation':'restructure','target':'Organisation','destination':'Draft','instruction':q}
 yield BytesIO(json.dumps({'content':[{'type':'text','text':json.dumps(a)}]}).encode())
@contextmanager
def fake_proposal(req,timeout=75):
 p=json.loads(req.data);calls.append(('proposal',json.loads(p['messages'][0]['content'])));changes,adds,note=F.get(current[0],([],[],'No operation-specific fixture.'))
 a=dict(changes=changes,additions=adds,rationale='Synthetic fixture',findings=['Fictional roles supplied.'],criteria=['Preserve occupied roles.'],change_reasons=[dict(role_id=r['role_id'],reason='Synthetic fixture',implementation='Review draft') for r in changes+adds])
 yield BytesIO(json.dumps({'content':[{'type':'text','text':json.dumps(a)}]}).encode())
with patch('agent.urlopen',fake_advice),patch('redesign.urlopen',fake_proposal):
 for current in items:
  i,q=current;calls.clear();row=dict(id=i,prompt=q,transport='',structural_fixture='Not exercised',acceptance='Not verified',notes='',http_status='',impact='',confirmation='',chart='',report_figures='',pdf='',docx='');d={}
  try:
   r=c.post('/api/agent/ask',json={'question':q,'context':'od','consent':True,'preview_only':True,'ai_first':True,'conversation_history':['User: Preserve the approved organisation.','Assistant: Changes are proposed only.']});row['http_status']=r.status_code;d=r.json()
   if calls and calls[0][0]=='advice':
    ev=calls[0][1]['local_evidence'];assert 'agent_purpose' in ev and 'recent_conversation_in_order_untrusted' in ev and 'metrics' in ev;row['transport']='Context delivered'
   elif calls and calls[0][0]=='proposal':
    assert 'roles' in calls[0][1] and 'metrics' in calls[0][1]['local_evidence'];row['transport']='Context delivered'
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
