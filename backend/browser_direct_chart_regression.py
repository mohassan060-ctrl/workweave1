import os,sys,json,threading,time,tempfile,re,base64
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
tmp=tempfile.TemporaryDirectory()
os.environ.update(WW_AI_PROVIDER='claude',WW_AI_MODEL='test-model',WW_AI_KEY='fictional-test-only',WW_DB_PATH=tmp.name+'/test.sqlite3')
import main,agent,redesign,uvicorn
from redesign import Proposal,NewRole,Change,ChangeReason
from fastapi.testclient import TestClient
from contextlib import contextmanager
from io import BytesIO
from playwright.sync_api import sync_playwright
names=['Islamic Business','Digital Business','Conventional Business']
adds=[]
for j,name in enumerate(names):
 head='SALES_HEAD_'+str(j);adds.append(NewRole(role_id=head,job_title='Head of '+name,department=name,reports_to='R045'))
 for k in range(2):adds.append(NewRole(role_id=f'SALES_UNIT_{j}_{k}',job_title='Unit Head '+str(k+1),department=name,sub_department='Unit '+str(k+1),reports_to=head))
p=Proposal(rationale='Create the three requested business branches under Head of Sales.',additions=adds,findings=['Head of Sales retained.'],criteria=['Create nine vacant role slots, preserve all occupied roles.'],change_reasons=[ChangeReason(role_id=r.role_id,reason='Requested business structure',implementation='Review proposed vacancy') for r in adds])
question='Redesign Sales: create Islamic Business, Digital Business and Conventional Business under Head of Sales. Each has one department head and two unit heads.'

requests=[]
@contextmanager
def fake_advice(req,timeout=60):
 payload=json.loads(req.data);content=json.loads(payload['messages'][0]['content']);q=content['question'];requests.append(('advice',content))
 if 'complete polished executive-level' in q:
  answer={'summary':'## Executive summary\nThe proposed Sales redesign introduces nine vacant management positions. Management should assess whether the revised reporting structure strengthens accountability before filling the roles.\n\n## Implementation roadmap\nThe Head of Sales should validate role responsibilities and review the proposed reporting lines before approval. HR should then develop position descriptions and agree the measures of success. No payroll saving is asserted.'}
 elif 'redesign' in q.lower() or 'create' in q.lower() or 'split' in q.lower():
  answer={'summary':'I can prepare three business branches under Sales.','chart_change':{'operation':'restructure','target':'Sales','destination':'Head of Sales','instruction':question}}
 else:answer={'summary':'Hello. I can help with your organisation.','findings':[],'recommendations':[],'limitations':[]}
 yield BytesIO(json.dumps({'content':[{'type':'text','text':json.dumps(answer)}]}).encode())
@contextmanager
def fake_proposal(req,timeout=75):
 requests.append(('proposal',json.loads(req.data)))
 yield BytesIO(json.dumps({'content':[{'type':'text','text':p.model_dump_json()}]}).encode())
