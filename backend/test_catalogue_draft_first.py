"""167 prompt regression cases against HTTP routes with simulated provider responses.
Run: python -m unittest test_catalogue_draft_first -v
Optional CSV: WW_CATALOGUE_RESULTS=/path/results.csv python -m unittest test_catalogue_draft_first
Route-only fixtures do NOT certify the semantic quality of a live model's redesign.
"""
import csv, io, json, os, re, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import contextmanager
from fastapi.testclient import TestClient
import main
from catalogue_fixtures import build_fixtures
import test_draft_first
from test_draft_first import SALES
from redesign import Proposal, apply_patch

CATALOGUE = [(int(i),q) for i,q in re.findall(r'^\|\s*(\d+)\s*\|\s*(.*?)\s*\|\s*$',Path(__file__).with_name('catalogue_prompts.md').read_text(),re.M)]
assert [i for i,q in CATALOGUE]==list(range(1,167))
# Independent expectation, based on requested deliverable rather than wording of classifier.
ADVICE = {32,78,85,88,90,91,93,97,98,*range(111,125),127,128,129,131,132,133,140,141,144,148,151,152,154,155,158,166}
WORKFLOW = {130,134,135,136,142,145,146,147,149,150,153,156}
CONTEXT = {137:['Create a Reporting unit under Marketing.'],138:['Create a Digital Business department under the CEO.'],139:['Create a vacant Analyst position under Finance.'],143:['Redesign Sales and Marketing.']}
class CatalogueTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();cls.old=main.DB;main.DB=Path(cls.tmp.name)/'test.db';cls.c=TestClient(main.app,base_url='http://127.0.0.1:8000');assert cls.c.post('/api/hr-sample').status_code==200
  cls.roles=main.get_data()[0];cls.fixtures=build_fixtures(cls.roles);cls.base=cls.c.get('/api/workspace').json()['workspace_hash'];cls.results=[]
  cls.env=patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'});cls.env.start()
 @classmethod
 def tearDownClass(cls):
  if out:=os.getenv('WW_CATALOGUE_RESULTS'):
   with open(out,'w',newline='',encoding='utf-8-sig') as fp:
    w=csv.DictWriter(fp,fieldnames=['id','prompt','expected_route','coverage','result','notes']);w.writeheader();w.writerows(sorted(cls.results,key=lambda x:x['id']))
  cls.env.stop();main.DB=cls.old;cls.tmp.cleanup()
 def run_case(self,i,q):
  expected='workflow' if i in WORKFLOW else 'advice' if i in ADVICE else 'draft';calls=[]
  # An operation fixture is independently specified; other prompts exercise routing and
  # no-change handling rather than pretending a generic patch fulfils the brief.
  changes,adds,note=self.fixtures.get(i,([],[],'No scenario-specific output fixture; semantic fulfilment not tested.'))
  if i==167:
   fixture=test_draft_first.DraftFirstTests('test_exact_sales_direct_and_view_without_approval');fixture.roles=self.roles;p=fixture.sales_patch();note='Exact Sales hierarchy; all 140 occupied roles retained, nine new vacancies; provisional team distribution.'
  else:
   if expected!='draft':changes,adds=[],[]
   p=Proposal(rationale='Illustrative structural fixture.' if changes or adds else 'No graph change in this transport-only test fixture.',changes=changes,additions=adds,findings=['Fictional role data'],criteria=['Preserve occupied roles'],change_reasons=[dict(role_id=r['role_id'],reason='Illustrative change',implementation='Review draft') for r in changes+adds])
  coverage='operation fixture' if p.changes or p.additions or p.removals else 'route and no-write only'
  row=dict(id=i,prompt=q,expected_route=expected,coverage=coverage,result='FAIL',notes=note)
  @contextmanager
  def proposal_wire(req,timeout=75):
   body=json.loads(req.data);e=json.loads(body['messages'][0]['content']);calls.append('draft');self.assertIn('roles',e);self.assertIn('DRAFT-FIRST',body['system']);self.assertIn(q,e['request']);self.assertEqual(len(e['roles']),140)
   payload=p.model_dump()
   # Stress every draft path with false provider-wide limits. The Sales response
   # deliberately reproduces the reported exact count=140 while adding nine roles.
   payload['constraints']={'exact_positions':140 if i==167 else 1,'max_positions':1,'max_span':1,'max_levels':1,'preserve_position_count':True}
   yield io.BytesIO(json.dumps({'content':[{'type':'text','text':json.dumps(payload)}]}).encode())
  @contextmanager
  def advice_wire(req,timeout=60):
   calls.append('advice');body=json.loads(req.data);e=json.loads(body['messages'][0]['content']);self.assertIn('local_evidence',e)
   ans={'summary':'Simulated advisory response; no live changes.'}
   if expected=='workflow': # even an erroneous chart offer must not bypass workflow boundaries
    ans['chart_change']={'operation':'restructure','target':'Organisation','destination':'Draft','instruction':'Create a separate proposed organisational structure.'}
   yield io.BytesIO(json.dumps({'content':[{'type':'text','text':json.dumps(ans)}]}).encode())
  try:
   with patch('redesign.urlopen',proposal_wire),patch('agent.urlopen',advice_wire):
    r=self.c.post('/api/agent/ask',json={'question':q,'context':'od','consent':True,'ai_first':True,'history':CONTEXT.get(i,[])})
   self.assertEqual(r.status_code,200,r.text[:500]);d=r.json()
   if expected=='draft':
    self.assertEqual(calls,['draft']);self.assertEqual(d['route'],'scenario_preview')
    if coverage=='operation fixture':
     self.assertTrue(d.get('pending_id'));self.assertNotEqual(d['proposal']['constraints'].get('exact_positions'),1);self.assertNotEqual(d['proposal']['constraints'].get('max_positions'),1);preview=self.c.get('/api/od/pending/'+d['pending_id']);self.assertEqual(preview.status_code,200)
     wanted=apply_patch(self.roles,p);actual=preview.json()['proposed_roles'];self.assertEqual(actual,wanted);self.assertEqual(len([x for x in actual if x['status']=='occupied']),140)
     if i==167:
      idx={x['role_id']:x for x in actual};self.assertEqual({r['role_id'] for r in actual if r['reports_to']=='R045'},{'SALES_HEAD_0','SALES_HEAD_1','SALES_HEAD_2'});self.assertEqual(len(actual),149);self.assertIsNone(d['proposal']['constraints']['exact_positions']);self.assertIsNone(d['proposal']['constraints']['max_positions']);self.assertFalse(d['proposal']['constraints']['preserve_position_count'])
      for n in range(3):self.assertEqual({r['role_id'] for r in actual if r['reports_to']==f'SALES_HEAD_{n}'},{f'SALES_UNIT_{n}_1',f'SALES_UNIT_{n}_2'})
     self.assertEqual(self.c.post('/api/od/pending/'+d['pending_id'],json={'confirm':False}).status_code,200)
    else:self.assertTrue(d['no_change']);self.assertFalse(d.get('pending_id'))
   else:
    self.assertNotIn('draft',calls);self.assertFalse(d.get('pending_id'));self.assertNotEqual(d['route'],'scenario_preview')
   self.assertEqual(self.c.get('/api/workspace').json()['workspace_hash'],self.base);self.assertEqual(self.c.get('/api/scenarios').json(),[]);row['result']='PASS';row['notes']+=' | Draft provider responses include deliberately incorrect global limits; backend must ignore them.' if expected=='draft' else ''
  except Exception as e:
   row['notes']+=' | '+str(e)[:350];raise
  finally:self.results.append(row)

def install(i,q):
 def test(self):self.run_case(i,q)
 test.__name__=f'test_{i:03d}';setattr(CatalogueTests,test.__name__,test)
for i,q in CATALOGUE+[(167,SALES)]:install(i,q)
# Avoid unittest discovery collecting the imported class a second time.
