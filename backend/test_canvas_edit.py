import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main
from redesign import Proposal

class CanvasEditTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample').raise_for_status();self.env=patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'});self.env.start()
 def tearDown(self):self.env.stop();main.DB=self.old;self.tmp.cleanup()
 def add(self,**kw):
  r=self.c.post('/api/od/canvas-edit',json={'kind':'department','name':'Comms','manager_id':'R001','confirm':True,**kw});self.assertEqual(r.status_code,200,r.text);return r.json()
 def test_canvas_creation_and_context(self):
  base=self.c.get('/api/workspace').json()['workspace_hash'];s=self.add();self.assertEqual(s['proposed']['metrics']['positions'],141);self.assertEqual(s['revision'],1);self.assertEqual(s['setup']['status'],'pending');r=next(x for x in s['proposed_roles'] if x['department']=='Comms');self.assertEqual(r['status'],'vacant');self.assertEqual(r['reports_to'],'R001');self.assertEqual(r['job_title'],'Head of Comms')
  t=self.add(scenario_id=s['id'],revision=s['revision'],kind='subdepartment',name='Media',manager_id=r['role_id']);lead=next(x for x in t['proposed_roles'] if x.get('sub_department')=='Media');self.assertEqual(lead['department'],'Comms');self.assertEqual(t['revision'],2)
  u=self.add(scenario_id=t['id'],revision=t['revision'],kind='position',name='Media Officer',manager_id=lead['role_id'],department='Comms',sub_department='Media');self.assertEqual(u['proposed']['metrics']['positions'],143);self.assertEqual(u['proposed']['metrics']['headcount'],140);self.assertEqual(self.c.get('/api/workspace').json()['workspace_hash'],base)
  with patch('agent.request_advice',return_value={'summary':'Review the proposed roles.'}) as mock:
   response=self.c.post('/api/agent/ask',json={'question':'What are the risks of this proposed department?','context':'od','scenario_id':u['id'],'scenario_revision':u['revision'],'consent':True});self.assertEqual(response.status_code,200,response.text);self.assertIn('Comms',str(mock.call_args.args[2]['draft_changes']));self.assertIn('Media Officer',str(mock.call_args.args[2]['draft_changes']))
  with patch('main.agent_proposal',return_value=Proposal(rationale='Explore the revised chart.')) as mock:
   response=self.c.post('/api/scenarios/'+u['id']+'/revise',json={'question':'Rename the Media department','revision':u['revision'],'consent':True,'preview_only':True});self.assertEqual(response.status_code,200,response.text);self.assertTrue(any(x['job_title']=='Media Officer' for x in mock.call_args.args[1]))
  undo=self.c.post('/api/scenarios/'+u['id']+'/operate',json={'operation':'undo','revision':u['revision']}).json();self.assertEqual(undo['proposed']['metrics']['positions'],142)
 def test_edit_validation(self):
  s=self.add();rid=next(r['role_id'] for r in s['proposed_roles'] if r['department']=='Comms');t=self.add(scenario_id=s['id'],revision=s['revision'],kind='edit',role_id=rid,name='Head of Corporate Communications',department='Comms',manager_id='R001');self.assertEqual(t['proposed']['metrics']['positions'],141);self.assertEqual(next(r['job_title'] for r in t['proposed_roles'] if r['role_id']==rid),'Head of Corporate Communications')
  for extra,status in [({'revision':s['revision']},409),({'kind':'department','name':'Comms'},422),({'kind':'edit','name':'Cycle','department':'Comms','role_id':rid,'manager_id':rid},422),({'confirm':False},403)]:
   r=self.c.post('/api/od/canvas-edit',json={'scenario_id':t['id'],'revision':t['revision'],'kind':'department','name':'Other','manager_id':'R001','confirm':True,**extra});self.assertEqual(r.status_code,status,r.text)
  self.assertEqual(self.c.get('/api/scenarios/'+t['id']).json()['proposed_roles'],t['proposed_roles'])
 def test_retention_context_persist_and_report(self):
  with patch('agent.request_advice',return_value={'summary':'Sales needs review.','findings':['Retention below target.'],'recommendations':['Review exit records.'],'limitations':['No causal evidence.']}) as mock:
   a=self.c.post('/api/agent/ask',json={'question':'What should I do about low retention in Sales?','context':'retention','consent':True}).json();self.assertEqual(a['retrieval_scope'],['Sales','']);self.assertTrue(a['review_workspace_revision'])
   ctx={'threshold':85,'department':'Sales','workspace_revision':a['review_workspace_revision'],'analysis':{k:a[k] for k in ('summary','findings','recommendations','limitations')}}
   conv=self.c.post('/api/conversations',json={'module':'retention'}).json();url='/api/conversations/'+conv['id'];r=self.c.post(url+'/turns',json={'revision':conv['revision'],'turn':{'question':'What should I do about low retention in Sales?','answer':a['summary'],'scope':'retention','provider':'claude','retention_context':ctx}});self.assertEqual(r.status_code,200,r.text);conv=r.json();saved=self.c.get(url).json()['turns'][0]['retention_context'];self.assertEqual(saved['department'],'Sales');rev=self.c.post('/api/retention/reviews',json=saved);self.assertEqual(rev.status_code,200,rev.text);rid=rev.json()['id'];self.assertEqual(rev.json()['snapshot']['scope'],['Sales','']);self.assertEqual(rev.json()['actions'][0]['status'],'Draft');self.assertEqual(mock.call_count,1)
   for fmt in ('pdf','docx'):self.assertEqual(self.c.get('/api/retention/reviews/'+rid+'/export/'+fmt).status_code,200)
 def test_saved_chat_report_including_legacy_turn(self):
  import json
  conv=self.c.post('/api/conversations',json={'module':'retention'}).json();url='/api/conversations/'+conv['id'];f=json.dumps(['retention','','','','','','',3,10,85]);t={'question':'What should I do about low retention in Sales?','answer':'Sales needs review. Examine exit feedback.','scope':'retention','provider':'claude','focus_key':f};r=self.c.post(url+'/turns',json={'revision':conv['revision'],'turn':t});self.assertEqual(r.status_code,200,r.text);conv=r.json()
  with patch('agent.request_advice') as mock:
   r=self.c.post(url+'/retention-report',json={'revision':conv['revision'],'turn_index':0});self.assertEqual(r.status_code,200,r.text);p=r.json();self.assertEqual(p['review']['snapshot']['scope'],['Sales','']);self.assertEqual(p['review']['analysis']['summary'],t['answer']);self.assertEqual(p['review']['actions'],[]);self.assertIn(p['review']['id'],p['conversation']['review_ids']);mock.assert_not_called()
