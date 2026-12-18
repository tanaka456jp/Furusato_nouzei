"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs");
const {housingTrial,housingMaximum,housingComparison}=require("./salary-return.js");
const fixture=JSON.parse(fs.readFileSync(process.argv[2],"utf8"));
assert.equal(fixture.syntheticOnly,true);assert.equal(fixture.release,"HOLD");assert.equal(fixture.housingCases.length,24);
for(const q of fixture.housingCases){
 const r=housingTrial(q.web,q.cells.B63,q.webHousing),e=q.expected;
 const max=housingMaximum(q.web,q.webHousing);
 assert.equal(max.status,"RESEARCH");assert.equal(max.certifiedLimit,null);
 assert.deepEqual([max.upper,max.maximum,max.cost,max.nextGridCost],[e.B54,e.B55,e.B56,e.B57]);
 assert.equal(r.status,"RESEARCH");assert.equal(r.certifiedLimit,null);
 for(const [a,b] of [[r.nationalSaving,e.B23],[r.localSaving,e.B24],[r.additionalUnusedHousing,e.B25],[r.cost,e.B27],[r.before.cap,e.B14],[r.after.cap,e.C14],[r.before.national,e.B16],[r.after.national,e.C16],[r.before.local,e.B19],[r.after.local,e.C19],[r.before.unused,e.B20],[r.after.unused,e.C20]])assert.ok(Math.abs(a-b)<1e-8,JSON.stringify({a,b,q}));
 for(const patch of [{reviewed:false},{moveYear:2015},{acquisition:"unknown"},{possible:0},{basic:0}])assert.equal(housingTrial(q.web,q.cells.B63,{...q.webHousing,...patch}).status,"HOLD");
 assert.equal(housingTrial({...q.web,relativeSpecialIncome:1},q.cells.B63,q.webHousing).status,"HOLD");
}
console.log("HOUSING_WEB_PYTHON_PARITY_PASS cases=24 gates=144; synthetic only");

console.log("HOUSING_WEB_MAXIMUM_PARITY_PASS cases=24; synthetic only");

assert.equal(fixture.comparisonCases.length,48);
for(let i=0;i<48;i++){
 const q=fixture.housingCases[Math.floor(i/2)],v=fixture.comparisonCases[i];
 const filing={recipientCount:v.housing.B38,filingRequired:false,otherReturnPlanned:false,applicationConfirmed:true,netMedical:q.cells.B53};
 const r=housingComparison(q.web,q.cells.B63,q.webHousing,filing);
 assert.equal(r.status,"RESEARCH");assert.equal(r.certifiedLimit,null);
 if(v.expected===null)assert.deepEqual([r.oneStopCost,r.difference,r.comparison],[null,null,null]);
 else assert.deepEqual([r.returnCost,r.oneStopCost,r.difference,r.comparison],[v.expected.B43,v.expected.B44,v.expected.B45,{"ワンストップが低額":"ONE_STOP_LOWER","確定申告が低額":"RETURN_LOWER","同額":"EQUAL"}[v.expected.B46]]);
 for(const patch of [{filingRequired:true},{otherReturnPlanned:true},{applicationConfirmed:false}])assert.equal(housingComparison(q.web,q.cells.B63,q.webHousing,{...filing,...patch}).comparison,null);
}
console.log("HOUSING_WEB_COMPARISON_PARITY_PASS cases=48 gates=144; synthetic only");
