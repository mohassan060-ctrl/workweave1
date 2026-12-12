import tempfile, unittest
from pathlib import Path
from fastapi.testclient import TestClient
import main

class CrossWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.sqlite3';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/sample')
    def tearDown(self):main.DB=self.old;self.tmp.cleanup()
    def create(self,module='unified'):return self.c.post('/api/conversations',json={'module':module}).json()
    def add(self,p,scope,**kw):return self.c.post('/api/conversations/'+p['id']+'/turns',json={'revision':p['revision'],'turn':{'question':'Review HR data','answer':'Local evidence','scope':scope,**kw}})
    def test_shared_thread_and_legacy_preserved(self):
        old=self.create('od');old=self.add(old,'od').json();p=self.create()
        for scope in ['od','retention','workforce','general']:
            r=self.add(p,scope);self.assertEqual(r.status_code,200,r.text);p=r.json()
        self.assertEqual([t['scope'] for t in p['turns']],['od','retention','workforce','general'])
        self.assertEqual(len(self.c.get('/api/conversations?module=unified').json()),2)
        r=self.c.post('/api/conversations/'+old['id']+'/unify',json={'title':old['title'],'revision':old['revision']});self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['turns'],old['turns']);self.assertEqual(self.add(r.json(),'retention').status_code,200)
    def test_scope_and_revision_guards(self):
        p=self.create();self.assertEqual(self.add(p,'general',scenario_id='missing').status_code,422)
        self.assertEqual(self.add(p,'workforce',pending_id='missing').status_code,422)
        r=self.add(p,'general').json();self.assertEqual(self.add(p,'retention').status_code,409)
        self.assertEqual(self.c.post('/api/conversations/'+p['id']+'/apply-advice',json={'revision':r['revision'],'consent':True}).status_code,409)
        self.assertEqual(self.c.post('/api/conversations/'+p['id']+'/retention-report',json={'revision':r['revision'],'turn_index':0}).status_code,422)
