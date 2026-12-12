"""Regression coverage: direct drafts, best-fit assumptions and pre-approval revisions.
Provider outputs are simulated; no external API or credentials required.
"""
import os,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main
from redesign import Proposal,NewRole,Change,ChangeReason

SALES='Revamp the Sales Department by introducing three departments: Islamic Business, Digital Business and Conventional Business. Each department should have a Department Head and two Unit Heads reporting to their respective Department Head. All three Department Heads should report directly to the Head of Sales. Update the organisational structure and reporting lines accordingly.'
class DraftFirstTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample');self.roles=main.get_data()[0];self.env=patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'});self.env.start()
 def tearDown(self):self.env.stop();main.DB=self.old;self.tmp.cleanup()
 def sales_patch(self):
  additions=[];changes=[]
  # Test fixture only: one existing team is provisionally placed in each new line; no incumbents assigned to new vacancies.
  for n,name in enumerate(('Islamic Business','Digital Business','Conventional Business')):
   head=f'SALES_HEAD_{n}';additions.append(NewRole(role_id=head,job_title='Head of '+name,department=name,reports_to='R045'))
   for i in (1,2):additions.append(NewRole(role_id=f'SALES_UNIT_{n}_{i}',job_title=f'{name} Unit Head {i}',department=name,sub_department=f'Unit {i}',reports_to=head))
   manager=f'R{46+n:03d}'
   changes.append(Change(role_id=manager,reports_to=f'SALES_UNIT_{n}_1',department=name,sub_department='Unit 1'))
   changes.extend(Change(role_id=r['role_id'],department=name,sub_department='Unit 1') for r in self.roles if r['reports_to']==manager)
  return Proposal(rationale='Created the three business lines and six unit heads. Existing teams provisionally distributed, new positions vacant.',additions=additions,changes=changes,findings=['Three existing Sales teams'],criteria=['Preserve occupied positions; honour requested reporting lines'],limitations=['Provisional team mapping; business-line mandates not supplied.'],change_reasons=[ChangeReason(role_id=r.role_id,reason='Requested hierarchy or provisional team mapping',implementation='Review before implementation') for r in additions+changes])
 def ask(self,question,**kw):
  return self.c.post('/api/agent/ask',json={'question':question,'context':'od','consent':True,'ai_first':True,**kw})
 def test_exact_sales_direct_and_view_without_approval(self):
  with patch('agent.request_advice') as advisory,patch('main.request_proposal',return_value=self.sales_patch()) as generator:
   r=self.ask(SALES);self.assertEqual(r.status_code,200,r.text);d=r.json();generator.assert_called_once();advisory.assert_not_called()
  self.assertEqual(d['route'],'scenario_preview');self.assertTrue(d['pending_id']);idx={r['role_id']:r for r in d['proposed_roles']};self.assertEqual({r['role_id'] for r in idx.values() if r['reports_to']=='R045'},{'SALES_HEAD_0','SALES_HEAD_1','SALES_HEAD_2'})
  for n in range(3):self.assertEqual({r['role_id'] for r in idx.values() if r['reports_to']==f'SALES_HEAD_{n}'},{f'SALES_UNIT_{n}_1',f'SALES_UNIT_{n}_2'})
  self.assertEqual(sum(r['status']=='occupied' for r in idx.values()),140);self.assertEqual(sum(r['status']=='vacant' for r in idx.values()),9)
  self.assertEqual(self.c.get('/api/od/pending/'+d['pending_id']).status_code,200);self.assertEqual(self.c.get('/api/scenarios').json(),[]);self.assertEqual(main.get_data()[0],self.roles)
 def test_delegated_followup_uses_original_request(self):
  with patch('agent.request_advice') as advisory,patch('main.request_proposal',return_value=self.sales_patch()) as generator:
   r=self.ask('Do whatever you think is the best fit for my current structure',history=[SALES]);self.assertEqual(r.status_code,200,r.text);self.assertTrue(r.json()['pending_id']);self.assertIn('Islamic Business',generator.call_args.args[0]);self.assertIn('best fit',generator.call_args.args[0]);advisory.assert_not_called()
 def test_revise_unconfirmed_preview(self):
  with patch('main.request_proposal',return_value=self.sales_patch()):d=self.ask(SALES).json()
  rev=Proposal(rationale='Renamed the Islamic unit.',changes=[Change(role_id='SALES_UNIT_0_1',job_title='Islamic Business Partnerships Unit Head')])
  with patch('agent.request_advice') as advisory,patch('main.request_proposal',return_value=rev) as generator:
   r=self.ask('Rename Islamic Business Unit Head 1 to Islamic Business Partnerships Unit Head',pending_id=d['pending_id']);self.assertEqual(r.status_code,200,r.text);advisory.assert_not_called();self.assertTrue(any(x['role_id']=='SALES_UNIT_0_1' for x in generator.call_args.args[1]))
  new=r.json();self.assertEqual(new['pending_id'],d['pending_id']);self.assertEqual(next(x['job_title'] for x in new['proposed_roles'] if x['role_id']=='SALES_UNIT_0_1'),'Islamic Business Partnerships Unit Head');self.assertEqual(len(new['proposed_roles']),149);self.assertEqual(main.get_data()[0],self.roles);self.assertEqual(self.c.get('/api/scenarios').json(),[])
  saved=self.c.post('/api/od/pending/'+new['pending_id'],json={'confirm':True});self.assertEqual(saved.status_code,200,saved.text);self.assertEqual(saved.json()['proposed_roles'],new['proposed_roles'])
 def test_route_catalogue(self):
  direct=['Need to create an Analytics department under the CEO','Split Marketing into two divisions','Merge Finance and Operations','Rename Marketing to Growth','Move Communications under CEO','Add two team leads to Sales','Remove the vacant position in Finance','Centralise payroll in shared services','Flatten the management layers','Create a matrix reporting model','Decentralise the regional offices','Revamp Sales','Create a proposed organisational chart','Redesign Sales to improve retention']
  advisory=['How should we redesign Sales?','What are the options for Marketing?','Explain reporting lines','Create a report on Sales retention','What is span of control?','Who won World War II?','Reduce turnover in Sales','Analyse current structure']
  for text in direct:
   with self.subTest(text=text):self.assertIsNotNone(main.direct_design_brief(main.Advisory(question=text,context='od'),self.roles))
  for text in advisory:
   with self.subTest(text=text):self.assertIsNone(main.direct_design_brief(main.Advisory(question=text,context='od'),self.roles))
 def test_bounded_refusal_repair(self):
  refusal=Proposal(rationale='Please confirm strategic intent and staff allocation before creating a proposal.')
  with patch('main.request_proposal',side_effect=[refusal,self.sales_patch()]) as generator,patch('agent.request_advice') as advisory:
   r=self.ask(SALES);self.assertEqual(r.status_code,200,r.text);self.assertTrue(r.json()['pending_id']);self.assertEqual(generator.call_count,2);self.assertIn('reversible structural preview',generator.call_args.args[0]);advisory.assert_not_called()
 def test_pure_advice_stays_advice(self):
  with patch('agent.request_advice',return_value={'summary':'Review the available options.','findings':[],'recommendations':[],'limitations':[]}) as advisory,patch('main.request_proposal') as gen:
   r=self.ask('How should we redesign Sales?');self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['route'],'ai');advisory.assert_called_once();gen.assert_not_called()
