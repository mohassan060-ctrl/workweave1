import tempfile, unittest
from pathlib import Path
from fastapi.testclient import TestClient
import main

class OptionTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample').raise_for_status()
 def tearDown(self):main.DB=self.old;self.tmp.cleanup()
 def test_fork_compare_cost(self):
  original=self.c.post('/api/od/canvas-edit',json={'kind':'department','name':'Comms','manager_id':'R001','confirm':True});self.assertEqual(original.status_code,200,original.text);s=original.json();url='/api/scenarios/'+s['id'];before=self.c.get('/api/workspace').json()['workspace_hash']
  r=self.c.post(url+'/fork',json={'revision':s['revision'],'title':'Alternative'});self.assertEqual(r.status_code,200,r.text);a=r.json();self.assertNotEqual(a['id'],s['id']);self.assertEqual(a['status'],'Draft');self.assertEqual(a['proposed_roles'],s['proposed_roles']);self.assertEqual(a['forked_from'],s['id']);self.assertIn('review_signals',a)
  r=self.c.post('/api/od/canvas-edit',json={'kind':'department','name':'Research','manager_id':'R001','scenario_id':a['id'],'revision':a['revision'],'confirm':True});self.assertEqual(r.status_code,200,r.text);a=r.json()
  r=self.c.get(url+'/compare/'+a['id']);self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['baseline']['positions'],140);self.assertEqual(r.json()['selected']['positions'],141);self.assertEqual(r.json()['alternative']['positions'],142)
  r=self.c.post('/api/scenarios/'+a['id']+'/cost-estimate',json={'revision':a['revision'],'monthly':100,'one_off':50});self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['first_year'],2500)
  self.assertEqual(self.c.get(url).json()['proposed_roles'],s['proposed_roles']);self.assertEqual(self.c.get('/api/workspace').json()['workspace_hash'],before)
  self.assertEqual(self.c.post(url+'/fork',json={'revision':0,'title':'Stale'}).status_code,409);self.assertEqual(self.c.post(url+'/cost-estimate',json={'revision':s['revision'],'monthly':-1,'one_off':0}).status_code,422)
if __name__=='__main__':unittest.main()
