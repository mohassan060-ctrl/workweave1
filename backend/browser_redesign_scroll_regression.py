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
 print('nav',page.locator('nav').first.inner_text())
 page.wait_for_selector('[data-home-metric=employees]');assert page.locator('[data-home-metric=employees] strong').inner_text()=='140';assert page.locator('[data-home-metric=departments] strong').inner_text()=='9'
 assert page.locator('[data-home-dept]').count()==9
 page.locator('[data-home-metric=employees]').click();page.wait_for_selector('#masterTable');assert page.locator('#masterPage').inner_text().startswith('140 records')
 page.locator('nav button[data-page=overview]').click();page.locator('[data-home-metric=departments]').click();page.wait_for_selector('#chart svg .node',state='visible')
 page.locator('nav button[data-page=overview]').click();dept=page.locator('[data-home-dept]').first.locator('span').first.inner_text();page.locator('[data-home-dept]').first.click();assert page.locator('#focusDepartment').input_value()==dept
 page.locator('nav button[data-page=overview]').click();alert=page.locator('[data-home-alert]').first.locator('span').first.inner_text();page.locator('[data-home-alert]').first.click();assert page.locator('#retDepartment').input_value()==alert
 page.locator('nav button[data-page=overview]').click();page.locator('[data-home-metric=alerts]').click();assert page.locator('#retDepartment').input_value()=='';page.wait_for_selector('.ret-priority')
 page.locator('nav button[data-page=overview]').click();page.locator('[data-home-metric=departments]').click();print('HOME DASHBOARD AND DRILLDOWNS PASS')

 page.locator('nav button[data-page=od]').click();page.wait_for_selector('#chart svg .node',state='visible');current_box=page.locator('#chart').bounding_box();print('CURRENT SIZE',current_box)
 page.locator('nav button[data-page="ask"]').click();page.wait_for_timeout(500)
 composer=page.locator('.chat-composer textarea:visible').first
 composer.fill('Hello');composer.press('Enter');page.wait_for_function("document.querySelector('.chat-transcript')?.innerText.includes('Hello. I can help')",timeout=12000)
 composer.fill(question);composer.press('Enter');page.wait_for_selector('[data-review-pending]:visible');assert page.locator('#afterChart').count()==0;page.locator('[data-review-pending]:visible').click()
 try:page.wait_for_selector('#afterChart svg .node',state='visible',timeout=15000)
 except Exception:
  print('BODY',page.locator('body').inner_text()[-8000:]);print('PAGE ERRORS',errors);raise
 print('PREVIEW NODES',page.locator('#afterChart svg .node').count());assert all(page.locator(f'#afterChart svg .node[data-id="{r.role_id}"]').count()==1 for r in adds)
 assert c.get('/api/scenarios').json()==[]
 page.locator('.od-impact-button:visible').click();page.wait_for_selector('.od-impact-dialog[open]');assert 'new vacant position' in page.locator('.od-impact-dialog[open]').inner_text();page.locator('.impact-close:visible').click()
 print('IMPACT DIALOG PASS')
 # Reopen pending preview, then deliberately switch view and reopen to test real button.
 page.locator('nav button[data-page=ask]').click();page.wait_for_selector('[data-review-pending]:visible');page.locator('[data-review-pending]:visible').click();page.wait_for_selector('#afterChart svg .node',state='visible',timeout=15000)
 # A second click on the same proposal must reuse the mounted canvas and must not open dialogs.
 page.evaluate("window.originalPreviewCanvas=document.querySelector('#afterChart');window.originalPreviewWorkspace=document.querySelector('.od-workspace')")
 page.locator('.scenario-context > summary').click()
 page.evaluate("window.originalPreviewSVG=document.querySelector('#afterChart svg');window.originalTransform=document.querySelector('#afterChart svg').outerHTML")
 page.evaluate('openScenarioChart(pendingChart,true)');page.wait_for_timeout(300)
 assert page.locator('.scenario-context').evaluate('e=>e.open')
 assert page.evaluate("window.originalPreviewSVG===document.querySelector('#afterChart svg') && window.originalTransform===document.querySelector('#afterChart svg').outerHTML")
 page.locator('.scenario-context > summary').click()
 assert c.get('/api/scenarios').json()==[]
 assert page.evaluate("window.originalPreviewCanvas===document.querySelector('#afterChart') && window.originalPreviewWorkspace===document.querySelector('.od-workspace')")
 assert page.locator('dialog[open]').count()==0
 assert page.locator('button[data-view=afterChart]').get_attribute('aria-pressed')=='true'
 print('PENDING VIEW',page.locator('#afterChart').bounding_box());assert abs(page.locator('#afterChart').bounding_box()['height']-current_box['height'])<=100
 page.locator('.pending-approve:visible').click();page.wait_for_function("document.querySelector('.od-scenario-heading .tag')?.textContent === 'Draft'",timeout=15000)
 assert len(c.get('/api/scenarios').json())==1
 canvas=page.locator('.od-canvas');chart=page.locator('#afterChart');initial=chart.bounding_box();assert initial and initial['height']>300
 print('REDESIGN SCROLL',canvas.evaluate('e=>[e.clientHeight,e.scrollHeight,getComputedStyle(e).overflowY]'))
 chart.hover();page.mouse.wheel(0,650);page.wait_for_timeout(200);assert canvas.evaluate('e=>e.scrollTop')>0
 rationale=page.locator('.scenario-context > summary');rationale.click();assert page.locator('.scenario-context').evaluate('e=>e.open');page.locator('.od-review > summary').click();assert page.locator('#decisionForm').is_visible();page.locator('#decisionForm #owner').fill('Test owner');assert page.locator('#decisionForm #owner').input_value()=='Test owner'
 page.locator('.scenario-library > summary').click();assert page.locator('#scenarioList').is_visible();canvas.evaluate('e=>e.scrollTop=0');page.wait_for_timeout(100);assert abs(chart.bounding_box()['height']-initial['height'])<2
 print('SCROLL AND OPTIONS PASS',chart.bounding_box())

 assert all(page.locator(f'#afterChart svg .node[data-id="{r.role_id}"]').count()==1 for r in adds)
 page.locator('button[data-view=beforeChart]').click();page.wait_for_selector('#beforeChart svg .node',state='visible');
 page.locator('nav button[data-page=ask]').click();page.wait_for_selector('[data-review-scenario]:visible');page.locator('[data-review-scenario]:visible').last.click();page.wait_for_function("document.querySelector('button[data-view=afterChart]')?.getAttribute('aria-pressed')==='true' && document.querySelector('#afterChart svg .node')",timeout=15000)
 page.wait_for_timeout(300)
 box=page.locator('#afterChart').bounding_box();print('SAVED VIEW',box);assert box and box['height']>100
 node_boxes=page.locator('#afterChart svg .node').evaluate_all('(ns)=>ns.map(n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height}})');assert any(n['x']<box['x']+box['width'] and n['x']+n['width']>box['x'] and n['y']<box['y']+box['height'] and n['y']+n['height']>box['y'] for n in node_boxes)
 page.locator('nav button[data-page=ask]').click();page.wait_for_timeout(250)
 offset=page.locator('.chat-transcript:visible').evaluate("e=>{const r=[...e.querySelectorAll('.chat-assistant')].at(-1).getBoundingClientRect();return r.top-e.getBoundingClientRect().top}");print('LATEST ANSWER OFFSET',offset);assert -4<=offset<=24
 page.locator('[data-review-scenario]:visible').last.click();page.wait_for_selector('#afterChart svg .node',state='visible');page.locator('#executiveReportButton').click();page.wait_for_selector('.ww-executive-dialog [data-download="pdf"]:enabled',timeout=15000)
 assert 'AI-written report ready' in page.locator('[data-status]').inner_text(),page.locator('[data-status]').inner_text()
 assert 'Management should assess' in page.locator('#ww-report-text').input_value()
 print('REPORT IMAGES',page.locator('.ww-executive-dialog img').count());assert page.locator('.ww-executive-dialog img').count()>0
 for fmt in ['pdf','docx']:
  with page.expect_download(timeout=15000) as download:
   page.locator(f'.ww-executive-dialog [data-download="{fmt}"]').click()
  path=download.value.path();print('DOWNLOAD',fmt,path.stat().st_size);assert path.stat().st_size>1000
 page.locator('[data-close]:visible').click()
 page.locator('nav button[data-page=retention]').click();page.wait_for_timeout(700)
 print('RETENTION scroll',page.locator('#content').evaluate('e=>[e.scrollHeight,e.clientHeight,getComputedStyle(e).overflowY]'))
 assert page.locator('#content').evaluate('e=>{e.scrollTop=e.scrollHeight;return e.scrollTop>0}')
 assert question not in page.locator('.chat-transcript:visible').inner_text()
 page.locator('.chat-composer textarea:visible').fill('Retention test question');page.locator('.chat-composer textarea:visible').press('Enter');page.wait_for_function("document.querySelector('.chat-transcript')?.innerText.includes('Hello. I can help')")
 page.locator('nav button[data-page=data]').click();page.wait_for_timeout(500);assert 'Retention test question' not in page.locator('.chat-transcript:visible').inner_text()
 page.locator('.chat-composer textarea:visible').fill('Data quality test question');page.locator('.chat-composer textarea:visible').press('Enter');page.wait_for_function("document.querySelector('#globalChat .chat-transcript')?.innerText.includes('Hello. I can help')")
 page.locator('nav button[data-page=retention]').click();page.wait_for_timeout(400);assert 'Retention test question' in page.locator('.chat-transcript:visible').inner_text();assert 'Data quality test question' not in page.locator('.chat-transcript:visible').inner_text()
 print('Separate histories and shared context',any(x[0]=='advice' and 'related_workspace_context_untrusted' in str(x[1]) for x in requests));assert any(x[0]=='advice' and 'related_workspace_context_untrusted' in str(x[1]) for x in requests)
 print('provider calls',len(requests),'page errors',errors);assert not errors
 b.close()
server.should_exit=True;thread.join(3)
