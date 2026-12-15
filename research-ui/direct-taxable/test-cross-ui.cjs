"use strict";
// Isolated mock DOM event wiring; not a real browser or native acceptance.
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),{validate,researchGrid,crossBucketTrial}=require("./direct-input.js");
const ids=["case","year","mode","nationalOrdinary","nationalLong","residentOrdinary","residentLong","totalIncome","personalDifference","remainder","landRemainder","confirmed","municipality","trialDonation","status","researchResult","research","trialResult","trial"];
const nodes=Object.fromEntries(ids.map(id=>[id,{value:"",checked:false,disabled:false,textContent:"",listeners:{},get valueAsNumber(){return this.value===""?NaN:Number(this.value);},addEventListener(k,f){this.listeners[k]=f;}}]));
const window={DirectTaxableResearch:{validate,researchGrid,crossBucketTrial},addEventListener(){}};
vm.runInNewContext(fs.readFileSync(require("node:path").join(__dirname,"direct-input-ui.js"),"utf8"),{window,document:{getElementById:id=>nodes[id]},queueMicrotask});
const set=(id,value)=>nodes[id].value=String(value),change=()=>nodes.case.listeners.input();
for(const [id,value] of Object.entries({year:2026,mode:"same",nationalOrdinary:100000,nationalLong:50000000,totalIncome:52000000,personalDifference:0,municipality:"standard",trialDonation:103000}))set(id,value);
nodes.confirmed.checked=true;change();
nodes.trial.listeners.click();assert.match(nodes.trialResult.textContent,/端数を確認/);
set("remainder",0);set("landRemainder",0);change();
assert.equal(nodes.trialResult.textContent,"");nodes.trial.listeners.click();
assert.match(nodes.trialResult.textContent,/一般長期譲渡への控除 1,000円/);
set("landRemainder",1);change();assert.equal(nodes.trialResult.textContent,"");
nodes.trial.listeners.click();assert.match(nodes.trialResult.textContent,/端数を確認/);
set("trialDonation",101000);change();nodes.trial.listeners.click();
assert.match(nodes.trialResult.textContent,/所得税軽減/);assert.doesNotMatch(nodes.trialResult.textContent,/一般長期譲渡への控除/);
console.log("DIRECT_TAXABLE_CROSS_BUCKET_UI_WIRING_PASS; mock DOM only");
