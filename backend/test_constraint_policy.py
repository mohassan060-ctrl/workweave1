"""Fault injection for model-invented hard limits and genuine user limits."""
import unittest, json
from unittest.mock import patch
import main
import test_draft_first
from redesign import Proposal, Constraints, Change, NewRole, apply_patch
from constraint_policy import explicit_limits,user_constraints
from engine import structure

class ConstraintParsing(unittest.TestCase):
 def test_local_counts_are_not_global(self):
  for text in [test_draft_first.SALES,'Create three departments with exactly two positions each.','Keep Sales position count unchanged.','Flatten the Sales Department so there are no more than three reporting levels.','Have each unit report to one head.','Retain all employees and create nine vacant roles.','Split the department without increasing the organisation\'s total headcount.']:
   self.assertEqual(explicit_limits(text,140),{},text)
 def test_genuine_global_limits(self):
  for text,expected in [('Create an organisation with exactly 149 positions.',{'exact_positions':149}),('No more than 150 positions.',{'max_positions':150}),('Keep the total position count unchanged.',{'exact_positions':140}),('Do not increase the number of positions.',{'max_positions':140}),('No manager has more than eight direct reports.',{'max_span':8}),('No more than five hierarchy levels.',{'max_levels':5})]:
   self.assertEqual(explicit_limits(text,140),expected,text)
 def test_new_target_and_clear(self):
  prior={'exact_positions':140,'max_levels':5}
  self.assertEqual(user_constraints('Set position count to 149.',140,prior).exact_positions,149)
  c=user_constraints('Remove the position count constraint.',140,prior);self.assertIsNone(c.exact_positions);self.assertEqual(c.max_levels,5)

