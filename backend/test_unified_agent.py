import os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main
from redesign import demo

class UnifiedAgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=main.DB; main.DB=Path(self.tmp.name)/'test.db'
        self.c=TestClient(main.app,base_url='http://127.0.0.1:8000'); self.c.post('/api/hr-sample')
        self.env=patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'});self.env.start()
    def tearDown(self):
        self.env.stop();main.DB=self.old;self.tmp.cleanup()
    def ask(self,question,**kwargs):return self.c.post('/api/agent/ask',json={'question':question,'context':'od',**kwargs})
    def test_single_route_redesign_requires_consent_and_preserves_baseline(self):
        roles,_,_=main.get_data(); before=self.c.get('/api/workspace').json()['structure']['metrics']
        with patch('main.request_proposal',return_value=demo(roles)) as p,patch('agent.request_advice') as a:
            r=self.ask('Split Marketing into Marketing and Communications.');self.assertEqual(r.json()['intent'],'redesign');p.assert_not_called();a.assert_not_called();self.assertEqual(self.c.get('/api/scenarios').json(),[])
            r=self.ask('Split Marketing into Marketing and Communications.',consent=True);self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['route'],'scenario');p.assert_called_once();a.assert_not_called();self.assertTrue(r.json()['implementation']);sid=r.json()['scenario_id'];self.assertEqual(self.c.get('/api/scenarios/'+sid).json()['status'],'Draft');self.assertEqual(self.c.get('/api/workspace').json()['structure']['metrics'],before)
    def test_advice_not_draft(self):
        with patch('agent.request_advice',return_value={'summary':'Review spans','findings':[],'recommendations':[],'limitations':[]}) as a,patch('main.request_proposal') as p:
            self.assertEqual(self.ask('How should we redesign our Marketing department?').json()['intent'],'advice');self.assertEqual(self.ask('How should we redesign our Marketing department?',consent=True).json()['route'],'ai');a.assert_called_once();p.assert_not_called()
    def test_manual_intent_override_and_local_first(self):
        with patch('main.request_proposal') as p,patch('agent.request_advice') as a:
            self.assertEqual(self.ask('Review our organisational structure',intent='redesign').json()['intent'],'redesign');self.assertEqual(self.ask('Split Marketing into two departments',intent='advice').json()['intent'],'advice');self.assertEqual(self.ask('How many people work in Marketing?',intent='redesign',consent=True).json()['route'],'local');self.assertEqual(self.ask('Who won World War II?',intent='redesign',consent=True).json()['route'],'out_of_scope');p.assert_not_called();a.assert_not_called()
    def test_retention_and_upload_guardrails(self):
        with patch('main.request_proposal') as p:
            self.assertEqual(self.ask('Diagnose retention patterns and recommend actions.',context='retention').json()['intent'],'advice');raw=(main.ROOT/'sample_data'/'WorkWeave_sample.xlsx').read_bytes();self.c.post('/api/import?confirm=true',files={'file':('data.xlsx',raw)});r=self.ask('Split Marketing into two departments');self.assertFalse(r.json()['available']);self.assertEqual(self.ask('Split Marketing into two departments',consent=True).status_code,403);p.assert_not_called()
