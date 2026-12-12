import os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
import main
from engine import parse_workbook, structure, retention
from ai_query import Plan, execute, request_plan

class TestAI(unittest.TestCase):
    def setUp(self):
        sample=Path(__file__).resolve().parent.parent/'sample_data'/'WorkWeave_sample.xlsx'
        self.raw=sample.read_bytes(); roles,ret=parse_workbook(self.raw); self.s=structure(roles); self.r=retention(ret)
    def test_compare(self):
        a=execute(Plan(operation='headcount',departments=['Marketing','Finance']),self.s,self.r)
        self.assertIn('33',a['answer']); self.assertEqual(len(a['rows']),2)
    def test_unknown(self):
        a=execute(Plan(operation='headcount',departments=['Imaginary']),self.s,self.r);self.assertIn('Unknown department',a['answer']);self.assertEqual(a['rows'],[])
    def test_direct(self):
        a=execute(Plan(operation='direct_reports',role='R001'),self.s,self.r);self.assertEqual(len(a['rows']),8)
    def test_reverse(self):
        r=next(x for x in self.s['roles'] if x['reports_to']=='R001');a=execute(Plan(operation='reports_to',role=r['role_id']),self.s,self.r);self.assertEqual(a['rows'][0]['role_id'],'R001')
    def test_alerts(self):
        a=execute(Plan(operation='alerts'),self.s,self.r);self.assertEqual([r['department'] for r in a['rows']],['Sales','Operations'])
    def test_invalid_plan(self):
        for bad in [{'operation':'sql'},{'operation':'headcount','count':999},{'operation':'span_above','limit':-1}]:
            with self.assertRaises(ValueError): Plan.model_validate(bad)
    def test_mock_claude(self):
        with patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-key'}),patch('ai_query.urlopen') as mock:
            mock.return_value.__enter__.return_value.read.return_value=b'{"content":[{"type":"text","text":"{\\"operation\\":\\"headcount\\",\\"departments\\":[\\"Marketing\\"]}"}]}'
            plan=request_plan('How many people in Marketing?',['Marketing']);self.assertEqual(plan.operation,'headcount')
            req=mock.call_args.args[0];self.assertEqual(req.full_url,'https://api.anthropic.com/v1/messages');self.assertNotIn(b'test-key',req.data)
    def test_mock_gemini(self):
        with patch.dict(os.environ,{'WW_AI_PROVIDER':'gemini','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-key'}),patch('ai_query.urlopen') as mock:
            mock.return_value.__enter__.return_value.read.return_value=b'{"candidates":[{"content":{"parts":[{"text":"{\\"operation\\":\\"levels\\"}"}]}}]}'
            self.assertEqual(request_plan('How many levels?',['Marketing']).operation,'levels')
    def test_api_guards(self):
        old=main.DB
        try:
            with tempfile.TemporaryDirectory() as d:
                main.DB=Path(d)/'test.db';c=TestClient(main.app,base_url="http://127.0.0.1:8000");c.post('/api/sample')
                with patch('main.request_plan',return_value=Plan(operation='headcount',departments=['Marketing'])) as mocked:
                    self.assertEqual(c.post('/api/ai/ask',json={'question':'count'}).status_code,403);mocked.assert_not_called()
                    res=c.post('/api/ai/ask',json={'question':'count','consent':True});self.assertEqual(res.status_code,200);self.assertIn('18',res.json()['answer'])
                    self.assertEqual(c.post('/api/import?confirm=true',files={'file':('other.xlsx',self.raw)}).status_code,200);mocked.reset_mock()
                    self.assertEqual(c.post('/api/ai/ask',json={'question':'count','consent':True}).status_code,403);mocked.assert_not_called()
        finally: main.DB=old
if __name__=='__main__':unittest.main()
