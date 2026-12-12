import unittest, tempfile
from pathlib import Path
from copy import deepcopy
from fastapi.testclient import TestClient
import main
from engine import parse_workbook,structure,retention,answer
SAMPLE=Path(__file__).resolve().parent.parent/'sample_data'/'WorkWeave_sample.xlsx'
class TestEngine(unittest.TestCase):
    def setUp(self): self.roles,self.ret=parse_workbook(SAMPLE.read_bytes());self.s=structure(self.roles)
    def test_sample(self):
        self.assertTrue(self.s['valid']); self.assertEqual(self.s['metrics']['headcount'],140);self.assertEqual(self.s['metrics']['levels'],4);self.assertEqual(self.s['roles'][0]['span'],8)
    def test_missing_manager(self):
        r=deepcopy(self.roles);r[1]['reports_to']='MISSING';self.assertFalse(structure(r)['valid'])
    def test_missing_reporting_line(self):
        r=deepcopy(self.roles);r[1]['reports_to']='';self.assertFalse(structure(r)['valid'])
    def test_cycle(self):
        r=deepcopy(self.roles);r[1]['reports_to']=r[1]['role_id'];self.assertFalse(structure(r)['valid'])
    def test_duplicate(self):
        r=deepcopy(self.roles);r[1]['role_id']=r[0]['role_id'];self.assertFalse(structure(r)['valid'])
    def test_vacancy(self):
        r=deepcopy(self.roles);r[1]['status']='vacant';self.assertEqual(structure(r)['metrics']['headcount'],139)
    def test_retention(self):
        rows=retention(self.ret); self.assertEqual([r['department'] for r in rows if r['alert']],['Sales','Operations']);self.assertIsNone(next(r for r in rows if r['department']=='Legal')['retention'])
    def test_threshold_boundary(self):
        r=retention([{'department':'A','opening_headcount':20,'closing_headcount':20,'leavers':3}])[0]; self.assertEqual(r['retention'],85);self.assertFalse(r['alert'])
    def test_questions(self):
        r=retention(self.ret);self.assertIn('18 people',answer('How many people work in Marketing?',self.s,r)['answer']);self.assertEqual(len(answer('Who reports to R001?',self.s,r)['rows']),8);self.assertEqual(answer('Which department has the most employees?',self.s,r)['rows'][0]['department'],'Operations')
    def test_api(self):
        original=main.DB
        try:
            with tempfile.TemporaryDirectory() as d:
                main.DB=Path(d)/'test.sqlite3';c=TestClient(main.app,base_url="http://127.0.0.1:8000")
                self.assertEqual(c.get('/').status_code,200);self.assertEqual(c.get('/api/workspace').status_code,404)
                self.assertEqual(c.post('/api/sample').status_code,200);self.assertEqual(c.get('/api/workspace').json()['structure']['metrics']['headcount'],140)
                self.assertEqual(c.post('/api/import',files={'file':('bad.xlsx',b'invalid')}).status_code,422);self.assertEqual(c.get('/api/workspace').json()['structure']['metrics']['headcount'],140)
                self.assertIn('18 people',c.post('/api/ask',json={'question':'How many people work in Marketing?'}).json()['answer'])
        finally: main.DB=original
if __name__=='__main__':unittest.main(verbosity=2)
