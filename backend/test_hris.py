import unittest,tempfile
from io import BytesIO
from pathlib import Path
from datetime import date
from openpyxl import Workbook
from fastapi.testclient import TestClient
import main
from hris import parse_hris,analytics,template,design_analysis,workforce_answer
from engine import parse_workbook,structure

def book(rows,header=None):
    w=Workbook();s=w.active;s.title='Employee Master';s.append(header or ['Employee Number','Designation','Department','Manager Employee ID','Position ID','Employment Status','FTE','Joining Date','Employee Name']);
    for row in rows:s.append(row)
    b=BytesIO();w.save(b);return b.getvalue()
class HRIS(unittest.TestCase):
    def sample(self):
        return book([['E1','CEO','Executive','','P1','Active',1,date(2020,1,1),'PRIVATE NAME'],['E2','Analyst','Finance','E1','P2','On Leave',.5,date(2024,1,1),'SECRET NAME'],['E3','Former','Finance','E1','P3','Terminated',1,date(2020,1,1),'FORMER NAME']])
    def test_roster(self):
        r,t=parse_hris(self.sample());self.assertEqual(len(r),2);self.assertEqual(r[1]['reports_to'],'P1');self.assertEqual(r[1]['employee_name'],'SECRET NAME');a=analytics(r,date(2026,1,1));self.assertEqual(a['fte'],1.5);self.assertEqual(a['excluded_records'],1);self.assertEqual(a['tenure_coverage'],2);self.assertEqual(structure(r)['metrics']['headcount'],2)
    def test_missing_fte(self):
        r,_=parse_hris(book([['E1','CEO','Exec','','P1','Active',None,None,'Ignored']]));self.assertIsNone(analytics(r)['fte']);self.assertEqual(analytics(r)['fte_coverage'],0)
    def test_manager_missing(self):
        with self.assertRaisesRegex(ValueError,'manager ID'):parse_hris(book([['E1','CEO','Exec','E9','P1','Active',1,None,'Ignored']]))
    def test_duplicate_positions(self):
        with self.assertRaisesRegex(ValueError,'Multiple employees'):parse_hris(book([['E1','CEO','Exec','','P1','Active',1,None,''],['E2','Staff','Exec','E1','P1','Active',1,None,'']]))
    def test_invalid_fte(self):
        with self.assertRaisesRegex(ValueError,'FTE'):parse_hris(book([['E1','CEO','Exec','','P1','Active',2,None,'']]))
    def test_roundtrip_sample(self):
        r,t=parse_workbook((main.ROOT/'sample_data'/'WorkWeave_sample.xlsx').read_bytes());a,b=parse_hris(template(r,t));s=structure(a);self.assertTrue(s['valid']);self.assertEqual(s['metrics']['headcount'],140);self.assertEqual(s['metrics']['levels'],4);self.assertEqual(len([x for x in b if not x.get("sub_department")]),len(t));self.assertEqual(analytics(a)['fte'],140);self.assertEqual(sum(x['positions'] for x in design_analysis(s)['layers']),140)
    def test_questions(self):
        r,_=parse_hris(self.sample());self.assertIn('0.5 FTE',workforce_answer('FTE in Finance',r)['answer']);self.assertIn('No matching department',workforce_answer('FTE in Sales',r)['answer']);self.assertIsNone(workforce_answer('headcount',r))
    def test_api(self):
        old=main.DB
        try:
            with tempfile.TemporaryDirectory() as tmp:
                main.DB=Path(tmp)/'t.db';c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.assertEqual(c.post('/api/hr-sample').status_code,200);self.assertEqual(c.get('/api/workspace').json()['hr']['fte'],140);self.assertEqual(c.get('/api/hr-template.xlsx').status_code,200);self.assertEqual(c.post('/api/scenarios',json={'question':'Split Marketing','mode':'demo'}).status_code,200);self.assertEqual(c.post('/api/import?confirm=true',files={'file':('hr.xlsx',self.sample())}).status_code,200);self.assertEqual(c.get('/api/workspace').json()['hr']['headcount'],2);self.assertEqual(c.post('/api/ai/ask',json={'question':'Total FTE','consent':True}).json()['route'],'local')
        finally:main.DB=old
