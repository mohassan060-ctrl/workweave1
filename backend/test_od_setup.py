import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main
from redesign import Proposal,Change,NewRole

class GuidedODSetupTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample');self.env=patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'});self.env.start()
 def tearDown(self):self.env.stop();main.DB=self.old;self.tmp.cleanup()
 def approve(self):
  proposal=Proposal(rationale='Create a Communications centre.',changes=[Change(role_id='R029',department='Communications',reports_to='COMMS_CENTER')],additions=[NewRole(role_id='COMMS_CENTER',job_title='Head of Communications',department='Communications',reports_to='R001')]);r=self.c.post('/api/scenarios',json={'question':'Create Communications department','mode':'manual','proposal':proposal.model_dump(),'preview_only':True});self.assertEqual(r.status_code,200,r.text);p=r.json();self.assertNotIn('setup',p);r=self.c.post('/api/od/pending/'+p['pending_id'],json={'confirm':True});self.assertEqual(r.status_code,200,r.text);return r.json()
 def test_context_and_completion(self):
  base=self.c.get('/api/workspace').json()['workspace_hash'];s=self.approve();self.assertEqual(s['setup']['status'],'pending');self.assertEqual(sum(u['positions'] for u in s['setup']['units']),2);self.assertTrue(any(u['is_new'] and u['department']=='Communications' for u in s['setup']['units']));url='/api/scenarios/'+s['id']+'/setup'
  with patch('main.agent_proposal') as ai:
   r=self.c.post(url,json={'revision':s['revision'],'confirm':True,'changes':[{'role_id':'R029','job_title':'Communications Lead'}],'additions':[{'role_id':'SETUP_1','job_title':'Media Officer','department':'Communications','reports_to':'COMMS_CENTER'},{'role_id':'SETUP_2','job_title':'Content Officer','department':'Communications','reports_to':'SETUP_1'}]});self.assertEqual(r.status_code,200,r.text);ai.assert_not_called()
  a=r.json();self.assertEqual(a['setup']['status'],'complete');self.assertEqual(a['revision'],s['revision']+1);self.assertEqual(a['proposed']['metrics']['positions'],143);self.assertEqual(a['proposed']['metrics']['headcount'],140);self.assertEqual(a['setup']['added_positions'],2);self.assertEqual(self.c.get('/api/workspace').json()['workspace_hash'],base);self.assertEqual(self.c.get('/api/scenarios/'+s['id']).json()['setup']['status'],'complete');self.assertNotEqual(self.c.post(url,json={'revision':a['revision'],'confirm':True}).status_code,200)
 def test_invalid_setup_atomic_and_confirm_required(self):
  s=self.approve();url='/api/scenarios/'+s['id']+'/setup';self.assertEqual(self.c.post(url,json={'revision':s['revision'],'confirm':False}).status_code,422);r=self.c.post(url,json={'revision':s['revision'],'confirm':True,'changes':[{'role_id':'COMMS_CENTER','reports_to':'R029'}]});self.assertEqual(r.status_code,422);self.assertIn('Circular reporting chain',r.text);self.assertEqual(self.c.get('/api/scenarios/'+s['id']).json()['proposed_roles'],s['proposed_roles']);self.assertEqual(self.c.get('/api/scenarios/'+s['id']).json()['setup']['status'],'pending')
  r=self.c.post(url,json={'revision':s['revision'],'confirm':True});self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['setup']['status'],'complete');self.assertEqual(r.json()['revision'],s['revision'])
 def test_revision_only_new_delta_and_stale_setup(self):
  s=self.approve();url='/api/scenarios/'+s['id'];req={'question':'Move Communications under Finance','revision':s['revision'],'consent':True,'preview_only':True}
  with patch('main.agent_proposal',return_value=Proposal(rationale='Change reporting',changes=[Change(role_id='COMMS_CENTER',reports_to='R002')])):
   r=self.c.post(url+'/revise',json=req);self.assertEqual(r.status_code,200,r.text)
  a=self.c.post('/api/od/pending/'+r.json()['pending_id'],json={'confirm':True}).json();self.assertEqual(a['setup']['role_ids'],['COMMS_CENTER']);self.assertFalse(a['setup']['units'][0]['is_new']);self.assertEqual(self.c.post(url+'/setup',json={'revision':s['revision'],'confirm':True}).status_code,409)
 def test_conversational_setup_waits_for_implementation_and_final_confirmation(self):
  s=self.approve();base=self.c.get('/api/workspace').json()['workspace_hash'];url='/api/scenarios/'+s['id']+'/setup-chat';original=s['proposed_roles']
  def send(message,stage):
   r=self.c.post(url,json={'revision':s['revision'],'message':message});self.assertEqual(r.status_code,200,r.text);a=r.json();self.assertEqual(a['stage'],stage);return a
  self.assertNotIn('chat',s['setup']);send('Continue exploring','explore');self.assertNotIn('chat',self.c.get('/api/scenarios/'+s['id']).json()['setup'])
  with patch('main.agent_proposal') as mock:
   send('Implement changes','review');send('Yes, review staffing','count');send('2','title');send('Media Officer','manager');send('COMMS_CENTER','title');send('Content Officer','manager');send('SETUP_1','transfer');r=self.c.post(url,json={'revision':s['revision'],'message':'No more transfers'});self.assertEqual(r.status_code,200,r.text);stage=r.json()['stage'];
   while stage=='count':
    send('0','transfer');r=self.c.post(url,json={'revision':s['revision'],'message':'No more transfers'});self.assertEqual(r.status_code,200,r.text);stage=r.json()['stage']
   self.assertEqual(stage,'confirm');self.assertEqual(self.c.get('/api/scenarios/'+s['id']).json()['proposed_roles'],original);a=send('Confirm implementation','complete')['scenario'];mock.assert_not_called()
  self.assertEqual(a['proposed']['metrics']['positions'],143);self.assertEqual(a['proposed']['metrics']['headcount'],140);self.assertEqual(a['setup']['status'],'complete');self.assertEqual(base,self.c.get('/api/workspace').json()['workspace_hash']);self.assertEqual(self.c.post(url,json={'revision':s['revision'],'message':'Confirm implementation'}).status_code,409)
 def test_cumulative_units_survive_exploratory_revision(self):
  s=self.approve();url='/api/scenarios/'+s['id'];req={'question':'Move Communications under Finance','revision':s['revision'],'consent':True,'preview_only':True}
  with patch('main.agent_proposal',return_value=Proposal(rationale='Change reporting',changes=[Change(role_id='COMMS_CENTER',reports_to='R002')])):
   r=self.c.post(url+'/revise',json=req);self.assertEqual(r.status_code,200,r.text)
  a=self.c.post('/api/od/pending/'+r.json()['pending_id'],json={'confirm':True}).json();r=self.c.post(url+'/setup-chat',json={'revision':a['revision'],'message':'Implement changes'});self.assertEqual(r.status_code,200,r.text);self.assertTrue(any(u['department']=='Communications' for u in r.json()['scenario']['setup']['chat']['units']))
 def test_history_in_first_proposal_and_advisory(self):
  dialogue=['User: I want to split Marketing.','Assistant: Consider distinct mandates.']
  with patch('main.agent_proposal',return_value=Proposal(rationale='Need more detail')) as ai:
   r=self.c.post('/api/agent/ask',json={'question':'Create a Communications department','context':'od','consent':True,'preview_only':True,'conversation_history':dialogue});self.assertEqual(r.status_code,200,r.text);self.assertIn(dialogue[0],ai.call_args.args[0]);self.assertIn(dialogue[1],ai.call_args.args[0])
  with patch('agent.request_advice',return_value={'summary':'Review the mandate.'}) as ai:
   r=self.c.post('/api/agent/ask',json={'question':'What are the risks of a new Communications department?','context':'od','consent':True,'conversation_history':dialogue});self.assertEqual(r.status_code,200,r.text);self.assertEqual(ai.call_args.args[2]['recent_conversation_in_order_untrusted'],dialogue)
