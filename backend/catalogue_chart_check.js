const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=JSON.parse(fs.readFileSync(0,'utf8'));const box={innerHTML:'',querySelectorAll:()=>[]};
const context=vm.createContext({document:{getElementById:()=>box,querySelectorAll:()=>[]},console,s});
let src=fs.readFileSync(__dirname+'/static/app.js','utf8').replace(/\nload\(\);\s*$/,'');vm.runInContext(src,context);
for(const side of ['current','proposed']){
 vm.runInContext(`draw('chart',s.${side},s.${side}.root,Infinity,1,'selected',new Set())`,context);
 const ids=[...box.innerHTML.matchAll(/class="node"[^>]*data-id="([^"]+)"/g)].map(m=>m[1]);
 assert.deepEqual(ids.sort(),s[side].roles.map(r=>r.role_id).sort());
 if(s[side].roles.some(r=>r.secondary_reports_to))assert(box.innerHTML.includes('Secondary functional reporting'));
}
vm.runInContext(`const pair=affectedChartPair(s);draw('afterChart',pair.after,pair.after.root,Infinity,1,'selected',new Set())`,context);
const ids=new Set([...box.innerHTML.matchAll(/class="node"[^>]*data-id="([^"]+)"/g)].map(m=>m[1]));
for(const c of s.changes)if(c.field!=='removed vacant position' && c.field!=='business_priority')assert(ids.has(c.role_id),`Missing affected role ${c.role_id}`);
console.log('Original, proposed and focused SVG node checks passed');
