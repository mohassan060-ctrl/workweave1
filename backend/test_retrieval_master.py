import os,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main,agent,redesign
from retrieval import role_evidence,reference_notes
from engine import structure
from redesign import Proposal,NewRole,ChangeReason
from test_hris import book
Q='I want to include a center of excellence department in my organisation, what is the best way to do it'
class RetrievalMaster(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample');self.env=patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'});self.env.start()
 def tearDown(self):self.env.stop();main.DB=self.old;self.tmp.cleanup()
 def test_master_names_and_edit(self):
    r=self.c.get('/api/workspace').json()['structure']['roles'][0];self.assertTrue(r['employee_name']);self.assertTrue(r['work_email']);d=self.c.post('/api/data/manual-preview',json={'edits':[{'role_id':r['role_id'],'fields':{'employee_name':'Test Local Person'}}]}).json();self.assertEqual(self.c.get('/api/workspace').json()['structure']['roles'][0]['employee_name'],r['employee_name']);self.assertEqual(self.c.post('/api/data/drafts/'+d['id']+'/apply',json={'confirm':True}).status_code,200);self.assertEqual(self.c.get('/api/workspace').json()['structure']['roles'][0]['employee_name'],'Test Local Person')
 def test_coe_generation(self):
    r=self.c.post('/api/agent/ask',json={'question':Q,'context':'od'}).json();self.assertEqual(r['intent'],'advice');self.assertFalse(r['api_used'])
    p=Proposal(rationale='Create a specialist function.',findings=['Current headcount is 140.'],criteria=['OD-01: mandate clarity.'],additions=[NewRole(role_id='NEWCOE',job_title='Head of CoE',department='Centre of Excellence',reports_to='R001')],change_reasons=[ChangeReason(role_id='NEWCOE',reason='New function requested',implementation='Approve mandate and vacancy')]);
    with patch('redesign.urlopen') as m:
        m.return_value.__enter__.return_value.read.return_value=json.dumps({'content':[{'type':'text','text':p.model_dump_json()}]}).encode();r=self.c.post('/api/agent/ask',json={'question':Q,'context':'od','intent':'redesign','consent':True});self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['route'],'scenario');sent=json.loads(m.call_args.args[0].data);data=json.loads(sent['messages'][0]['content']);self.assertEqual(len(data['roles']),140);self.assertTrue(any(x['id']=='OD-01' for x in data['retrieved_guidance']));self.assertNotIn('employee_name',json.dumps(data));self.assertNotIn('@example.invalid',json.dumps(data));self.assertEqual(self.c.get('/api/workspace').json()['structure']['metrics']['positions'],140);self.assertEqual(self.c.get('/api/scenarios/'+r.json()['scenario_id']).json()['proposed']['metrics']['positions'],141)
 def test_scoped_graph(self):
    rows=structure(main.get_data()[0])['roles'];e=role_evidence(rows,'Analyse Marketing','Marketing');self.assertLess(e['included_positions'],e['total_positions']);self.assertTrue(any(x['role_id']=='WW00001' for x in e['roles']));self.assertNotIn('employee_name',json.dumps(e))
 def test_advice_formats(self):
    self.assertEqual(agent.parse_advice('Here is the result: {"summary":"A", "recommendations":"B"}','od')['recommendations'],['B']);self.assertEqual(agent.parse_advice('A conceptual recommendation.','od')['summary'],'A conceptual recommendation.');self.assertRaises(ValueError,agent.parse_advice,'{"summary":','od');self.assertTrue(agent.parse_advice('Plain text only','retention')['unstructured'])
 def test_known_name_not_forwarded(self):
    name=main.get_data()[0][0]['employee_name'];email=main.get_data()[0][0]['work_email']
    self.c.put('/api/agent',json={'prompt':'HR adviser','business_context':'Review strategy with '+name+' '+email})
    with patch('agent.urlopen') as m:
        def respond(req,timeout=60):
            payload=json.loads(req.data);self.assertNotIn(name,req.data.decode());self.assertNotIn(email,req.data.decode());self.assertNotIn('employee_name',req.data.decode());question=json.loads(payload['messages'][0]['content'])['question']
            import re
            token=re.search(r'WWPRIVATE_[0-9a-f]{12}_\d{5}',question).group();self.assertIn('position WW00001',question)
            m.return_value.__enter__.return_value.read.return_value=json.dumps({'content':[{'type':'text','text':json.dumps({'summary':'Discuss this organisational issue with '+token+'.','recommendations':[]})}]}).encode();return m.return_value
        m.side_effect=respond
        r=self.c.post('/api/agent/ask',json={'question':'Analyse the organisation for '+name,'context':'od','consent':True});self.assertEqual(r.status_code,200,r.text);self.assertIn(name,r.json()['summary']);self.assertNotIn('WWPRIVATE_',r.json()['summary']);m.assert_called_once()

 def test_retention_named_scope_and_guidance(self):
    answer={'summary':'Review the named department.','findings':[],'recommendations':['Investigate reported patterns.'],'limitations':[]}
    with patch('agent.urlopen') as m:
        m.return_value.__enter__.return_value.read.return_value=json.dumps({'content':[{'type':'text','text':json.dumps(answer)}]}).encode()
        r=self.c.post('/api/agent/ask',json={'question':'Develop a retention strategy for Sales','context':'retention','consent':True})
        self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['retrieval_scope'],['Sales','']);self.assertTrue(any('named scope' in x for x in r.json()['limitations']))
        e=json.loads(json.loads(m.call_args.args[0].data)['messages'][0]['content'])['local_evidence'];self.assertEqual(e['scope'],['Sales','']);self.assertTrue(all(x['department']=='Sales' for x in e['current']+e['subdepartment_evidence']));self.assertTrue({'RET-01','RET-02'}.issubset({x['id'] for x in e['retrieved_guidance']}));self.assertNotIn('employee_name',json.dumps(e));self.assertNotIn('feedback_themes',json.dumps(e))
 def test_retention_scope_respects_filters_and_multiple_departments(self):
    from retrieval import retention_focus
    roles=main.get_data()[0]
    self.assertEqual(retention_focus(roles,'Compare Marketing and Sales'),('',''))
    self.assertEqual(retention_focus(roles,'Review Sales','Finance'),('Finance',''))
