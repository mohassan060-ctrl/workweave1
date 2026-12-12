import io,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from docx import Document
import main

class EditorTests(unittest.TestCase):
 def setUp(self):
  self.old=main.DB;self.tmp=tempfile.TemporaryDirectory();main.DB=Path(self.tmp.name)/'test.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.assertEqual(self.c.post('/api/hr-sample').status_code,200)
 def tearDown(self):main.DB=self.old;self.tmp.cleanup()
 def test_reports(self):
  a=self.c.get('/api/retention/centre').json()
  for req in [{'module':'od'},{'module':'retention','workspace_revision':a['workspace_revision']}]:
   r=self.c.post('/api/executive-drafts',json=req);self.assertEqual(r.status_code,200,r.text);d=r.json();self.assertIn('Executive summary',d['text']);u='/api/executive-drafts/'+d['id'];edit={'title':'Edited title','text':'## Executive summary\nManually revised narrative.\n\nSecond paragraph.'};
   w=self.c.post(u+'/export/docx',json=edit);self.assertEqual(w.status_code,200,w.text[:300] if w.status_code!=200 else '');doc=Document(io.BytesIO(w.content));self.assertIn('Manually revised narrative.',[p.text for p in doc.paragraphs]);self.assertGreater(len(doc.inline_shapes),0)
   pdf=self.c.post(u+'/export/pdf',json=edit);self.assertEqual(pdf.status_code,200);self.assertTrue(pdf.content.startswith(b'%PDF'))
   self.assertEqual(self.c.post(u+'/revise',json={**edit,'instruction':'Shorten'}).status_code,403)
   with patch('agent.request_advice',return_value={'summary':'## Summary\nRevised draft.'}) as ai:
    r=self.c.post(u+'/revise',json={**edit,'instruction':'Shorten','consent':True});self.assertEqual(r.status_code,200,r.text);self.assertIn('Revised draft',r.json()['text']);ai.assert_called_once()
  self.assertEqual(self.c.get('/api/workspace').json()['structure']['metrics']['headcount'],140)
 def test_scenario(self):
  p=self.c.post('/api/scenarios',json={'question':'Split Marketing','mode':'demo'}).json();r=self.c.post('/api/executive-drafts',json={'module':'od','scenario_id':p['id'],'scenario_revision':p['revision']});self.assertEqual(r.status_code,200,r.text);self.assertIn('Executive summary',r.json()['text'])
