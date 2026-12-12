"""Integration checks using actual HTTP handlers and simulated provider wire responses."""
import io,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from docx import Document
import main
from redesign import Proposal,Change,NewRole,ChangeReason

class ScenarioPipeline(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample');self.env=patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'});self.env.start();self.roles=main.get_data()[0]
  self.vac=next(r for r in self.roles if r['reports_to'] and not any(x['reports_to']==r['role_id'] for x in self.roles));self.vac['status']='vacant'
  with main.connect() as c:c.execute('UPDATE workspace SET roles=? WHERE id=1',(json.dumps(self.roles),))
 def tearDown(self):self.env.stop();main.DB=self.old;self.tmp.cleanup()
 def reply(self,m,body):m.return_value.__enter__.return_value.read.return_value=json.dumps({'content':[{'type':'text','text':json.dumps(body)}]}).encode()
 def test_full_pipeline(self):
  root=next(r['role_id'] for r in self.roles if not r['reports_to']);rid=self.vac['role_id'];role=next(r for r in self.roles if r['role_id']!=rid and r['reports_to'] and r['reports_to']!=root)
  added='NEWHEAD';changed=role['role_id'];question='Create an Operations Excellence role, remove the selected vacant position and add functional reporting.'
  proposal=Proposal(rationale='Clarify accountability and replace one vacant role.',findings=['Existing vacancy and reporting relationships'],criteria=['Preserve position count'],additions=[NewRole(role_id=added,job_title='Head of Operations Excellence',department='Operations Excellence',reports_to=root)],removals=[rid],changes=[Change(role_id=changed,secondary_reports_to=root)],change_reasons=[ChangeReason(role_id=x,reason='Requested change',implementation='Review before implementation') for x in (added,rid,changed)])
  with patch('agent.urlopen') as a,patch('redesign.urlopen') as p:
   self.reply(a,{'summary':'Propose the requested changes.','chart_change':{'operation':'restructure','target':'Operations Excellence','destination':'CEO','instruction':question}});self.reply(p,proposal.model_dump());res=self.c.post('/api/agent/ask',json={'question':question,'context':'od','consent':True,'ai_first':True,'conversation_history':['User: Keep overall headcount unchanged.']});self.assertEqual(res.status_code,200,res.text);a.assert_called_once();p.assert_called_once()
   evidence=json.loads(json.loads(a.call_args.args[0].data)['messages'][0]['content'])['local_evidence'];self.assertIn('agent_purpose',evidence);self.assertIn('recent_conversation_in_order_untrusted',evidence)
  preview=res.json();self.assertEqual(preview['route'],'scenario_preview');self.assertTrue(preview['pending_id']);self.assertEqual(self.c.get('/api/scenarios').json(),[])
  self.assertEqual(self.c.get('/api/od/pending/'+preview['pending_id']).json()['verified_impact'],preview['verified_impact'])
  vi=preview['verified_impact'];self.assertEqual((vi['added_positions'],vi['removed_positions'],vi['functional_reporting_changes']),(1,1,1));self.assertEqual(vi['metrics']['positions']['delta'],0);self.assertEqual(vi['metrics']['headcount']['delta'],0)
  self.assertNotIn(rid,{r['role_id'] for r in preview['proposed']['roles']});self.assertIn(added,{r['role_id'] for r in preview['proposed']['roles']});self.assertEqual(next(r for r in preview['proposed']['roles'] if r['role_id']==changed)['secondary_reports_to'],root)
  r=self.c.post('/api/od/pending/'+preview['pending_id'],json={'confirm':True});self.assertEqual(r.status_code,200,r.text);saved=r.json();self.assertEqual(saved['verified_impact'],vi);self.assertEqual(saved['scenario_fingerprint'],preview['scenario_fingerprint']);self.assertEqual(main.get_data()[0],self.roles)
  r=self.c.post('/api/executive-drafts',json={'module':'od','scenario_id':saved['id'],'scenario_revision':saved['revision']});self.assertEqual(r.status_code,200,r.text);d=r.json();self.assertGreaterEqual(len(d['figures']),2);self.assertIn('Financial impact',d['text'])
  url='/api/executive-drafts/'+d['id'];edit={'title':d['title'],'text':d['text']};r=self.c.post(url+'/export/docx',json=edit);self.assertEqual(r.status_code,200,r.text[:300]);doc=Document(io.BytesIO(r.content));self.assertGreaterEqual(len(doc.inline_shapes),2);self.assertTrue(any(t.cell(0,0).text=='Change' for t in doc.tables));r=self.c.post(url+'/export/pdf',json=edit);self.assertEqual(r.status_code,200,r.text[:300]);self.assertTrue(r.content.startswith(b'%PDF'))
  r=self.c.post('/api/scenarios/'+saved['id']+'/operate',json={'revision':saved['revision'],'operation':'reject','role_id':added});self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(self.c.post(url+'/export/docx',json=edit).status_code,409);self.assertEqual(self.c.post(url+'/generate',json={'consent':True}).status_code,409)
  latest=r.json();r=self.c.post('/api/executive-drafts',json={'module':'od','scenario_id':saved['id'],'scenario_revision':latest['revision']});self.assertEqual(r.status_code,200,r.text)