class ConstraintRegression(unittest.TestCase):
 def setUp(self):
  self.fixture=test_draft_first.DraftFirstTests();self.fixture.setUp();self.roles=self.fixture.roles;self.ask=self.fixture.ask;self.c=self.fixture.c
 def tearDown(self):self.fixture.tearDown()
 def test_reported_error_exact_140(self):
  p=self.fixture.sales_patch();p.constraints=Constraints(exact_positions=140,preserve_position_count=True,max_positions=140,max_levels=4,max_span=3)
  with patch('main.request_proposal',return_value=p) as model:
   r=self.ask(test_draft_first.SALES);self.assertEqual(r.status_code,200,r.text);model.assert_called_once()
  d=r.json();self.assertTrue(d['pending_id']);self.assertEqual(len(d['proposed_roles']),149);self.assertEqual(d['proposal']['constraints'],Constraints().model_dump());self.assertEqual(main.get_data()[0],self.roles)
  idx={x['role_id']:x for x in d['proposed_roles']}
  self.assertEqual({r['role_id'] for r in idx.values() if r['reports_to']=='R045'},{'SALES_HEAD_0','SALES_HEAD_1','SALES_HEAD_2'})
  for n in range(3):self.assertEqual({r['role_id'] for r in idx.values() if r['reports_to']==f'SALES_HEAD_{n}'},{f'SALES_UNIT_{n}_1',f'SALES_UNIT_{n}_2'})
  self.assertEqual(sum(r['status']=='occupied' for r in idx.values()),140)
  self.assertEqual(self.c.get('/api/od/pending/'+d['pending_id']).status_code,200)
 def test_explicit_count_enforced_even_if_provider_omits_it(self):
  p=self.fixture.sales_patch()
  with patch('main.request_proposal',return_value=p) as model:
   r=self.ask(test_draft_first.SALES+' Keep the total position count unchanged.');self.assertEqual(r.status_code,422,r.text);self.assertIn('140',r.text);self.assertIn('149',r.text);self.assertEqual(model.call_count,2)
  self.assertEqual(main.get_data()[0],self.roles);self.assertEqual(self.c.get('/api/scenarios').json(),[])
 def test_explicit_target_succeeds(self):
  p=self.fixture.sales_patch();p.constraints=Constraints(exact_positions=140)
  with patch('main.request_proposal',return_value=p):r=self.ask(test_draft_first.SALES+' The total position count must be 149.')
  self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['proposal']['constraints']['exact_positions'],149)
 def test_legacy_false_limit_does_not_block_revision(self):
  with patch('main.request_proposal',return_value=self.fixture.sales_patch()):d=self.ask(test_draft_first.SALES).json()
  with main.connect() as c:
   row=c.execute('SELECT payload FROM od_pending WHERE id=?',(d['pending_id'],)).fetchone();item=json.loads(row[0]);candidate=item['candidate'];candidate.pop('constraint_policy_version',None);candidate['proposal']['constraints']['exact_positions']=149;c.execute('UPDATE od_pending SET payload=? WHERE id=?',(json.dumps(item),d['pending_id']))
  p=Proposal(rationale='Add analyst',additions=[NewRole(role_id='ANALYST',job_title='Sales Analyst',department='Digital Business',reports_to='SALES_UNIT_1_1')],constraints=Constraints(exact_positions=149))
  with patch('main.request_proposal',return_value=p):r=self.ask('Add a Sales Analyst under Digital Business Unit Head 1.',pending_id=d['pending_id'])
  self.assertEqual(r.status_code,200,r.text);self.assertEqual(len(r.json()['proposed_roles']),150);self.assertIsNone(r.json()['proposal']['constraints']['exact_positions'])
 def test_real_explicit_limit_persists_across_revisions(self):
  with patch('main.request_proposal',return_value=self.fixture.sales_patch()):d=self.ask(test_draft_first.SALES+' The total position count must be 149.').json()
  p=Proposal(rationale='Add analyst',additions=[NewRole(role_id='ANALYST',job_title='Sales Analyst',department='Digital Business',reports_to='SALES_UNIT_1_1')])
  with patch('main.request_proposal',return_value=p):r=self.ask('Add a Sales Analyst under Digital Business Unit Head 1.',pending_id=d['pending_id'])
  self.assertEqual(r.status_code,422,r.text)
  with patch('main.request_proposal',return_value=p):r=self.ask('Add a Sales Analyst under Digital Business Unit Head 1. The total position count must be 150.',pending_id=d['pending_id'])
  self.assertEqual(r.status_code,200,r.text);self.assertEqual(len(r.json()['proposed_roles']),150);self.assertEqual(r.json()['proposal']['constraints']['exact_positions'],150)
 def test_malformed_model_limits_ignored_before_schema_validation(self):
  payload=self.fixture.sales_patch().model_dump();payload['constraints']={'exact_positions':0,'invented_cap':-1}
  with patch('redesign.urlopen') as wire:
   wire.return_value.__enter__.return_value.read.return_value=json.dumps({'content':[{'type':'text','text':json.dumps(payload)}]}).encode()
   r=self.ask(test_draft_first.SALES);self.assertEqual(r.status_code,200,r.text);wire.assert_called_once()
  self.assertEqual(len(r.json()['proposed_roles']),149)
 def test_structural_safety_not_removed(self):
  p=Proposal(rationale='Invalid',changes=[Change(role_id='R045',reports_to='R046')],constraints=Constraints(exact_positions=1))
  with patch('main.request_proposal',return_value=p):r=self.ask('Restructure Sales reporting lines.')
  self.assertEqual(r.status_code,422,r.text);self.assertIn('Circular',r.text);self.assertEqual(main.get_data()[0],self.roles)
 def test_local_scope_limit_does_not_block_other_branches(self):
  p=Proposal(rationale='Change Sales reporting',changes=[Change(role_id='R049',reports_to='R045')],constraints=Constraints(max_levels=3))
  with patch('main.request_proposal',return_value=p):r=self.ask('Flatten the Sales Department so there are no more than three reporting levels.')
  self.assertEqual(r.status_code,200,r.text);self.assertIsNone(r.json()['proposal']['constraints']['max_levels'])
