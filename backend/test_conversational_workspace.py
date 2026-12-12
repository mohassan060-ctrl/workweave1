import json,os,tempfile,unittest,re
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import patch
from fastapi.testclient import TestClient
import main,agent
from redesign import Proposal,NewRole,Change,ChangeReason

class ConversationWorkflow(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=main.DB;main.DB=Path(self.tmp.name)/'test.db';self.c=TestClient(main.app,base_url='http://127.0.0.1:8000');self.c.post('/api/hr-sample');self.env=patch.dict(os.environ,{'WW_AI_PROVIDER':'claude','WW_AI_MODEL':'test-model','WW_AI_KEY':'test-secret'});self.env.start()
 def tearDown(self):self.env.stop();main.DB=self.old;self.tmp.cleanup()
 def ask(self,q,**kwargs):return self.c.post('/api/agent/ask',json={'question':q,'context':'od',**kwargs})
 def reply(self,m,body):m.return_value.__enter__.return_value.read.return_value=json.dumps(body).encode()
 def proposal(self,manager='R001'):
  return Proposal(rationale='Create a Centre of Excellence',findings=['Existing reporting graph'],criteria=['Mandate clarity'],additions=[NewRole(role_id='NEWCOE',job_title='Head of Centre of Excellence',department='Centre of Excellence',reports_to=manager)],change_reasons=[ChangeReason(role_id='NEWCOE',reason='Requested function',implementation='Approve new vacancy')])
 def append(self,thread,q,a,**kwargs):
  r=self.c.post('/api/conversations/'+thread['id']+'/turns',json={'revision':thread['revision'],'turn':{'question':q,'answer':a,'scope':'od',**kwargs}});self.assertEqual(r.status_code,200,r.text);return r.json()
 def test_greetings_no_provider(self):
  with patch('agent.urlopen') as a,patch('redesign.urlopen') as p:
   for text in ['Hi','Hello!','How are you?','Thank you','What can you do?','Yes']:
    for context in ['od','retention','general']:
     x=self.c.post('/api/agent/ask',json={'question':text,'context':context,'consent':True}).json();self.assertEqual(x['route'],'conversation');self.assertFalse(x['api_used']);self.assertTrue(x['answer'])
   a.assert_not_called();p.assert_not_called()
 def test_advice_confirm_and_continue_same_draft(self):
  q='Where can I add a Centre of Excellence in my organisation?';base=self.c.get('/api/workspace').json()['workspace_hash'];thread=self.c.post('/api/conversations',json={'module':'od'}).json()
  with patch('agent.urlopen') as a,patch('redesign.urlopen') as p:
   self.reply(a,{'content':[{'type':'text','text':json.dumps({'summary':'I recommend a Centre of Excellence reporting to the CEO.', 'chart_change':{'operation':'add','target':'Centre of Excellence','destination':'CEO','instruction':'Add a vacant Head of Centre of Excellence reporting to the CEO.'}})}]});res=self.ask(q,consent=True);self.assertEqual(res.status_code,200,res.text);self.assertTrue(res.json()['offer_chart']);p.assert_not_called();self.assertEqual(self.c.get('/api/scenarios').json(),[])
   thread=self.append(thread,q,res.json()['summary'],offer_chart=True,chart_change=res.json()['chart_change'])
   url='/api/conversations/'+thread['id']+'/apply-advice';self.assertEqual(self.c.post(url,json={'revision':thread['revision']}).status_code,403)
   self.reply(p,{'content':[{'type':'text','text':self.proposal().model_dump_json()}]});r=self.c.post(url,json={'revision':thread['revision'],'consent':True});self.assertEqual(r.status_code,200,r.text);draft=r.json();self.assertEqual(draft['proposed']['metrics']['positions'],141);self.assertEqual(draft['current']['metrics']['positions'],140)
   self.assertEqual(self.c.post(url,json={'revision':thread['revision'],'consent':True}).status_code,409)
   thread=self.c.get('/api/conversations/'+thread['id']).json();self.assertFalse(thread['turns'][-1]['offer_chart']);self.assertEqual(thread['turns'][-1]['scenario_id'],draft['id'])
   # Ask against the current draft, not the original graph.
   self.reply(a,{'content':[{'type':'text','text':json.dumps({'summary':'Move the new role under Finance for review.','chart_change':{'operation':'move','target':'Head of Centre of Excellence','destination':'Finance','instruction':'Move the Head of Centre of Excellence under the Finance head.'}})}]});q2='How should we change the Centre of Excellence reporting?';r=self.ask(q2,scenario_id=draft['id'],scenario_revision=draft['revision'],consent=True);self.assertEqual(r.status_code,200,r.text);e=json.loads(json.loads(a.call_args.args[0].data)['messages'][0]['content'])['local_evidence'];self.assertEqual(e['metrics']['positions'],141);self.assertIn('Active proposed draft',e['structure_state']);self.assertTrue(r.json()['offer_chart']);thread=self.append(thread,q2,r.json()['summary'],offer_chart=True,chart_change=r.json()['chart_change'],draft_context_id=draft['id'],draft_context_revision=draft['revision'])
   change=Proposal(rationale='Adjust reporting',findings=['New draft role'],criteria=['Mandate'],changes=[Change(role_id='NEWCOE',reports_to='R002')],change_reasons=[ChangeReason(role_id='NEWCOE',reason='Discussed reporting',implementation='Review accountability')]);self.reply(p,{'content':[{'type':'text','text':change.model_dump_json()}]});r=self.c.post(url,json={'revision':thread['revision'],'consent':True});self.assertEqual(r.status_code,200,r.text);revised=r.json();self.assertEqual(revised['id'],draft['id']);self.assertEqual(revised['revision'],2);self.assertEqual(next(x['reports_to'] for x in revised['proposed']['roles'] if x['role_id']=='NEWCOE'),'R002');self.assertEqual(self.c.get('/api/workspace').json()['workspace_hash'],base)
 def test_uploaded_mapping_and_retention_privacy(self):
  raw=(main.ROOT/'sample_data'/'WorkWeave_Fictional_Historical_HR.xlsx').read_bytes();r=self.c.post('/api/import?confirm=true',files={'file':('actual.xlsx',raw)});self.assertEqual(r.status_code,200,r.text);name=main.get_data()[0][0]['employee_name'];email=main.get_data()[0][0]['work_email'];self.c.put('/api/agent',json={'prompt':'HR adviser','allow_uploaded':True,'business_context':'Discuss with '+name+' '+email})
  with patch('redesign.urlopen') as p,patch('agent.urlopen') as a:
   self.reply(p,{'content':[{'type':'text','text':self.proposal('WW00001').model_dump_json()}]});r=self.ask('Add a Centre of Excellence department',consent=True);self.assertEqual(r.status_code,200,r.text);sent=p.call_args.args[0].data.decode();self.assertNotIn(name,sent);self.assertNotIn(email,sent);self.assertNotIn('"R001"',sent);draft=self.c.get('/api/scenarios/'+r.json()['scenario_id']).json();self.assertEqual(next(x['reports_to'] for x in draft['proposed']['roles'] if x['role_id']=='NEWCOE'),'R001')
   self.reply(a,{'content':[{'type':'text','text':'Review aggregate patterns.'}]});r=self.c.post('/api/agent/ask',json={'question':'Develop a retention strategy for Sales with '+name,'context':'retention','consent':True});self.assertEqual(r.status_code,200,r.text);sent=a.call_args.args[0].data.decode();self.assertNotIn(name,sent);self.assertNotIn(email,sent);self.assertNotIn('employee_id',sent);self.assertTrue(r.json()['unstructured']);self.assertEqual(r.json()['recommendations'],[])
 def test_provider_diagnostics(self):
  with patch('agent.urlopen') as m:
   self.reply(m,{'content':[{'type':'text','text':'{"answer":"Span means the number of direct reports.","recommendations":[{"action":"Review spans","details":["Context matters"]}]}'}]});r=self.c.post('/api/ai/test-advice',json={'consent':True});self.assertEqual(r.status_code,200,r.text);self.assertIn('direct reports',r.json()['summary']);self.assertNotIn('local_evidence',json.dumps(r.json()))
   m.side_effect=HTTPError('https://api.anthropic.com/v1/messages',401,'Unauthorized',{},None);r=self.c.post('/api/ai/test-advice',json={'consent':True});self.assertEqual(r.status_code,422);self.assertIn('Authentication failed',r.text)
  with patch.dict(os.environ,{'WW_AI_PROVIDER':'gemini'}),patch('agent.urlopen') as m:
   self.reply(m,{'candidates':[{'finishReason':'STOP','content':{'parts':[{'thought':True,'text':'hidden thought'},{'text':'{"response":{"summary":"Review the operating model."}}'}]}}]});r=self.c.post('/api/ai/test-advice',json={'consent':True});self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['summary'],'Review the operating model.')
   self.reply(m,{'candidates':[{'finishReason':'MAX_TOKENS','content':{'parts':[{'text':'partial'}]}}]});r=self.c.post('/api/ai/test-advice',json={'consent':True});self.assertEqual(r.status_code,422);self.assertIn('token limit',r.text)

 def test_no_chart_offer_for_open_questions_or_advice(self):
  with patch('agent.urlopen') as a,patch('redesign.urlopen') as p:
   for body in [{'summary':'Clarify the Centre of Excellence mandate first.','recommendations':['Define the scope.','Compare reporting options.']}, {'summary':'A Centre of Excellence supports specialist capabilities.'}, {'summary':'Consider a new role after reviewing the mandate.','chart_change':{'operation':'add','target':'Centre of Excellence','instruction':'Consider adding a Centre of Excellence.'}}, {'summary':'Define the mandate first.','chart_change':None}]:
    self.reply(a,{'content':[{'type':'text','text':json.dumps(body)}]});r=self.ask('Where should I introduce a Centre of Excellence?',consent=True);self.assertEqual(r.status_code,200,r.text);self.assertFalse(r.json()['offer_chart'])
   self.reply(a,{'content':[{'type':'text','text':'A centre may be central or embedded. Which mandate do you intend?'}]});self.assertFalse(self.ask('Where can I add a Centre of Excellence?',consent=True).json()['offer_chart']);p.assert_not_called()
 def test_legacy_offer_cannot_apply(self):
  thread=self.c.post('/api/conversations',json={'module':'od'}).json();thread=self.append(thread,'Explain organisation design','Review options.',offer_chart=True);self.assertFalse(thread['turns'][-1]['offer_chart']);r=self.c.post('/api/conversations/'+thread['id']+'/apply-advice',json={'revision':thread['revision'],'consent':True});self.assertEqual(r.status_code,409)
 def test_adaptive_markdown_and_retention_no_chart_action(self):
  text='## Options\n- **Central:** shared standards.\n- Embedded: local ownership.'
  body={'summary':text,'findings':['',None,'  '],'chart_change':{'operation':'move','target':'Role','destination':'Finance','instruction':'Move the role under the Finance head.'}}
  result=agent.parse_advice(json.dumps(body),'retention');self.assertEqual(result['summary'],text);self.assertEqual(result['findings'],[]);self.assertNotIn('chart_change',result)
