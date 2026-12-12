import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main
from redesign import Proposal,Change,ChangeReason

class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.old=main.DB;main.DB=Path(self.temp.name)/'db.sqlite';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample')
        self.base=self.c.get('/api/workspace').json();self.s=self.c.post('/api/scenarios',json={'question':'Split Marketing into Communications','mode':'demo'}).json();self.url='/api/scenarios/'+self.s['id']
    def tearDown(self):main.DB=self.old;self.temp.cleanup()
    def op(self,operation,role='',manager='',rev=None):return self.c.post(self.url+'/operate',json={'operation':operation,'role_id':role,'manager_id':manager,'revision':rev or self.s['revision']})
    def test_move_undo_redo(self):
        rid='R029';before=self.s['revision'];r=self.op('move',rid,'R027');self.assertEqual(r.status_code,200,r.text);self.s=r.json();self.assertEqual(next(x['reports_to'] for x in self.s['proposed']['roles'] if x['role_id']==rid),'R027');self.assertTrue(self.s['can_undo']);self.assertEqual(self.op('undo',rev=before).status_code,409);self.s=self.op('undo').json();self.assertTrue(self.s['can_redo']);self.assertEqual(next(x['reports_to'] for x in self.s['proposed']['roles'] if x['role_id']==rid),'R001');self.s=self.op('redo').json();self.assertEqual(next(x['reports_to'] for x in self.s['proposed']['roles'] if x['role_id']==rid),'R027');self.assertEqual(self.c.get('/api/workspace').json()['workspace_hash'],self.base['workspace_hash'])
    def test_cycle_rejected(self):
        child=next(r['role_id'] for r in self.s['proposed']['roles'] if r['reports_to']=='R029');r=self.op('move','R029',child);self.assertEqual(r.status_code,422,r.text);self.assertEqual(self.c.get(self.url).json()['revision'],1)
    def test_review_and_revert(self):
        r=self.op('accept','R029');self.assertEqual(r.status_code,200,r.text);self.s=r.json();self.assertIn('R029',self.s['reviewed_roles']);r=self.op('reject','R029');self.assertEqual(r.status_code,200,r.text);self.s=r.json();self.assertFalse(any(x['role_id']=='R029' for x in self.s['changes']));self.assertEqual(self.s['reviewed_roles'],[])
    def test_ai_revision_uses_active_draft(self):
        p=Proposal(changes=[Change(role_id='R029',job_title='Communications Director')],rationale='Revised role',findings=['Current draft'],criteria=['Accountability'],change_reasons=[ChangeReason(role_id='R029',reason='Requested title',implementation='Review JD')]);
        with patch('main.configuration',return_value={'enabled':True}),patch('main.agent_proposal',return_value=p) as ai:
            q={'question':'Revise the Communications role title','revision':1,'consent':False};self.assertEqual(self.c.post(self.url+'/revise',json=q).status_code,403);ai.assert_not_called();r=self.c.post(self.url+'/revise',json={**q,'consent':True});self.assertEqual(r.status_code,200,r.text);self.assertEqual(next(x['department'] for x in ai.call_args.args[1] if x['role_id']=='R029'),'Communications');d=r.json();self.assertEqual(d['id'],self.s['id']);self.assertEqual(d['revision'],2);self.assertEqual(next(x['job_title'] for x in d['proposed']['roles'] if x['role_id']=='R029'),'Communications Director');self.assertEqual(d['current']['metrics'],self.s['current']['metrics'])
    def test_offtopic_and_finalised(self):
        with patch('main.agent_proposal') as ai:
            self.assertEqual(self.c.post(self.url+'/revise',json={'question':'Who won World War II?','revision':1,'consent':True}).status_code,422);ai.assert_not_called()
        self.assertEqual(self.c.post(self.url+'/decision',json={'status':'Accepted','action':'Review','owner':'HR','review_date':'2027-01-01','revision':1}).status_code,200);self.assertEqual(self.op('move','R029','R027').status_code,409)
    def test_stale_final_approval(self):
        self.assertEqual(self.op('accept','R029').status_code,200);r=self.c.post(self.url+'/decision',json={'status':'Accepted','action':'Review','owner':'HR','review_date':'2027-01-01','revision':1});self.assertEqual(r.status_code,409)
