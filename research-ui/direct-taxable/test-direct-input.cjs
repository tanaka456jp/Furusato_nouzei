"use strict";
const assert=require("node:assert/strict"),{validate}=require("./direct-input.js");
const valid={year:2026,mode:"same",nationalOrdinary:5100000,nationalLong:51000000,residentOrdinary:null,residentLong:null,totalIncome:57000000,personalDifference:0,remainder:null,confirmed:true};
assert.deepEqual(validate(valid),{status:"RESEARCH_INPUT_READY",residentOrdinary:5100000,residentLong:51000000,limit:null});
assert.equal(validate({...valid,mode:"different",residentOrdinary:5000000,residentLong:51000000}).residentOrdinary,5000000);
for(const patch of [{residentOrdinary:0},{mode:"different"},{nationalOrdinary:5100001},{totalIncome:55000000},{personalDifference:-1},{remainder:1000},{confirmed:false},{year:2027},{nationalOrdinary:"5100000"},{nationalLong:NaN}]){
 const r=validate({...valid,...patch});assert.equal(r.status,"HOLD");assert.equal(r.limit,null);
}
console.log("DIRECT_TAXABLE_WEB_INPUT_CONTRACT_PASS; no browser/native acceptance");
