import unittest
from unittest.mock import patch
from test_report_editor import EditorTests
from focused_reports import structural_summary
class ScenarioSummaryTests(unittest.TestCase):
 def test_split(self):
  def r(k,d):return dict(role_id=k,department=d,job_title='Manager')
  self.assertIn('restructure Marketing into Communications and Marketing',structural_summary({'roles':[r('1','Marketing'),r('2','Marketing')]},{'roles':[r('1','Marketing'),r('2','Communications')]}))
 def test_ai_cannot_omit_opening(self):
  x=EditorTests();x.setUp()
  try:
   p=x.c.post('/api/scenarios',json={'question':'Split Marketing','mode':'demo'}).json();d=x.c.post('/api/executive-drafts',json={'module':'od','scenario_id':p['id'],'scenario_revision':p['revision']}).json()
   self.assertIn('restructure Marketing into Communications and Marketing',d['text'])
   with patch('agent.request_advice',return_value={'summary':'## Executive summary\nManagement should review the design.'}):
    res=x.c.post('/api/executive-drafts/'+d['id']+'/generate',json={'consent':True});self.assertEqual(res.status_code,200);self.assertIn('restructure Marketing into Communications and Marketing',res.json()['text']);self.assertIn('Management should review',res.json()['text'])
  finally:x.tearDown()
