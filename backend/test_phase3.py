import unittest,tempfile,os,json
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main,connectors
from redesign import Proposal,Change,NewRole,apply_patch,demo,compare
from engine import parse_workbook
class Phase3(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db';self.client=TestClient(main.app,base_url='http://127.0.0.1:8000');self.client.post('/api/sample');self.roles,ret=parse_workbook((main.ROOT/'sample_data'/'WorkWeave_sample.xlsx').read_bytes());connectors.disconnect()
 def tearDown(self):
  connectors.disconnect();main.DB=self.old;self.tmp.cleanup()
 def test_demo(self):
  a=apply_patch(self.roles,demo(self.roles));c=compare(self.roles,a);self.assertEqual(c['proposed']['metrics']['headcount'],140);self.assertEqual(c['proposed']['metrics']['departments'],10);self.assertEqual(c['proposed']['roles'][0]['span'],9)
 def test_cycle(self):
  with self.assertRaises(ValueError):apply_patch(self.roles,Proposal(changes=[Change(role_id='R002',reports_to='R002')],rationale='Invalid'))
 def test_new_vacancy(self):
  a=apply_patch(self.roles,Proposal(additions=[NewRole(role_id='NEW1',job_title='Lead',department='Data',reports_to='R001')],rationale='Test'));self.assertEqual(a[-1]['status'],'vacant');self.assertEqual(compare(self.roles,a)['proposed']['metrics']['headcount'],140)
 def test_scenario_decision(self):
  r=self.client.post('/api/scenarios',json={'question':'Split Marketing','mode':'demo'});self.assertEqual(r.status_code,200,r.text);sid=r.json()['id'];self.assertEqual(self.client.get('/api/scenarios').json()[0]['id'],sid);self.assertEqual(self.client.get('/api/workspace').json()['structure']['metrics']['departments'],9)
  d=self.client.post('/api/scenarios/'+sid+'/decision',json={'status':'Accepted','owner':'HR Director','action':'Review design','review_date':'2027-01-01'});self.assertEqual(d.status_code,200,d.text);self.assertEqual(d.json()['status'],'Accepted');self.assertEqual(self.client.get('/api/workspace').json()['structure']['metrics']['departments'],9)
 def test_edit(self):
  r=self.client.post('/api/scenarios',json={'question':'Split Marketing','mode':'demo'}).json();p=json.loads(json.dumps(r['proposal']));p['changes'][0]['reports_to']='R029';self.assertEqual(self.client.put('/api/scenarios/'+r['id'],json={'proposal':p}).status_code,422);self.assertEqual(self.client.get('/api/scenarios/'+r['id']).json()['proposal'],r['proposal'])
 def test_ai_guard(self):
  with patch('main.request_proposal',return_value=demo(self.roles)) as mock:
   self.assertEqual(self.client.post('/api/scenarios',json={'question':'Split Marketing','mode':'ai'}).status_code,403);mock.assert_not_called();self.assertEqual(self.client.post('/api/scenarios',json={'question':'Split Marketing','mode':'ai','consent':True}).status_code,200)
 def test_connector(self):
  payload={'provider':'claude','model':'test-model','key':'test-secret-123','consent':True};r=self.client.post('/api/ai/connect',json=payload);self.assertEqual(r.status_code,200);self.assertNotIn(payload['key'],r.text);self.assertFalse(r.json()['verified']);self.assertEqual(self.client.post('/api/ai/test',json={}).status_code,403)
  with patch('connectors.urlopen') as mock:
   mock.return_value.__enter__.return_value.read.return_value=b'{"content":[{"text":"OK"}]}'
   r=self.client.post('/api/ai/test',json={'consent':True});self.assertEqual(r.status_code,200,r.text);self.assertTrue(r.json()['verified']);self.assertNotIn(b'test-secret-123',mock.call_args.args[0].data)
  self.assertFalse(self.client.post('/api/ai/disconnect').json()['enabled']);self.assertNotIn('WW_AI_KEY',os.environ)
 def test_cross_origin(self):
  self.assertEqual(self.client.post('/api/ai/connect',headers={'Origin':'https://evil.invalid'},json={}).status_code,403)
 def test_invalid_secret_not_echoed(self):
  r=self.client.post('/api/ai/connect',json={'provider':'bad','model':'x','key':'secret-should-not-echo'});self.assertEqual(r.status_code,422);self.assertNotIn('secret-should-not-echo',r.text)
if __name__=='__main__':unittest.main()
