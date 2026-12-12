import json, tempfile,unittest,os
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main,agent,connectors
from ai_query import Plan
from redesign import Proposal,Change
class AgentTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'agent.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample')
 def tearDown(self):
  main.DB=self.old;self.tmp.cleanup()
 def test_prompt_governs_query(self):
  self.assertEqual(self.c.put('/api/agent',json={'prompt':'Prioritise accountability.','allow_uploaded':False}).status_code,200)
  with patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'}),patch('ai_query.urlopen') as m:
   m.return_value.__enter__.return_value.read.return_value=b'{"content":[{"type":"text","text":"{\\"operation\\":\\"headcount\\",\\"departments\\":[\\"Marketing\\"]}"}]}'
   r=self.c.post('/api/ai/ask',json={'question':'Determine the staffing count for the marketing function','consent':True});self.assertEqual(r.status_code,200,r.text);sys=json.loads(m.call_args.args[0].data)['system'];self.assertIn('Prioritise accountability.',sys);self.assertIn(agent.GUARDS,sys)
 def test_editable_guardrails_and_context(self):
  q={'prompt':'Use concise guidance.','custom_guardrails':'Require a change consultation plan.','business_context':'Expand regional capacity.','allow_uploaded':False}
  r=self.c.put('/api/agent',json=q);self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(self.c.get('/api/agent').json()['custom_guardrails'],q['custom_guardrails'])
  with patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'}),patch('ai_query.urlopen') as m:
   response={'content':[{'type':'text','text':json.dumps({'operation':'headcount','departments':['Marketing']})}]}
   m.return_value.__enter__.return_value.read.return_value=json.dumps(response).encode()
   r=self.c.post('/api/ai/ask',json={'question':'Determine the staffing count for the marketing function','consent':True});self.assertEqual(r.status_code,200,r.text)
   sys=json.loads(m.call_args.args[0].data)['system']
   for value in (agent.GUARDS,q['prompt'],q['custom_guardrails'],q['business_context']):self.assertIn(value,sys)
  with agent.policy(main.agent_config()):
   for task in ('redesign','retention advice','data update'):
    text=agent.system_prompt(task);self.assertIn(q['custom_guardrails'],text);self.assertIn(agent.GUARDS,text)
 def test_general_without_data_and_consent(self):
  with main.connect() as c:c.execute('DELETE FROM workspace')
  with patch('agent.request_advice',return_value={'summary':'Conceptual guidance','findings':[],'recommendations':[],'limitations':[]}) as m:
   self.assertEqual(self.c.post('/api/ai/advice',json={'question':'What is job architecture?'}).status_code,403);m.assert_not_called()
   r=self.c.post('/api/ai/advice',json={'question':'What is job architecture?','consent':True});self.assertEqual(r.status_code,200,r.text);self.assertEqual(m.call_args.args[2],{})
 def test_manual_preview_confirmation_and_stale(self):
  p={'edits':[{'role_id':'R002','fields':{'job_title':'Updated CFO'}}]};a=self.c.post('/api/data/manual-preview',json=p).json();b=self.c.post('/api/data/manual-preview',json=p).json();self.assertTrue(a['changes']);self.assertEqual(self.c.post('/api/data/drafts/'+a['id']+'/apply',json={}).status_code,403)
  self.assertEqual(self.c.post('/api/data/drafts/'+a['id']+'/apply',json={'confirm':True}).status_code,200);self.assertEqual(self.c.post('/api/data/drafts/'+b['id']+'/apply',json={'confirm':True}).status_code,409)
  self.assertEqual(next(r for r in self.c.get('/api/workspace').json()['structure']['roles'] if r['role_id']=='R002')['job_title'],'Updated CFO')
 def test_invalid_manual(self):
  self.assertEqual(self.c.post('/api/data/manual-preview',json={'edits':[{'role_id':'R002','fields':{'reports_to':'R002'}}]}).status_code,422)
  self.assertEqual(self.c.post('/api/data/manual-preview',json={'edits':[{'role_id':'R002','fields':{'status':'vacant'}}]}).status_code,422)
 def test_import_preview_and_opt_in(self):
  raw=(main.ROOT/'sample_data'/'WorkWeave_sample.xlsx').read_bytes();p=self.c.post('/api/data/import-preview',files={'file':('new.xlsx',raw)}).json();self.assertEqual(self.c.get('/api/workspace').json()['source'],'Fictional sample organisation');self.assertEqual(self.c.post('/api/data/drafts/'+p['id']+'/apply',json={'confirm':True}).status_code,200)
  with patch('agent.request_advice',return_value={'summary':'Review','findings':[],'recommendations':[],'limitations':[]}) as m:
   q={'question':'Review spans','context':'od','consent':True};self.assertEqual(self.c.post('/api/ai/advice',json=q).status_code,403);m.assert_not_called();self.c.put('/api/agent',json={'prompt':'Review evidence.','allow_uploaded':True});self.assertEqual(self.c.post('/api/ai/advice',json=q).status_code,200);self.assertNotIn('employee_id',json.dumps(m.call_args.args[2]))
 def test_ai_update_aliases_and_confirmation(self):
  raw=(main.ROOT/'sample_data'/'WorkWeave_sample.xlsx').read_bytes();self.c.post('/api/import?confirm=true',files={'file':('new.xlsx',raw)});self.c.put('/api/agent',json={'prompt':'Review evidence.','allow_uploaded':True})
  with patch('main.request_proposal',return_value=Proposal(changes=[Change(role_id='WW00002',job_title='Finance Director')],rationale='Review')) as m:
   p=self.c.post('/api/data/ai-preview',json={'question':'Rename finance role','consent':True});self.assertEqual(p.status_code,200,p.text);self.assertEqual(m.call_args.args[1][1]['role_id'],'WW00002');self.assertNotIn('employee_id',m.call_args.args[1][1]);self.assertEqual(p.json()['changes'][0]['role_id'],'R002');self.assertEqual(self.c.post('/api/data/drafts/'+p.json()['id']+'/apply',json={'confirm':True}).status_code,200)
 def test_scenario_implementation(self):
  p=self.c.post('/api/scenarios',json={'question':'Split Marketing','mode':'demo'}).json();self.assertTrue(p['implementation']);self.assertEqual(len(p['implementation']),len(p['changes']))
