import json,tempfile,unittest
from pathlib import Path
from fastapi.testclient import TestClient
from redesign import Proposal,Change,NewRole,Constraints,apply_patch,compare
from design_session import composed
import main

class StructuralExpansion(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample');self.roles=main.get_data()[0];self.root=next(r['role_id'] for r in self.roles if not r['reports_to']);self.vac=next(r for r in self.roles if not any(x['reports_to']==r['role_id'] for x in self.roles));self.vac['status']='vacant';self.rid=self.vac['role_id']
  with main.connect() as c:c.execute('UPDATE workspace SET roles=? WHERE id=1',(json.dumps(self.roles),))
 def tearDown(self):main.DB=self.old;self.tmp.cleanup()
 def test_removal_preview_confirmation_report_undo(self):
  p=self.c.post('/api/scenarios',json={'question':'Remove vacant position','mode':'manual','preview_only':True,'proposal':{'rationale':'Vacancy review','removals':[self.rid]}});self.assertEqual(p.status_code,200,p.text);p=p.json();self.assertEqual(p['changes'][0]['field'],'removed vacant position');self.assertNotIn(self.rid,{r['role_id'] for r in p['proposed']['roles']});self.assertEqual(self.c.get('/api/scenarios').json(),[])
  a=self.c.post('/api/od/pending/'+p['pending_id'],json={'confirm':True});self.assertEqual(a.status_code,200,a.text);a=a.json();self.assertEqual(main.get_data()[0],self.roles)
  for fmt in ('pdf','docx'):
   r=self.c.get('/api/scenarios/'+a['id']+'/export/'+fmt);self.assertEqual(r.status_code,200,r.text[:300]);self.assertTrue(r.content.startswith(b'%PDF' if fmt=='pdf' else b'PK'))
  b=self.c.post('/api/scenarios/'+a['id']+'/operate',json={'revision':a['revision'],'operation':'reject','role_id':self.rid});self.assertEqual(b.status_code,200,b.text);self.assertIn(self.rid,{r['role_id'] for r in b.json()['proposed_roles']})
  c=self.c.post('/api/scenarios/'+a['id']+'/operate',json={'revision':b.json()['revision'],'operation':'undo'});self.assertEqual(c.status_code,200,c.text);self.assertNotIn(self.rid,{r['role_id'] for r in c.json()['proposed_roles']})
 def test_occupied_and_root_rejected(self):
  for r in (self.root,next(r['role_id'] for r in self.roles if r['status']=='occupied' and r['reports_to'])):
   with self.assertRaises(ValueError):apply_patch(self.roles,Proposal(rationale='Test',removals=[r]))
 def test_orphan_rejected(self):
  roles=[dict(r) for r in self.roles];mgr=next(r for r in roles if r['reports_to'] and any(x['reports_to']==r['role_id'] for x in roles));mgr['status']='vacant'
  with self.assertRaises(ValueError):apply_patch(roles,Proposal(rationale='Test',removals=[mgr['role_id']]))
  children=[Change(role_id=r['role_id'],reports_to=mgr['reports_to']) for r in roles if r['reports_to']==mgr['role_id']];out=apply_patch(roles,Proposal(rationale='Reparent',removals=[mgr['role_id']],changes=children));self.assertEqual(len(out),len(roles)-1)
 def test_constraints(self):
  for c in (Constraints(max_positions=len(self.roles)-1),Constraints(max_levels=1),Constraints(max_span=1),Constraints(preserve_position_count=True)):
   with self.assertRaises(ValueError):apply_patch(self.roles,Proposal(rationale='Test',constraints=c,additions=[NewRole(role_id='EXTRA',job_title='New',department='New',reports_to=self.root)]))
 def test_hundred_additions(self):
  p=Proposal(rationale='Expansion',additions=[NewRole(role_id=f'NEW{i}',job_title='Officer',department='Expansion',reports_to=self.root) for i in range(100)]);self.assertEqual(len(apply_patch(self.roles,p)),len(self.roles)+100)
 def test_composition(self):
  target=apply_patch(self.roles,Proposal(rationale='Test',removals=[self.rid]));p=composed(self.roles,target,{'rationale':'Test'});self.assertEqual(p.removals,[self.rid]);self.assertEqual(apply_patch(self.roles,p),target)
 def test_secondary_reporting_preview_export_and_validation(self):
  role=next(r for r in self.roles if r['reports_to'] and r['reports_to']!=self.root and r['role_id']!=self.rid);rid=role['role_id']
  proposal=Proposal(rationale='Functional accountability',changes=[Change(role_id=rid,secondary_reports_to=self.root)])
  target=apply_patch(self.roles,proposal);self.assertEqual(compare(self.roles,target)['current']['metrics'],compare(self.roles,target)['proposed']['metrics'])
  self.assertEqual(compare(self.roles,target)['changes'][0]['field'],'secondary_reports_to')
  self.assertEqual(composed(self.roles,target,{'rationale':'Test'}).changes[0].secondary_reports_to,self.root)
  p=self.c.post('/api/scenarios',json={'question':'Add functional reporting','mode':'manual','preview_only':True,'proposal':proposal.model_dump()});self.assertEqual(p.status_code,200,p.text);p=p.json();self.assertTrue(p['pending_id']);a=self.c.post('/api/od/pending/'+p['pending_id'],json={'confirm':True});self.assertEqual(a.status_code,200,a.text)
  for fmt in ('pdf','docx'):
   r=self.c.get('/api/scenarios/'+a.json()['id']+'/export/'+fmt);self.assertEqual(r.status_code,200,r.text[:300])
  for manager in (rid,role['reports_to'],'UNKNOWN'):
   with self.assertRaises(ValueError):apply_patch(self.roles,Proposal(rationale='Invalid',changes=[Change(role_id=rid,secondary_reports_to=manager)]))
  # Descendant as a secondary manager creates a cycle even if primary tree remains valid.
  parent=next(r for r in self.roles if r['reports_to'] and any(x['reports_to']==r['role_id'] for x in self.roles));child=next(x for x in self.roles if x['reports_to']==parent['role_id'])
  with self.assertRaisesRegex(ValueError,'Circular combined'):apply_patch(self.roles,Proposal(rationale='Invalid',changes=[Change(role_id=parent['role_id'],secondary_reports_to=child['role_id'])]))
 def test_revision_position_constraint(self):
  original=apply_patch(self.roles,Proposal(rationale='Add',additions=[NewRole(role_id='EXTRA',job_title='Officer',department='New',reports_to=self.root)]))
  target=apply_patch(original,Proposal(rationale='Rename',changes=[Change(role_id='EXTRA',job_title='Senior Officer')],constraints=Constraints(preserve_position_count=True)))
  p=composed(self.roles,target,{'rationale':'Rename','constraints':{'preserve_position_count':True}}, {'rationale':'Add'});self.assertEqual(p.constraints.exact_positions,len(target));self.assertEqual(apply_patch(self.roles,p),target)
