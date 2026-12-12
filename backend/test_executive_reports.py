import io,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from docx import Document
import main

class ExecutiveReportTests(unittest.TestCase):
    def setUp(self):
        self.old=main.DB;self.tmp=tempfile.TemporaryDirectory();main.DB=Path(self.tmp.name)/'test.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.assertEqual(self.c.post('/api/hr-sample').status_code,200)
    def tearDown(self):main.DB=self.old;self.tmp.cleanup()
    def test_validation(self):
        r=self.c.get('/api/validation/workbook',params={'low':2,'high':8,'threshold':90});self.assertEqual(r.status_code,200);w=load_workbook(io.BytesIO(r.content));self.assertEqual(w['Read me']['B3'].value,2);self.assertEqual(w['Read me']['B5'].value,90);s=w['Current roles'];self.assertEqual(s.max_row,141);self.assertTrue(s['F2'].value.startswith('=SUMPRODUCT'));self.assertEqual(s['E2'].value,'=1');self.assertIn('N/A',str(w['Department retention']['H2'].value));self.assertTrue(w.calculation.fullCalcOnLoad)
    def test_od_exports(self):
        p=self.c.post('/api/scenarios',json={'question':'Split Marketing','mode':'demo'}).json();u='/api/scenarios/'+p['id'];self.assertEqual(self.c.get(u+'/export/pdf').status_code,200);self.assertIn('Draft', ' '.join(x.text for x in Document(io.BytesIO(self.c.get(u+'/export/docx').content)).paragraphs));self.assertEqual(self.c.get(u+'/export/xlsx').status_code,200);self.assertEqual(self.c.post(u+'/decision',json={'status':'Accepted','action':'Review draft','owner':'HR Director','review_date':'2027-01-01'}).status_code,200)
        with patch('agent.request_advice') as ai,patch('main.request_proposal') as redesign:
            pdf=self.c.get(u+'/export/pdf');self.assertEqual(pdf.status_code,200);self.assertTrue(pdf.content.startswith(b'%PDF'));word=self.c.get(u+'/export/docx');self.assertEqual(word.status_code,200);d=Document(io.BytesIO(word.content));self.assertGreaterEqual(len(d.inline_shapes),2);self.assertEqual(round(d.sections[0].page_width.mm),210);self.assertEqual(round(d.sections[0].page_height.mm),297);self.assertIn("Expected benefits", " ".join(x.text for x in d.paragraphs));self.assertIn("Structural impact", " ".join(x.text for x in d.paragraphs));self.assertIn('Design', ' '.join(p.text for p in d.paragraphs).title());ai.assert_not_called();redesign.assert_not_called()
        self.assertEqual(self.c.get('/api/workspace').json()['structure']['metrics']['headcount'],140)
    def test_retention_exports(self):
        a=self.c.get('/api/retention/centre').json();p=self.c.post('/api/retention/reviews',json={'workspace_revision':a['workspace_revision']}).json();u='/api/retention/reviews/'+p['id'];self.assertFalse(p['actions']);
        with patch('agent.request_advice') as ai:
            pdf=self.c.get(u+'/export/pdf');self.assertEqual(pdf.status_code,200);self.assertTrue(pdf.content.startswith(b'%PDF'));d=Document(io.BytesIO(self.c.get(u+'/export/docx').content));self.assertGreater(len(d.inline_shapes),4);self.assertEqual(round(d.sections[0].page_width.mm),210);self.assertEqual(round(d.sections[0].page_height.mm),297);self.assertIn('No AI analysis saved',' '.join(p.text for p in d.paragraphs));w=load_workbook(io.BytesIO(self.c.get(u+'/export/xlsx').content));self.assertIn('Selected retention',w.sheetnames);ai.assert_not_called()
    def test_executive_brief_order(self):
        p=self.c.post('/api/scenarios',json={'question':'Split Marketing','mode':'demo'}).json();u='/api/scenarios/'+p['id']
        d=Document(io.BytesIO(self.c.get(u+'/export/docx').content));h=[x.text for x in d.paragraphs if x.style.name=='Heading 1'];self.assertEqual(h[:4],['Executive summary','Decision for management','Purpose','Expected benefits and design rationale']);self.assertLess(next(i for i,x in enumerate(h) if x.startswith('Before and after')),h.index('Structural impact - whole organisation'));self.assertLess(h.index('Analysis and implications for HR'),h.index('Supporting detail | Role changes'))
        a=self.c.get('/api/retention/centre').json();r=self.c.post('/api/retention/reviews',json={'workspace_revision':a['workspace_revision']}).json();d=Document(io.BytesIO(self.c.get('/api/retention/reviews/'+r['id']+'/export/docx').content));text=[x.text for x in d.paragraphs];self.assertLess(text.index('Priority areas for management attention'),text.index('Supporting evidence'));self.assertLess(text.index('Recommended interventions'),text.index('Supporting evidence'))
    def test_no_change_report_unavailable(self):
        p=self.c.post('/api/scenarios',json={'question':'Split Marketing','mode':'demo'}).json();u='/api/scenarios/'+p['id']
        response=self.c.put(u,json={'revision':p['revision'],'proposal':{'rationale':'No changes after review','changes':[],'additions':[]}})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(self.c.get(u+'/export/pdf').status_code,409)
        self.assertEqual(self.c.get(u+'/export/docx').status_code,409)
    def test_literal_formula_injection(self):
        from verification import workbook
        from engine import structure
        roles=[{'role_id':'=1+1','reports_to':'','job_title':'test','department':'=2+2','status':'occupied'}];w=load_workbook(io.BytesIO(workbook([('Current roles',structure(roles))])));self.assertEqual(w['Current roles']['A2'].data_type,'s');self.assertEqual(w['Current roles']['C2'].data_type,'s')
