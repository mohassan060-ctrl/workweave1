from pathlib import Path
from tempfile import TemporaryDirectory
from io import BytesIO
import unittest
from unittest.mock import patch
from openpyxl import Workbook
from fastapi.testclient import TestClient
import main
from hris import parse_hris
from incremental_import import merge
from local_design import plan
from redesign import apply_patch
from engine import structure

def book(headers,rows):
    w=Workbook();s=w.active;s.title='Employees';s.append(headers)
    for row in rows:s.append(row)
    b=BytesIO();w.save(b);return b.getvalue()

FULL=book(['Employee ID','Job Title','Department','Manager ID','Position ID','Work Email'],[['E1','CEO','Executive','','P1','a@example.invalid'],['E2','Head of Sales','Sales','E1','P2','b@example.invalid'],['E3','Analyst','Sales','E2','P3','c@example.invalid'],['E4','Associate','Sales','E2','P4','d@example.invalid']])
UPDATE=book(['Action','Employee ID','Job Title','Department','Manager ID','Position ID','Engagement Score'],[['Update','E3','Senior Analyst',None,None,None,'80'],['Remove','E4'],['Add','E5','Clerk','Sales','E2','P5','70']])
BRIEF='Need to revamp the sales department. Need to include Islamic Business department , Digital business department and conventional business department all with a head position and 2 unit heads. All reporting to head of sales'
class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.assertEqual(self.c.post('/api/import',files={'file':('master.xlsx',FULL)}).status_code,200)
    def tearDown(self):main.DB=self.old;self.tmp.cleanup()
    def test_partial_update_and_restore(self):
        original=self.c.get('/api/workspace').json();p=self.c.post('/api/data/import-preview?mode=update',files={'file':('update.xlsx',UPDATE)});self.assertEqual(p.status_code,200,p.text);draft=p.json();self.assertEqual(draft['before_count'],4);self.assertEqual(draft['after_count'],4)
        self.assertEqual(self.c.get('/api/workspace').json()['workspace_hash'],original['workspace_hash']);self.assertEqual(self.c.post('/api/data/drafts/'+draft['id']+'/apply',json={'confirm':False}).status_code,403)
        self.assertEqual(self.c.post('/api/data/drafts/'+draft['id']+'/apply',json={'confirm':True}).status_code,200);actual={r['employee_id']:r for r in self.c.get('/api/workspace').json()['structure']['roles']};self.assertEqual(set(actual),{'E1','E2','E3','E5'});self.assertEqual(actual['E3']['job_title'],'Senior Analyst');self.assertEqual(actual['E3']['work_email'],'c@example.invalid');self.assertEqual(actual['E5']['reports_to'],'P2');self.assertFalse(actual['E3']['_custom_schema']['custom__engagement_score']['include'])
        backups=self.c.get('/api/data/backups').json();self.assertEqual(len(backups),1);p=self.c.post('/api/data/backups/'+backups[0]['id']+'/preview');self.assertEqual(p.status_code,200,p.text);self.assertEqual(self.c.post('/api/data/drafts/'+p.json()['id']+'/apply',json={'confirm':True}).status_code,200);self.assertEqual(self.c.get('/api/workspace').json()['workspace_hash'],original['workspace_hash'])
    def test_invalid_remove_manager(self):
        r=self.c.post('/api/data/import-preview?mode=update',files={'file':('bad.xlsx',book(['Employee ID','Action'],[['E2','Remove']]))});self.assertEqual(r.status_code,422);self.assertEqual(self.c.get('/api/workspace').json()['structure']['metrics']['positions'],4)
    def test_replace_preview(self):
        raw=book(['Employee ID','Job Title','Department','Manager ID'],[['N1','CEO','Executive','']]);p=self.c.post('/api/data/import-preview?mode=replace',files={'file':('new.xlsx',raw)});self.assertEqual(p.status_code,200,p.text);self.assertEqual(p.json()['after_count'],1);self.assertEqual(self.c.post('/api/data/drafts/'+p.json()['id']+'/apply',json={'confirm':True}).status_code,200);self.assertEqual(self.c.get('/api/workspace').json()['structure']['metrics']['positions'],1)
    def test_sales_no_external_ai(self):
        with patch('main.agent_proposal',side_effect=AssertionError('External call prohibited')):
            p=self.c.post('/api/agent/ask',json={'context':'od','question':BRIEF,'consent':False,'preview_only':True});self.assertEqual(p.status_code,200,p.text);d=p.json();self.assertFalse(d['api_used']);self.assertEqual(d['route'],'scenario_preview');self.assertEqual(len(d['changes']),9);self.assertEqual(self.c.get('/api/scenarios').json(),[]);a=self.c.post('/api/od/pending/'+d['pending_id'],json={'confirm':True});self.assertEqual(a.status_code,200,a.text);self.assertEqual(len(a.json()['proposed_roles']),13);self.assertEqual(self.c.get('/api/workspace').json()['structure']['metrics']['positions'],4)
    def test_current_structure_from_people(self):
        with patch('agent.request_advice',side_effect=AssertionError('Unexpected external call')):
            for context in ('workforce','general','od'):
                r=self.c.post('/api/agent/ask',json={'question':'analyse my current structure','context':context,'consent':False});self.assertEqual(r.status_code,200,r.text);d=r.json();self.assertEqual(d['route'],'local');self.assertFalse(d['api_used']);self.assertIn('4 positions',d['answer']);self.assertIn('3 reporting levels',d['answer'])
    def test_sales_from_people(self):
        r=self.c.post('/api/agent/ask',json={'question':BRIEF,'context':'workforce','consent':False});self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['route'],'scenario_preview');self.assertEqual(len(r.json()['changes']),9)
    def test_no_dataset_message(self):
        main.DB=Path(self.tmp.name)/'empty.db'
        r=self.c.post('/api/agent/ask',json={'question':'analyse my current structure','context':'workforce'});self.assertEqual(r.status_code,200,r.text);self.assertIn('No HR dataset',r.json()['answer'])
    def test_duplicate_id_rejected(self):
        r=self.c.post('/api/data/import-preview?mode=update',files={'file':('bad.xlsx',book(['Employee ID','Job Title'],[['E2','A'],['E2','B']]))});self.assertEqual(r.status_code,422)
if __name__=='__main__':unittest.main()
