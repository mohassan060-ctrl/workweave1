import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main, agent
from redesign import apply_patch, Proposal, Change, NewRole
from engine import structure

class NaturalDesignTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db'
        self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample')
    def tearDown(self):
        main.DB=self.old;self.tmp.cleanup()
    def test_user_briefs(self):
        for q in ('I want to create sub department within Sales. One should be Customer Service and the other Banking Sales and another Enterprise Sales','I want to break Marketing into Marketing and Communications. They should then come under Center of Comms which reports to CEO'):
            with self.subTest(q=q):
                with patch('main.request_proposal') as m:
                    r=self.c.post('/api/agent/ask',json={'context':'od','question':q}).json()
                    self.assertEqual(r['route'],'needs_ai',r);self.assertEqual(r['intent'],'redesign');m.assert_not_called()
                    self.assertTrue(agent.in_scope(q,main.get_data()[0],'redesign'))
    def test_retention_context(self):
        r=self.c.post('/api/agent/ask',json={'question':'What should I do about this?','context':'retention','department':'Sales'}).json()
        self.assertEqual(r['route'],'needs_ai',r);self.assertEqual(r['intent'],'advice');self.assertFalse(r['api_used'])
        self.assertFalse(agent.in_scope('What is the capital of France?',main.get_data()[0],'retention'))
    def test_circular_patch_rejected_without_mutation(self):
        roles=main.get_data()[0]; child=next(r for r in roles if r['reports_to'] and any(x['role_id']==r['reports_to'] and x['reports_to'] for x in roles));parent=next(r for r in roles if r['role_id']==child['reports_to'])
        p=Proposal(rationale='Invalid test',changes=[Change(role_id=parent['role_id'],reports_to=child['role_id'])])
        with self.assertRaisesRegex(ValueError,'Circular reporting chain:.*chart and saved draft are unchanged'):apply_patch(roles,p)
        self.assertTrue(structure(roles)['valid'])
    def test_safe_subdepartment_patch(self):
        roles=main.get_data()[0];sales=[r for r in roles if r['department']=='Sales'];self.assertGreaterEqual(len(sales),3)
        p=Proposal(rationale='Illustrative test only',changes=[Change(role_id=r['role_id'],sub_department=n) for r,n in zip(sales,['Customer Service','Banking Sales','Enterprise Sales'])])
        proposed=apply_patch(roles,p);self.assertTrue(structure(proposed)['valid']);self.assertEqual([r['reports_to'] for r in roles],[r['reports_to'] for r in proposed])
