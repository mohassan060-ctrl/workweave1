// Local structural diagnosis: scope, vacancy, no-manager and scenario cases.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const ctx=vm.createContext({document:{querySelectorAll:()=>[],getElementById:()=>null},console});
vm.runInContext(fs.readFileSync(__dirname+'/static/app.js','utf8').replace(/\nload\(\);\s*$/,''),ctx);
const roles=[{department:'Executive',depth:1,span:2,span_flag:'Low',status:'occupied'},{department:'Finance',sub_department:'Accounts',depth:2,span:1,span_flag:'Low',status:'occupied'},{department:'Finance',sub_department:'Accounts',depth:3,span:0,span_flag:'Not a manager',status:'vacant'},{department:'HR',depth:2,span:0,span_flag:'Not a manager',status:'occupied'}];
ctx.roles=roles;
const get=(expr)=>JSON.parse(vm.runInContext('JSON.stringify('+expr+')',ctx));
assert.deepStrictEqual(get('odDiagnosis(roles)'),{positions:4,occupied:3,levels:3,average:1.5,flags:2,below:2,above:0});
assert.deepStrictEqual(get("odDiagnosis(roles,'Finance','Accounts')"),{positions:2,occupied:1,levels:3,average:1,flags:1,below:1,above:0});
assert.deepStrictEqual(get("odDiagnosis(roles,'HR')"),{positions:1,occupied:1,levels:2,average:null,flags:0,below:0,above:0});
assert.deepStrictEqual(get("odDiagnosis(roles,'Not present')"),{positions:0,occupied:0,levels:null,average:null,flags:0,below:0,above:0});
assert.equal(get("odDiagnosis(roles.map((r,i)=>i===1?{...r,span:11,span_flag:'High'}:r)).above"),1);
console.log('OD diagnosis tests passed: totals, scope, vacancy, empty group, no manager, changed span.');
