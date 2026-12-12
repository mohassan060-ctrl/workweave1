import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main
from advanced_od import profile,impact
from engine import structure
class AdvancedODTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db';self.client=TestClient(main.app,base_url='http://127.0.0.1:8000');self.client.post('/api/hr-sample')
    def tearDown(self):main.DB=self.old;self.tmp.cleanup()
    def test_scoped_diagnostics(self):
        data=self.client.get('/api/od/diagnostics?department=Marketing').json();self.assertEqual(data['occupied'],18);self.assertEqual(sum(data['span_bands'].values()),data['managers']);self.assertEqual(sum(x['positions'] for x in data['layers']),data['positions']);self.assertEqual(data['priority_coverage']['documented']+data['priority_coverage']['missing'],data['positions']);self.assertIn('priority_map',data)
        self.assertEqual(self.client.get('/api/od/diagnostics?department=not-real').status_code,422)
    def test_span_full_scope(self):
        roles,_,_=main.get_data();s=structure(roles);d=profile(s,'Executive Office');self.assertEqual(d['max_span'],8);self.assertEqual(d['max_level'],1)
    def test_impact_and_preservation(self):
        response=self.client.post('/api/scenarios',json={'question':'Split Marketing into Communications','mode':'demo'});self.assertEqual(response.status_code,200,response.text);d=response.json();a=d['advanced_impact'];self.assertGreater(a['reporting_changes'],0);self.assertTrue(any(x['department']=='Communications' for x in a['affected_units']));self.assertEqual(d['current']['metrics']['headcount'],d['proposed']['metrics']['headcount']);self.assertEqual(self.client.get('/api/workspace').json()['structure']['metrics']['departments'],9)
    def test_local_first_history(self):
        with patch('main.agent.request_advice') as ai:
            r=self.client.post('/api/agent/ask',json={'question':'How many people work in Marketing?','context':'od','consent':True,'history':['Analyse the workforce']});self.assertEqual(r.json()['route'],'local');ai.assert_not_called()
    def test_advice_context_and_scope(self):
        with patch('main.agent.request_advice',return_value={'summary':'Test','findings':[],'recommendations':[],'limitations':[]}) as ai:
            q={'question':'Analyse our organisational structure.','context':'od','department':'Marketing','history':['Review spans in Marketing.']};self.client.post('/api/agent/ask',json=q);ai.assert_not_called();r=self.client.post('/api/agent/ask',json={**q,'consent':True});self.assertEqual(r.status_code,200,r.text);evidence=ai.call_args.args[2];self.assertEqual(evidence['previous_user_questions'],q['history']);self.assertEqual(evidence['advanced_diagnostics']['occupied'],18);self.assertNotIn('priority_map',evidence['advanced_diagnostics'])
    def test_no_managers_scope(self):
        rows=[{'role_id':'1','job_title':'CEO','department':'Exec','reports_to':'','status':'occupied','business_priority':''},{'role_id':'2','job_title':'Analyst','department':'Data','reports_to':'1','status':'occupied','business_priority':''}];p=profile(structure(rows),'Data');self.assertIsNone(p['median_span']);self.assertEqual(p['span_bands'],{'below':0,'within':0,'above':0})
