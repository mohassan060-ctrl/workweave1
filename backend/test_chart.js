// Run with Node.js if available. Tests chart rendering without browser dependencies.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const box={innerHTML:'',querySelectorAll:()=>[]};
const context=vm.createContext({document:{getElementById:()=>box,querySelectorAll:()=>[]},console});
let src=fs.readFileSync(__dirname+'/static/app.js','utf8').replace(/\nload\(\);\s*$/,'');vm.runInContext(src,context);
vm.runInContext(`const s={root:'R0',roles:Array.from({length:80},(_,i)=>({role_id:'R'+i,reports_to:i?'R'+(i-1):'',job_title:'Role '+i,department:'Operations',span:i<79?1:0,depth:i+1,status:'occupied'}))};
const opts=levelOptions(80);draw('chart',s,s.root,Infinity,1,'selected',new Set());`,context);
assert.equal((box.innerHTML.match(/class="node"/g)||[]).length,80);
assert(box.innerHTML.includes('L80'));
assert.equal(vm.runInContext('orientation',context),'landscape');
function coords(id){const match=box.innerHTML.match(new RegExp('data-id="'+id+'"><title>[^<]*</title><rect x="([^"]+)" y="([^"]+)"'));assert(match,`Missing coordinates for ${id}`);return [+match[1],+match[2]];}
assert(coords('R0')[1]<coords('R1')[1]);assert.equal(coords('R0')[0],coords('R1')[0]);assert(vm.runInContext('opts.includes(\'value="80"\') && opts.includes("All levels (1–80)")',context));
vm.runInContext(`orientation='horizontal';draw('chart',s,s.root,Infinity,1,'selected',new Set());`,context);assert.equal((box.innerHTML.match(/class="node"/g)||[]).length,80);
assert(coords('R0')[0]<coords('R1')[0]);assert.equal(coords('R0')[1],coords('R1')[1]);
vm.runInContext(`draw('chart',s,s.root,12,1,'selected',new Set());`,context);assert.equal((box.innerHTML.match(/class="node"/g)||[]).length,12);
vm.runInContext(`draw('chart',s,s.root,Infinity,1,'selected',new Set(['R4']));`,context);assert.equal((box.innerHTML.match(/class="node"/g)||[]).length,5);
console.log('Chart tests passed: 80 levels, both orientations, selected depth and collapsed branch.');

// Current and proposed diagrams share the same top-down renderer; siblings are side by side.
vm.runInContext(`orientation='landscape';const branched={root:'CEO',roles:[{role_id:'CEO',reports_to:'',job_title:'CEO',department:'Executive',span:2,depth:1,status:'occupied'},{role_id:'A',reports_to:'CEO',job_title:'Finance',department:'Finance',span:0,depth:2,status:'occupied'},{role_id:'B',reports_to:'CEO',job_title:'HR',department:'HR',span:0,depth:2,status:'occupied',_change:'new'}]};draw('beforeChart',branched,branched.root,Infinity,1,'selected',new Set());`,context);
assert(coords('CEO')[1]<coords('A')[1]);assert.equal(coords('A')[1],coords('B')[1]);assert(coords('A')[0]<coords('CEO')[0]&&coords('CEO')[0]<coords('B')[0]);
vm.runInContext(`draw('afterChart',branched,branched.root,Infinity,1,'selected',new Set());`,context);
assert(coords('CEO')[1]<coords('B')[1]);assert(box.innerHTML.includes('#d8e7ff'));console.log('Top-down coordinate checks passed for default, current and proposed charts.');

