import tempfile, unittest, os
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main

class LocalRoutingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=main.DB; main.DB=Path(self.tmp.name)/'test.db'; self.client=TestClient(main.app,base_url='http://127.0.0.1:8000'); self.client.post('/api/hr-sample')
    def tearDown(self):
        main.DB=self.old; self.tmp.cleanup()
    def test_simple_questions_bypass_provider_in_every_module(self):
        with patch('agent.request_advice') as advice,patch('main.request_plan') as plan:
            for context in ('general','od','retention','workforce'):
                for question,expected in [('How many people are there in Marketing?','18 people'),('How many employees work in Marketing and Finance combined?','33 people'),('How many hierarchy levels are there?','4'),('What is the retention rate in Sales?','%'),('How many people work in UnknownUnit?','Unknown department')]:
                    for consent in (False,True):
                        a=self.client.post('/api/agent/ask',json={'question':question,'context':context,'consent':consent});self.assertEqual(a.status_code,200,a.text);self.assertEqual(a.json()['route'],'local',question);self.assertFalse(a.json()['api_used']);self.assertIn(expected,a.json()['answer'])
            advice.assert_not_called();plan.assert_not_called()
    def test_complex_requires_consent(self):
        q={'question':'Analyse our structure and recommend improvements.','context':'od'}
        with patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'}),patch('agent.request_advice',return_value={'summary':'Review reporting spans','findings':[],'recommendations':[],'limitations':[]}) as m:
            a=self.client.post('/api/agent/ask',json=q).json();self.assertEqual(a['route'],'needs_ai');self.assertFalse(a['api_used']);m.assert_not_called()
            a=self.client.post('/api/agent/ask',json={**q,'consent':True}).json();self.assertEqual(a['route'],'ai');self.assertTrue(a['api_used']);m.assert_called_once()
    def test_local_even_with_uploaded_data_cloud_disabled(self):
        raw=(main.ROOT/'sample_data'/'WorkWeave_sample.xlsx').read_bytes();self.client.post('/api/import?confirm=true',files={'file':('data.xlsx',raw)})
        with patch('agent.request_advice') as m:
            a=self.client.post('/api/agent/ask',json={'question':'How many people work in Marketing?','context':'od'}).json();self.assertIn('18 people',a['answer']);self.assertEqual(a['route'],'local')
            a=self.client.post('/api/agent/ask',json={'question':'Recommend a new structure','context':'od','consent':True});self.assertEqual(a.status_code,403);m.assert_not_called()
