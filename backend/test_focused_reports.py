import json,unittest,io
from unittest.mock import patch
from PIL import Image
from focused_reports import differences,focus_ids,focused_blocks,ai_evidence,restore_labels
from test_report_editor import EditorTests

class FocusTests(unittest.TestCase):
 def test_add_move_remove(self):
  def r(k,p,title):return dict(role_id=k,reports_to=p,job_title=title,department='Confidential unit',depth=1,span=0)
  b={'roles':[r('root','','CEO'),r('m','root','Manager'),r('x','m','Private position'),r('y','m','Old vacancy'),r('unrelated','root','Unrelated')]}
  a={'roles':[r('root','','CEO'),r('m','root','Manager'),r('x','root','Private position'),r('z','m','New role'),r('unrelated','root','Unrelated')]}
  bi,ai,changed=differences(b,a);self.assertEqual(changed,{'x','y','z'});self.assertNotIn('unrelated',focus_ids(bi,ai,changed));self.assertTrue(all(Image.open(io.BytesIO(x[2])).format=='PNG' for x in focused_blocks(b,a)))
 def test_masked_generation(self):
  fixture=EditorTests();fixture.setUp()
  try:
   c=fixture.c
   p=c.post('/api/scenarios',json={'question':'Split Marketing','mode':'demo'}).json()
   d=c.post('/api/executive-drafts',json={'module':'od','scenario_id':p['id'],'scenario_revision':p['revision']}).json();self.assertTrue(d['figures']);u='/api/executive-drafts/'+d['id']+'/generate';self.assertEqual(c.post(u,json={}).status_code,403)
   with patch('agent.request_advice',return_value={'summary':'## Executive summary\nReview the proposed change.'}) as ai:
    self.assertEqual(c.post(u,json={'consent':True}).status_code,200);ev=ai.call_args.args[2];serialized=json.dumps(ev);self.assertNotIn('Communications',serialized);self.assertNotIn('Marketing',serialized);self.assertNotIn('R029',serialized);self.assertTrue(ev['changes'])
   a=c.get('/api/retention/centre').json();d=c.post('/api/executive-drafts',json={'module':'retention','workspace_revision':a['workspace_revision']}).json();u='/api/executive-drafts/'+d['id']+'/generate'
   with patch('agent.request_advice',return_value={'summary':'## Executive summary\nReview retention priorities.'}) as ai:
    self.assertEqual(c.post(u,json={'consent':True}).status_code,200);ev=ai.call_args.args[2];self.assertNotIn('Sales',json.dumps(ev));self.assertTrue(all(r['average_headcount']>=10 for r in ev['units']))
  finally:fixture.tearDown()