// Verify scale bounds, cursor anchoring and mouse-wheel mode with a minimal DOM mock.
vm.runInContext(`
const navSvg={viewBox:{baseVal:{width:1000,height:500}},width:1000,height:500,setAttribute(k,v){this[k]=Number(v)},getBoundingClientRect(){return {left:100-navBox.scrollLeft,top:50-navBox.scrollTop}}};
const listeners={};const navBox={id:'test',_chartScale:1,clientLeft:0,clientTop:0,clientHeight:400,clientWidth:600,scrollLeft:50,scrollTop:20,querySelector:()=>navSvg,getBoundingClientRect:()=>({left:100,top:50}),setAttribute(){},addEventListener(k,f){listeners[k]=f}};
bindChartNavigation(navBox,'test');chartScaleAt(navBox,2,200,150);
`,context);
assert.equal(vm.runInContext('navBox._chartScale',context),2);
assert.equal(vm.runInContext('navBox.scrollLeft',context),200);
assert.equal(vm.runInContext('navBox.scrollTop',context),140);
vm.runInContext(`listeners.wheel({deltaY:100,deltaX:0,deltaMode:0,clientX:200,clientY:150,preventDefault(){}})`,context);
assert(vm.runInContext('navBox._chartScale < 2',context));
vm.runInContext(`navBox._wheelMode='scroll';const prior=navBox._chartScale;listeners.wheel({deltaY:100,deltaX:0,deltaMode:0,clientX:200,clientY:150,preventDefault(){}})`,context);
assert(vm.runInContext('navBox._chartScale===prior',context));
vm.runInContext(`chartScaleAt(navBox,100,200,150)`,context);assert.equal(vm.runInContext('navBox._chartScale',context),3);
console.log('Chart navigation checks passed: cursor anchoring, wheel zoom, scroll mode and scale bounds.');

// Verify final management report includes all charts and governed evidence.
vm.runInContext(`reportChart=()=>'<svg></svg>'; const reportScenario={id:'test',status:'Accepted',created:'2026-12-10',source:'Sample',low:3,high:10,question:'Create a new reporting model',proposal:{rationale:'Improve accountability',criteria:['Role clarity'],findings:['Current spans differ'],limitations:['No cost data'],risks:[]},comparison:[],current:branched,proposed:branched,changes:[],implementation:[],system_risks:[],decision:{action:'Review design',owner:'HR Director',review_date:'2027-01-01'}}; const reportHTML=scenarioReportHTML(reportScenario);`,context);
assert.equal(vm.runInContext('(reportHTML.match(/<svg>/g)||[]).length',context),3);assert(vm.runInContext('reportHTML.includes("Role clarity") && reportHTML.includes("HR Director") && reportHTML.includes("No cost data")',context));assert.throws(()=>vm.runInContext('scenarioReportHTML({...reportScenario,status:"Draft"})',context));console.log('Report markup checks passed: accepted-only, three chart sections, criteria, limitations and decision.');
vm.runInContext(`chartOverlays.chart='span';draw('chart',branched,branched.root,Infinity,1,'selected',new Set());`,context);assert(box.innerHTML.includes('#edf1f3'));assert(box.innerHTML.includes('Non-manager'));vm.runInContext(`chartOverlays.chart='vacancy';draw('chart',branched,branched.root,Infinity,1,'selected',new Set());`,context);assert(box.innerHTML.includes('#e7ecef'));console.log('New overlay checks passed: span and vacancy.');

vm.runInContext(`chartOverlays.afterChart='default';const movedScenario={current:branched,proposed:{...branched,roles:branched.roles.map(r=>r.role_id==='A'?{...r,reports_to:'B',depth:3}:r)},changes:[{role_id:'A',field:'reports_to'}]};const movedChart=changeChart(movedScenario,true);draw('afterChart',movedChart,movedChart.root,Infinity,1,'selected',new Set());`,context);
assert(box.innerHTML.includes('#fef0d6'));assert(box.innerHTML.includes('stroke="#b45309"'));assert(box.innerHTML.includes('stroke-dasharray="6 3"'));assert(box.innerHTML.includes('Moved'));console.log('Moved reporting-line highlighting passed.');
vm.runInContext(`const matrix={...branched,roles:branched.roles.map(r=>r.role_id==='B'?{...r,secondary_reports_to:'A'}:r)};draw('afterChart',matrix,matrix.root,Infinity,1,'selected',new Set());`,context);
assert(box.innerHTML.includes('Secondary functional reporting'));assert(box.innerHTML.includes('stroke-dasharray="7 4"'));
vm.runInContext(`const removedScenario={current:branched,proposed:{...branched,roles:branched.roles.filter(r=>r.role_id!=='B')},changes:[{role_id:'B',field:'removed vacant position'}]};const removalPair=affectedChartPair(removedScenario);`,context);
assert(vm.runInContext(`removalPair.before.roles.some(r=>r.role_id==='B') && !removalPair.after.roles.some(r=>r.role_id==='B') && hasStructuralChange(removedScenario)`,context));
console.log('Functional-reporting SVG and removed-position comparison checks passed.');
