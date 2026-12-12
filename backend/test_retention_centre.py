import unittest,tempfile,io,zipfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from openpyxl import load_workbook
import main,retention_centre as rc
class TestRetentionCentre(unittest.TestCase):
 def setUp(self):
  self.old=main.DB;self.tmp=tempfile.TemporaryDirectory();main.DB=Path(self.tmp.name)/'test.sqlite';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.assertEqual(self.c.post('/api/hr-sample').status_code,200)
 def tearDown(self):main.DB=self.old;self.tmp.cleanup()
 def evidence(self,**q):
  r=self.c.get('/api/retention/centre',params=q);self.assertEqual(r.status_code,200,r.text);return r.json()
 def review(self):
  a=self.evidence();r=self.c.post('/api/retention/reviews',json={'workspace_revision':a['workspace_revision']});self.assertEqual(r.status_code,200,r.text);return r.json()
 def test_sample_history(self):
  a=self.evidence();self.assertTrue(a['synthetic']);self.assertEqual(len(a['trends']),12);self.assertTrue(a['heatmap']);self.assertEqual(a['alerts'],2);self.assertGreater(a['exit_count'],0)
 def test_scope_and_date(self):
  a=self.evidence(department='Sales',start='2025-01-01',end='2025-03-31');self.assertEqual(len(a['trends']),3);self.assertEqual(len(a['heatmap']),1);self.assertEqual(a['current'][0]['department'],'Sales');self.assertTrue(a['exit_small_group']);self.assertEqual(a['breakdowns'],{})
 def test_local_no_api(self):
  with patch('agent.request_advice') as f:
   r=self.c.post('/api/agent/ask',json={'question':'Show quarterly retention','context':'retention','consent':True});self.assertEqual(r.status_code,200);self.assertEqual(r.json()['route'],'local');self.assertFalse(r.json()['api_used']);f.assert_not_called()
 def test_history_import_and_clear(self):
  raw=self.c.get('/api/retention/sample-history.xlsx').content;draft=self.c.post('/api/data/import-preview',files={'file':('history.xlsx',raw)}).json();self.assertGreater(draft['historical_preview']['periods'],0);self.assertEqual(self.c.post('/api/data/drafts/'+draft['id']+'/apply',json={'confirm':True}).status_code,200);self.assertEqual(len(self.evidence()['trends']),12);self.assertNotIn('employee_id',str(main.get_history()['exits']));raw=(main.ROOT/'sample_data'/'WorkWeave_sample.xlsx').read_bytes();self.assertEqual(self.c.post('/api/import?confirm=true',files={'file':('plain.xlsx',raw)}).status_code,200);self.assertEqual(self.evidence()['trends'],[])
 def test_overlap_rejected(self):
  raw=self.c.get('/api/retention/sample-history.xlsx').content;w=load_workbook(io.BytesIO(raw));s=w['Retention History'];s.append([c.value for c in s[2]]);b=io.BytesIO();w.save(b);r=self.c.post('/api/data/import-preview',files={'file':('bad.xlsx',b.getvalue())});self.assertEqual(r.status_code,422);self.assertEqual(len(self.evidence()['trends']),12)
 def test_approval_and_exports(self):
  p=self.review();self.assertEqual(p['actions'],[]);url='/api/retention/reviews/'+p['id'];actions=[{'department':'Sales','action':'Management-entered review action','status':'Approved'}];body={'revision':1,'actions':actions,'confirm':True};self.assertEqual(self.c.put(url,json=body).status_code,422);actions[0].update(owner='HR lead',review_date='2027-01-01',success_measure='Review completed');self.assertEqual(self.c.put(url,json={**body,'confirm':False}).status_code,403);r=self.c.put(url,json=body);self.assertEqual(r.status_code,200,r.text);self.assertEqual(self.c.put(url,json=body).status_code,409);self.assertIn('HR lead',self.c.get(url+'/report').text);self.assertIn('word/document.xml',zipfile.ZipFile(io.BytesIO(self.c.get(url+'/word').content)).namelist());self.assertIn('Quarterly heatmap',load_workbook(io.BytesIO(self.c.get(url+'/evidence').content)).sheetnames)
 def test_no_implicit_od_change(self):
  before=self.c.get('/api/workspace').json()['workspace_hash'];self.review();self.assertEqual(before,self.c.get('/api/workspace').json()['workspace_hash'])
 def test_cloud_privacy(self):
  a=self.evidence(department='Sales');e=rc.cloud_evidence(a);self.assertNotIn('feedback_themes',str(e));self.assertNotIn('hire_date',str(e));self.assertEqual(e['exit_composition'],{})
 def test_missing_quarter(self):
  a=self.evidence(department='Sales',start='2025-02-01',end='2025-03-31');self.assertIsNone(a['heatmap'][0]['retention'])
