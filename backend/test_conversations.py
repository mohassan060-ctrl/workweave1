import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import main

class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.original=main.DB;main.DB=Path(self.tmp.name)/'test.sqlite3';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/sample')
    def tearDown(self):main.DB=self.original;self.tmp.cleanup()
    def create(self,module='od'):
        r=self.c.post('/api/conversations',json={'module':module});self.assertEqual(r.status_code,200);return r.json()
    def add(self,p,**kw):
        t={'question':'How many people work in Marketing?','answer':'18 people. Local calculation.','scope':p['module'] if p['module']!='ask' else 'general','focus_key':'a',**kw};return self.c.post('/api/conversations/'+p['id']+'/turns',json={'revision':p['revision'],'turn':t})
    def test_persistence_and_module_separation(self):
        p=self.create();a=self.add(p).json();self.create('retention');fresh=TestClient(main.app,base_url='http://localhost:8000');rows=fresh.get('/api/conversations?module=od').json();self.assertEqual(len(rows),1);self.assertEqual(rows[0]['turn_count'],1);self.assertIn('Marketing',rows[0]['title']);self.assertEqual(fresh.get('/api/conversations/'+p['id']).json(),a);self.assertEqual(len(fresh.get('/api/conversations?module=retention').json()),1)
    def test_rename_delete_and_revision(self):
        p=self.create();url='/api/conversations/'+p['id'];a=self.add(p).json();self.assertEqual(self.add(p).status_code,409);r=self.c.put(url+'/title',json={'title':'Design meeting','revision':a['revision']});self.assertEqual(r.json()['title'],'Design meeting');self.assertEqual(self.c.delete(url).status_code,200);self.assertEqual(self.c.get(url).status_code,404)
    def test_archived_on_data_change(self):
        p=self.add(self.create()).json();self.assertFalse(p['archived']);with_change=main.get_data()[0];with_change[0]['job_title']='Managing Director';
        with main.connect() as c:c.execute('UPDATE workspace SET roles=? WHERE id=1',(json.dumps(with_change),))
        self.assertTrue(self.c.get('/api/conversations/'+p['id']).json()['archived']);self.assertEqual(self.add(p).status_code,409);self.assertFalse(self.create()['archived'])
    def test_module_validation_and_secret_redaction(self):
        p=self.create();self.assertEqual(self.add(p,scope='retention').status_code,422);self.assertEqual(self.add(p,scenario_id='not-found').status_code,422);key='sk-ant-'+('A'*35);r=self.add(p,question='HR question '+key,answer='<script>plain text</script> '+key).json();self.assertNotIn(key,json.dumps(r));self.assertIn('[credential redacted]',r['turns'][0]['answer']);self.assertIn('<script>',r['turns'][0]['answer'])
    def test_conversation_operations_never_use_ai(self):
        with patch('agent.call',create=True) as mock:
            p=self.create();self.add(p);self.c.get('/api/conversations?module=od');mock.assert_not_called()
        r=self.c.post('/api/agent/ask',json={'question':'HR '+('sk-ant-'+'A'*35),'context':'od','consent':True});self.assertEqual(r.status_code,422);self.assertNotIn('A'*35,r.text)
    def test_review_link_and_deletion_preserves_review(self):
        p=self.create('retention');a=self.c.get('/api/retention/centre').json();r=self.c.post('/api/retention/reviews',json={'workspace_revision':a['workspace_revision']}).json();url='/api/conversations/'+p['id'];linked=self.c.post(url+'/review',json={'revision':p['revision'],'review_id':r['id']}).json();self.assertEqual(linked['review_ids'],[r['id']]);self.c.delete(url);self.assertEqual(self.c.get('/api/retention/reviews/'+r['id']).status_code,200)
    def test_scenario_link(self):
        p=self.create();r=self.c.post('/api/scenarios',json={'question':'Split Marketing into Marketing and Communications','mode':'demo'});self.assertEqual(r.status_code,200);sid=r.json()['id'];linked=self.add(p,scenario_id=sid).json();self.assertEqual(linked['turns'][0]['scenario_id'],sid);self.c.delete('/api/conversations/'+p['id']);self.assertEqual(self.c.get('/api/scenarios/'+sid).status_code,200)
