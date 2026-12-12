import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main,agent
from redesign import Proposal,Change,NewRole,ChangeReason

class PendingODTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample');self.env=patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'});self.env.start()
 def tearDown(self):self.env.stop();main.DB=self.old;self.tmp.cleanup()
 def create_preview(self):
  patch_obj=Proposal(rationale='Separate Marketing and Communications beneath the Center of Comms.',changes=[Change(role_id='R027',reports_to='COMMS_CENTER'),Change(role_id='R029',department='Communications',reports_to='COMMS_CENTER')],additions=[NewRole(role_id='COMMS_CENTER',job_title='Head of Center of Comms',department='Center of Comms',reports_to='R001')])
  q='I want to break Marketing into Marketing and Communications. They should then come under Center of Comms which reports to CEO'
  with patch('main.agent_proposal',return_value=patch_obj) as mock:
   r=self.c.post('/api/agent/ask',json={'question':q,'context':'od','consent':True,'preview_only':True});self.assertEqual(r.status_code,200,r.text);mock.assert_called_once()
  return r.json()
 def test_full_preview_then_approval_exact_patch(self):
  base=self.c.get('/api/workspace').json()['workspace_hash'];p=self.create_preview();self.assertEqual(p['route'],'scenario_preview');self.assertTrue(p['pending_id']);self.assertEqual(self.c.get('/api/scenarios').json(),[])
  thread=self.c.post('/api/conversations',json={'module':'od'}).json();r=self.c.post('/api/conversations/'+thread['id']+'/turns',json={'revision':thread['revision'],'turn':{'question':'Split Marketing','answer':'Proposed only','scope':'od','pending_id':p['pending_id']}});self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['turns'][-1]['pending_id'],p['pending_id'])
  with patch('main.agent_proposal') as mock:
   r=self.c.post('/api/od/pending/'+p['pending_id'],json={'confirm':True});self.assertEqual(r.status_code,200,r.text);mock.assert_not_called()
  a=r.json();self.assertEqual(a['proposed_roles'],p['proposed_roles']);self.assertEqual(len(a['proposed']['roles']),141);self.assertEqual(len(a['current']['roles']),140)
  idx={x['role_id']:x for x in a['proposed']['roles']};self.assertEqual(idx['R027']['reports_to'],'COMMS_CENTER');self.assertEqual(idx['R029']['reports_to'],'COMMS_CENTER');self.assertEqual(idx['COMMS_CENTER']['reports_to'],'R001');self.assertEqual(self.c.get('/api/workspace').json()['workspace_hash'],base)
  self.assertEqual(self.c.post('/api/od/pending/'+p['pending_id'],json={'confirm':True}).status_code,409)
 def test_decline_preview(self):
  p=self.create_preview();r=self.c.post('/api/od/pending/'+p['pending_id'],json={'confirm':False});self.assertEqual(r.json(),{'discarded':True});self.assertEqual(self.c.get('/api/scenarios').json(),[])
 def test_revision_waits_for_confirmation_and_stale_rejected(self):
  p=self.create_preview();a=self.c.post('/api/od/pending/'+p['pending_id'],json={'confirm':True}).json();sid=a['id'];url='/api/scenarios/'+sid
  change=Proposal(rationale='Move the center under Finance.',changes=[Change(role_id='COMMS_CENTER',reports_to='R002')]);req={'question':'Move Center of Comms under Finance','revision':a['revision'],'consent':True,'preview_only':True}
  with patch('main.agent_proposal',return_value=change):
   r=self.c.post(url+'/revise',json=req);self.assertEqual(r.status_code,200,r.text);b=r.json();r2=self.c.post(url+'/revise',json=req);self.assertEqual(r2.status_code,200,r2.text);c=r2.json()
  self.assertEqual(self.c.get(url).json()['proposed_roles'],a['proposed_roles']);self.assertEqual(self.c.get(url).json()['revision'],1)
  r=self.c.post('/api/od/pending/'+b['pending_id'],json={'confirm':True});self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['revision'],2);self.assertEqual(r.json()['proposed_roles'],b['proposed_roles']);self.assertEqual(self.c.post('/api/od/pending/'+c['pending_id'],json={'confirm':True}).status_code,409)
 def test_noop_not_approved(self):
  with patch('main.agent_proposal',return_value=Proposal(rationale='Clarify the mandate first.')):
   r=self.c.post('/api/agent/ask',json={'question':'Create a new Finance department','context':'od','consent':True,'preview_only':True});self.assertEqual(r.status_code,200,r.text);self.assertFalse(r.json()['pending_id']);self.assertTrue(r.json()['no_change']);self.assertEqual(self.c.get('/api/scenarios').json(),[])
 def test_broad_scope(self):
  roles=main.get_data()[0]
  for q in ['Centralise payroll in shared services','Move Banking Sales under the CEO','Combine Finance and Operations','Flatten management layers','Introduce a matrix reporting model','Realign the regional offices','Create a shared services centre','Clarify decision rights','Delegate accountability to business units','What are the trade-offs of outsourcing?','I want to decentralise the functions','Merge the divisions','Rename Marketing to Growth']:
   with self.subTest(q=q):self.assertTrue(agent.in_scope(q,roles,'od'))
  self.assertFalse(agent.in_scope('What is the capital of France?',roles,'od'))
