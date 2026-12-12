import unittest,tempfile,json,os
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main

class RetentionStrategyTests(unittest.TestCase):
 def setUp(self):
  self.old=main.DB;self.tmp=tempfile.TemporaryDirectory();main.DB=Path(self.tmp.name)/'test.sqlite';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample')
  self.question={'question':'Develop a prioritised retention strategy for our business.','context':'retention','department':'Sales'}
 def tearDown(self):main.DB=self.old;self.tmp.cleanup()
 def test_evidence_only_no_auto_suggestions(self):
  a=self.c.get('/api/retention/centre').json()
  with patch('agent.request_advice') as f:
   p=self.c.post('/api/retention/reviews',json={'workspace_revision':a['workspace_revision']}).json();self.assertEqual(p['actions'],[]);self.assertEqual(p['analysis'],{});f.assert_not_called()
 def test_strategy_uses_active_agent_and_context(self):
  self.c.put('/api/agent',json={'prompt':'Advise on strategic HR.','business_context':'Maintain sales capacity during regional expansion.'})
  answer={'summary':'Review Sales retention','findings':['Sales is below target.'],'recommendations':['Sales: investigate departure evidence to support expansion; HR to review next month; track review completion.'],'limitations':['No causal claim.']}
  with patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'}),patch('agent.urlopen') as f:
   f.return_value.__enter__.return_value.read.return_value=json.dumps({'content':[{'type':'text','text':json.dumps(answer)}]}).encode()
   r=self.c.post('/api/agent/ask',json=self.question);self.assertEqual(r.json()['route'],'needs_ai');f.assert_not_called()
   r=self.c.post('/api/agent/ask',json={**self.question,'consent':True});self.assertEqual(r.status_code,200,r.text);out=r.json();self.assertTrue(out['api_used']);f.assert_called_once()
   sent=json.loads(f.call_args.args[0].data);self.assertIn('Maintain sales capacity',sent['system']);self.assertIn('RETENTION STRATEGY',sent['system']);self.assertIn('measurable review indicator',sent['system']);e=json.loads(sent['messages'][0]['content'])['local_evidence'];self.assertEqual(e['scope'],['Sales','']);self.assertNotIn('feedback_themes',str(e))
   a=self.c.get('/api/retention/centre',params={'department':'Sales'}).json();p=self.c.post('/api/retention/reviews',json={'department':'Sales','workspace_revision':a['workspace_revision'],'analysis':answer,'business_context':out['business_context']});self.assertEqual(p.status_code,200,p.text);p=p.json();self.assertEqual(len(p['actions']),1);self.assertEqual(p['actions'][0]['status'],'Draft');self.assertIn('Maintain sales capacity',self.c.get('/api/retention/reviews/'+p['id']+'/report').text)
 def test_offline_and_basic_query(self):
  with patch.dict(os.environ,{'WW_AI_PROVIDER':'','WW_AI_MODEL':'','WW_AI_KEY':''}),patch('agent.urlopen') as f:
   r=self.c.post('/api/agent/ask',json=self.question).json();self.assertFalse(r['available']);self.assertFalse(r['api_used']);self.assertEqual(self.c.post('/api/agent/ask',json={**self.question,'consent':True}).status_code,422);r=self.c.post('/api/agent/ask',json={'question':'How many people work in Marketing?','context':'retention','consent':True}).json();self.assertEqual(r['route'],'local');f.assert_not_called()
 def test_no_connector_messages_and_local_data(self):
  with patch.dict(os.environ,{'WW_AI_PROVIDER':'','WW_AI_MODEL':'','WW_AI_KEY':''}),patch('agent.urlopen') as f:
   for q in (self.question,{'question':'Propose a new organisation structure','context':'od'},{'question':'Explain succession planning','context':'general'}):
    r=self.c.post('/api/agent/ask',json=q).json();self.assertEqual(r['route'],'needs_ai');self.assertIn('No API attached',r['reason']);self.assertFalse(r['api_used'])
    r=self.c.post('/api/agent/ask',json={**q,'consent':True});self.assertEqual(r.status_code,422);self.assertIn('No API attached',r.text)
   r=self.c.post('/api/agent/ask',json={'question':'How many people work in Marketing?','context':'od'}).json();self.assertEqual(r['route'],'local');f.assert_not_called()
 def test_governance_upgrade_preserves_custom_instructions(self):
  import agent
  with main.connect() as c:c.execute('INSERT OR REPLACE INTO agent_settings VALUES(1,?)',(json.dumps({'guardrail_version':2,'prompt':'My bespoke HR role','custom_guardrails':'My existing consultation rule','business_context':'Protect service continuity','allow_uploaded':False}),))
  a=self.c.get('/api/agent').json();self.assertIn('My existing consultation rule',a['custom_guardrails']);self.assertIn('Retention diagnosis and strategy',a['custom_guardrails']);self.assertIn('No API attached',a['guardrails']);self.assertIn('actual authorised external AI response',a['guardrails']);self.assertEqual(a['prompt'],'My bespoke HR role');self.assertEqual(a['business_context'],'Protect service continuity');self.assertEqual(a,self.c.get('/api/agent').json())
 def test_upgrade_replaces_unedited_old_defaults(self):
  import agent
  with main.connect() as c:c.execute('INSERT OR REPLACE INTO agent_settings VALUES(1,?)',(json.dumps({'guardrail_version':2,'prompt':agent.PREVIOUS_DEFAULT,'custom_guardrails':agent.PREVIOUS_CUSTOM}),))
  a=self.c.get('/api/agent').json();self.assertEqual(a['prompt'],agent.DEFAULT);self.assertEqual(a['custom_guardrails'],agent.DEFAULT_CUSTOM)
