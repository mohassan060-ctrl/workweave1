import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main, redesign
from redesign import demo, Proposal, Change, ChangeReason
class FlexibleDesign(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db'
        self.client=TestClient(main.app,base_url='http://127.0.0.1:8000');self.client.post('/api/hr-sample')
        self.env=patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'});self.env.start()
    def tearDown(self):self.env.stop();main.DB=self.old;self.tmp.cleanup()
    def test_flexible_request_routing(self):
        for q in ['I want to rightsize the organisation. Analyse the current structure and propose a refreshed structure for me.', 'We need to decentralise our reporting lines.', 'Analyse our organisation and propose a new structure.', 'Consolidate the Sales and Marketing departments into a new structure.']:
            with self.subTest(q=q):
                r=self.client.post('/api/agent/ask',json={'question':q,'context':'od'}).json();self.assertEqual(r['intent'],'redesign');self.assertFalse(r['api_used'])
        r=self.client.post('/api/agent/ask',json={'question':'How should we redesign our Marketing department?','context':'od'}).json();self.assertEqual(r['intent'],'advice')
    def test_evidence_and_reasons_in_scenario(self):
        roles,_,_=main.get_data();p=demo(roles)
        with patch('main.request_proposal',return_value=p) as mock:
            r=self.client.post('/api/agent/ask',json={'question':'Analyse the organisation and propose a new structure.','context':'od','consent':True,'low':2,'high':8})
            self.assertEqual(r.status_code,200,r.text);d=r.json();self.assertTrue(d['criteria']);self.assertTrue(d['findings']);self.assertTrue(d['implementation'][0]['reason']);self.assertEqual(mock.call_args.args[2:],(2,8))
            self.assertEqual(self.client.get('/api/workspace').json()['structure']['metrics']['headcount'],140)
    def test_provider_schema_requires_reasons(self):
        roles,_,_=main.get_data();p=demo(roles)
        with patch('redesign.urlopen') as req:
            def respond(payload): req.return_value.__enter__.return_value.read.return_value=json.dumps({'content':[{'type':'text','text':json.dumps(payload)}]}).encode()
            respond(p.model_dump());result=redesign.request_proposal('Split Marketing',roles,2,8);self.assertTrue(result.criteria)
            sent=json.loads(req.call_args.args[0].data);evidence=json.loads(sent['messages'][0]['content'])['local_evidence'];self.assertEqual(evidence['metrics']['headcount'],140);self.assertEqual(evidence['span_thresholds'],[2,8])
            payload=p.model_dump();payload['change_reasons']=[];respond(payload)
            with self.assertRaises(ValueError):redesign.request_proposal('Split Marketing',roles)
    def test_batch_inline_edit_requires_confirmation(self):
        changes=[{'role_id':'R002','fields':{'job_title':'Finance Director'}},{'role_id':'R003','fields':{'location':'Lahore'}}]
        r=self.client.post('/api/data/manual-preview',json={'edits':changes});self.assertEqual(r.status_code,200,r.text);p=r.json();self.assertEqual(len(p['changes']),2)
        self.assertEqual(self.client.post('/api/data/drafts/'+p['id']+'/apply',json={'confirm':False}).status_code,403)
        self.assertEqual(self.client.post('/api/data/drafts/'+p['id']+'/apply',json={'confirm':True}).status_code,200)
        self.assertEqual(next(r for r in main.get_data()[0] if r['role_id']=='R002')['job_title'],'Finance Director')