agent.urlopen=fake_advice;redesign.urlopen=fake_proposal
c=TestClient(main.app,base_url='http://127.0.0.1:8765');assert c.post('/api/hr-sample?confirm=true').status_code==200
server=uvicorn.Server(uvicorn.Config(main.app,host='127.0.0.1',port=8765,log_level='error'));thread=threading.Thread(target=server.run,daemon=True);thread.start()
while not server.started:time.sleep(.1)
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'],timeout=10000);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True);page.set_default_timeout(10000)
 errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept());page.on('response',lambda r:print('ERROR',r.status,r.url) if r.status>=400 else None)
 def fetch_bridge(source,url,method,headers,body):
  r=c.request(method,url,headers=headers,content=body or None)
  return {'status':r.status_code,'headers':dict(r.headers),'body':base64.b64encode(r.content).decode()}
 page.expose_binding('testFetch',fetch_bridge)
 static=Path(__file__).resolve().parent/'static'
 html=re.sub(r'<script[^>]*>.*?</script>|<link[^>]*rel="stylesheet"[^>]*>','', (static/'index.html').read_text(),flags=re.S)
 page.set_content(html);page.add_style_tag(content=(static/'style.css').read_text())
 page.evaluate("""()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)||null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}});window.fetch=async(url,o={})=>{const r=await window.testFetch(url,o.method||'GET',Object.fromEntries(new Headers(o.headers||{})),o.body||'');const bytes=Uint8Array.from(atob(r.body),c=>c.charCodeAt(0));return new Response(bytes,{status:r.status,headers:r.headers})}}""")
 for f in ('retention.js','report-editor.js','app.js'):page.add_script_tag(content=(static/f).read_text())
 page.wait_for_timeout(700)
 page.locator('nav button[data-page=od]').click();page.wait_for_selector('#chart svg .node',state='visible');current=page.locator('#chart').bounding_box();print('CURRENT',current)
 composer=page.locator('.chat-composer textarea:visible');composer.fill(question);composer.press('Enter');page.wait_for_selector('[data-review-pending]:visible',timeout=15000)
 assert page.locator('#chart svg .node').count()>0 and page.locator('#afterChart').count()==0
 assert c.get('/api/scenarios').json()==[]
 print('PROPOSAL DOES NOT AUTO NAVIGATE')
 page.locator('[data-review-pending]:visible').click();page.wait_for_selector('#afterChart svg .node',state='visible',timeout=15000)
 assert all(page.locator(f'#afterChart svg .node[data-id="{r.role_id}"]').count()==1 for r in adds)
 assert page.locator('dialog[open]').count()==0
 assert c.get('/api/scenarios').json()==[]
 box=page.locator('#afterChart').bounding_box();print('FIRST CLICK',box)
 assert box and abs(box['height']-current['height'])<=3 and abs(box['width']-current['width'])<=3
 page.evaluate("window.savedCanvas=document.querySelector('#afterChart');window.savedSVG=document.querySelector('#afterChart svg');window.savedWorkspace=document.querySelector('.od-workspace')")
 page.locator('.scenario-context > summary').click();page.locator('[data-review-pending]:visible').click();page.wait_for_timeout(500)
 assert page.evaluate("savedCanvas===document.querySelector('#afterChart') && savedSVG===document.querySelector('#afterChart svg') && savedWorkspace===document.querySelector('.od-workspace')")
 assert page.locator('.scenario-context').evaluate('e=>e.open')
 assert page.locator('dialog[open]').count()==0
 assert c.get('/api/scenarios').json()==[]
 print('REPEAT CLICK: SAME CANVAS, SAME SVG, SAME WORKSPACE, NO DIALOG, NO SAVE')
 page.locator('button[data-view=beforeChart]').click();page.wait_for_selector('#beforeChart svg .node',state='visible')
 page.locator('[data-review-pending]:visible').click();page.wait_for_selector('#afterChart svg .node',state='visible')
 assert page.evaluate("savedCanvas===document.querySelector('#afterChart') && savedSVG===document.querySelector('#afterChart svg')")
 assert page.locator('dialog[open]').count()==0
 print('ORIGINAL TO PROPOSED: SAME SVG')
 page.locator('.pending-approve:visible').click();page.wait_for_function("document.querySelector('.od-scenario-heading .tag')?.textContent==='Draft'",timeout=15000)
 assert len(c.get('/api/scenarios').json())==1
 print('EXPLICIT CONFIRMATION SAVED DRAFT')
 page.locator('.od-impact-button:visible').click();page.wait_for_selector('.od-impact-dialog[open]');page.locator('.impact-close:visible').click()
 page.locator('#executiveReportButton').click();page.wait_for_selector('.ww-executive-dialog [data-download="pdf"]:enabled',timeout=15000)
 assert 'AI-written report ready' in page.locator('[data-status]').inner_text()
 for fmt in ('pdf','docx'):
  with page.expect_download(timeout=15000) as download:page.locator(f'.ww-executive-dialog [data-download="{fmt}"]').click()
  assert download.value.path().stat().st_size>1000
 page.locator('[data-close]:visible').click();page.wait_for_timeout(600)
 print('EXPLICIT IMPACT AND REPORT EXPORTS PASS; PAGE ERRORS',errors);assert not errors
 b.close()
server.should_exit=True;thread.join(3)
