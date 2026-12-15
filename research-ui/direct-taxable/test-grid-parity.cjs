"use strict";
const fs=require("node:fs"),assert=require("node:assert/strict"),{researchGrid,crossBucketTrial,crossBucketGrid}=require("./direct-input.js");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));
let trials=0,cross=0;
for(const c of cases){
 assert.deepEqual(researchGrid(c.input,c.municipality),c.expected);
 assert.equal(crossBucketGrid(c.input,c.municipality,0,0).status,"HOLD");
 assert.deepEqual(crossBucketGrid({...c.input,remainder:0},c.municipality,0,0),c.cross_grid);
 assert.equal(crossBucketGrid({...c.input,remainder:0},c.municipality,0,1).status,"HOLD");
 for(const q of c.cross){
  assert.deepEqual(crossBucketTrial(c.input,c.municipality,q.donation,0,0),q.expected);
  assert.equal(crossBucketTrial(c.input,c.municipality,q.donation,0,null).status,"HOLD");
  cross++;
 }
 for(const q of c.trials){assert.deepEqual(researchGrid(c.input,c.municipality,q.donation),q.expected);trials++;}
 for(const donation of [1999,2500,c.expected.grid_upper+1000])assert.equal(researchGrid(c.input,c.municipality,donation).status,"HOLD");
}
assert.ok(cross>0);
console.log("DIRECT_TAXABLE_CROSS_GRID_PARITY_PASS "+cases.length+" synthetic cases; no certified maximum");
console.log("DIRECT_TAXABLE_CROSS_BUCKET_PARITY_PASS "+cross+" synthetic trials; no production output");
console.log("DIRECT_TAXABLE_PYTHON_JS_TRIAL_PARITY_PASS "+trials+" synthetic trials");
console.log("DIRECT_TAXABLE_PYTHON_JS_GRID_PARITY_PASS "+cases.length+" synthetic cases; no production ceiling");
