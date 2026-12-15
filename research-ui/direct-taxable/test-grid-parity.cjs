"use strict";
const fs=require("node:fs"),assert=require("node:assert/strict"),{researchGrid}=require("./direct-input.js");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));
let trials=0;
for(const c of cases){
 assert.deepEqual(researchGrid(c.input,c.municipality),c.expected);
 for(const q of c.trials){assert.deepEqual(researchGrid(c.input,c.municipality,q.donation),q.expected);trials++;}
 for(const donation of [1999,2500,c.expected.grid_upper+1000])assert.equal(researchGrid(c.input,c.municipality,donation).status,"HOLD");
}
console.log("DIRECT_TAXABLE_PYTHON_JS_TRIAL_PARITY_PASS "+trials+" synthetic trials");
console.log("DIRECT_TAXABLE_PYTHON_JS_GRID_PARITY_PASS "+cases.length+" synthetic cases; no production ceiling");
