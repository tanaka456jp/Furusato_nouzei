"use strict";
/** Local-only browser DOM acceptance with FICTIONAL taxpayers, never user data. */
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path");
const {JSDOM}=require("../../gas/node_modules/jsdom");
const root=path.resolve(__dirname,"../dist");
const win=new JSDOM(fs.readFileSync(path.join(root,"index.html"),"utf8"),{
 url:"https://offline.invalid/",runScripts:"outside-only"
}).window;
const script=name=>fs.readFileSync(path.join(root,name),"utf8");
win.fetch=()=>{throw Error("NO_EXTERNAL_NETWORK_ALLOWED");};
win.eval(script("engine.js"));
win.eval(script("resident-levy.js"));
win.eval(script("family-deductions.js"));
win.eval(script("insurance-deductions.js"));
for(const name of ["other-deductions.js","medical-deductions.js","salary-adjustment.js"])win.eval(script(name));
win.eval(script("family-tax.js"));
win.eval(script("family-source.js"));
win.eval(script("app.js"));
win.eval(script("batch-core.js"));
const candidatesA={salaryGross:5000000,salaryIncomeReference:3560000,
 deductionsReference:1430000,socialInsurance:750000};
const candidatesB={salaryGross:7000000,salaryIncomeReference:5200000,
 deductionsReference:1670000,socialInsurance:1000000};
let injectedReadError=null,injectedReviewFailure=false,injectTwoUp=false;
const reviews=[
 {year:2025,eligibleForManualTransfer:true,
  candidates:candidatesA,recipientName:"架空一郎"},
 {year:2026,eligibleForManualTransfer:true,
  candidates:candidatesB,recipientName:"架空二郎"}
];
win.FurusatoBatchPdf={
 maxBytes:8*1024*1024,
 beginBatch:()=>true,endBatch:()=>{},
 open:async()=>({session:{},document:{numPages:2}}),
 readPage:async(_doc,_session,page)=>{
  if(injectTwoUp&&page===1)return [reviews[0],{...reviews[1],recipientName:"架空右側"}];
  if(page===2&&injectedReadError)throw injectedReadError;
  if(page===2&&injectedReviewFailure)return {eligibleForManualTransfer:false,reasons:["BILINGUAL_RECHECK_FAILED"]};
  return reviews[page-1];
 },
 close:async()=>{},cancel:()=>{}
};
win.eval(script("batch.js"));
const d=win.document;
const choose=(idx,key)=>d.querySelector(
 '#batchRows [data-row="'+idx+'"][data-field="'+key+'"]');
const ev=(type,element)=>element.dispatchEvent(
 new win.Event(type,{bubbles:true,cancelable:true}));
function change(idx,key,value){
 const field=choose(idx,key);
 if(field.type==="checkbox")field.checked=!!value;
 else field.value=String(value);
 ev("change",field);
}
function type(idx,key,value){
 const field=choose(idx,key);field.value=String(value);
 ev("input",field);
}
(async()=>{
 const year=d.querySelector('#calculator select[name="year"]');
 year.value="2026";
 const pdf=d.getElementById("batchPdf");
 Object.defineProperty(pdf,"files",{configurable:true,value:[{
  type:"application/pdf",size:1024
 }]});
 d.getElementById("batchScan").click();
 // Two async pages and final UI render must complete.
 for(let n=0;n<12&&d.querySelectorAll("#batchRows tr").length<2;n++)
  await new Promise(resolve=>setImmediate(resolve));
 assert.equal(d.querySelectorAll("#batchRows tr").length,2);
 assert.match(d.getElementById("batchStatus").textContent,/確認候補2ページ、原票確認待ち0ページ、読取不能0ページ/);
 const headers=[...d.querySelectorAll("#batchTable th")];
 for(const tr of d.querySelectorAll("#batchRows tr")){
  assert.equal(tr.children.length,headers.length);
  [...tr.children].forEach((td,i)=>{
   assert.equal(td.dataset.columnLabel,headers[i].textContent.trim());
   assert.equal(td.getAttribute("headers"),headers[i].id);
   assert.equal(td.getAttribute("role"),"cell");
  });
 }
 assert.equal(d.querySelector("#batchRows tr .batch-high-result").dataset.mobileEmpty,"true");
 assert.equal(d.querySelector("#batchRows tr .batch-result").dataset.mobileEmpty,undefined);
 assert.equal(choose(0,"label").value,"架空一郎");
 assert.equal(choose(1,"label").value,"架空二郎");
 assert.equal(choose(0,"sourceYear").value,"2025");
 assert.equal(choose(0,"year").value,"2026");
 assert.equal(choose(0,"deductionsReference").value,"1430000");
 assert.equal(choose(0,"municipality").value,"");
 d.querySelector('[data-confirm-basic="0"]').click();assert.equal(choose(0,"confirmed").checked,false);
 choose(0,"municipality").focus();
 change(0,"municipality","standard");
 assert.equal(d.activeElement,choose(0,"municipality"),"Selecting a municipality must preserve keyboard focus");
 const confirmAfterEdit=d.querySelector('[data-confirm-basic="0"]');
 const editedSalary=choose(0,"salaryGross");
 editedSalary.focus();
 type(0,"salaryGross","5100000");
 type(0,"salaryGross","5000000");
 ev("change",editedSalary);
 assert.equal(choose(0,"salaryGross"),editedSalary,"Finishing an amount edit must keep its row controls mounted");
 assert.equal(d.querySelector('[data-confirm-basic="0"]'),confirmAfterEdit);
 confirmAfterEdit.click();
 assert.equal(choose(0,"confirmed").checked,true);assert.equal(choose(0,"noExclusions").checked,true);assert.equal(choose(0,"forecastReviewed").checked,true);
 assert.equal(choose(0,"familyReviewed").checked,false);assert.equal(choose(1,"confirmed").checked,false);
 change(0,"socialInsurance","750000");assert.equal(choose(0,"confirmed").checked,false);
 change(0,"municipality","standard");
 change(0,"deductionsReference","1790000");
 change(0,"confirmed",true);
 change(0,"noExclusions",true);
 d.getElementById("batchCalculate").click();
 assert.match(d.querySelector("#batchRows tr").textContent,/HOLD/);
 assert.doesNotMatch(d.querySelector("#batchRows tr").textContent,/57,000円/);
 change(0,"forecastReviewed",true);
 d.getElementById("batchCalculate").click();
 assert.match(d.querySelector("#batchRows tr").textContent,/57,000円/);
 assert.match(d.querySelector("#batchRows tr").textContent,/前年参考概算/);
 assert.doesNotMatch(d.querySelector("#batchRows tr:nth-child(2)").textContent,/109,000円/);
 change(1,"municipality","designated");
 change(1,"confirmed",true);
 change(1,"noExclusions",true);
 d.getElementById("batchCalculate").click();
 assert.match(d.querySelector("#batchRows tr:nth-child(2)").textContent,/109,000円/);
 const second=d.querySelector("#batchRows tr:nth-child(2)");
 assert.equal(second.children[7].className,"batch-deduction-applied");
 assert.equal(second.children[7].textContent,"1,670,000円");
 assert.equal(second.children[8].querySelector("input").dataset.field,"socialInsurance");
 assert.equal(second.children[8].querySelector("input").value,"1000000");
 assert.equal(second.querySelector(".batch-resident-levy").textContent,"374,500円");
 assert.equal(second.children.length,d.querySelectorAll("#batchTable th").length);
 assert.equal(second.querySelector(".batch-trial-status").textContent,"確定申告参考");
 type(1,"trialInput","120000");
 assert.equal(choose(1,"confirmed").checked,true);
 assert.equal(d.querySelector("#batchRows tr:nth-child(2) .batch-result").textContent,"—");
 assert.equal(d.getElementById("batchDownload").disabled,true);
 d.getElementById("batchCalculate").click();
 const current=()=>d.querySelector("#batchRows tr:nth-child(2)");
 assert.deepEqual([...current().querySelectorAll(".batch-comparison")].map(x=>x.textContent),
 ["109,000円","109,000円","120,000円","9,104円","7,104円"]);
 choose(1,"trialInput").value="3000";
 win.dispatchEvent(new win.Event("beforeprint"));
 assert.equal(current().querySelector(".batch-trial-status").textContent,"HOLD");
 assert.ok([...current().querySelectorAll(".batch-comparison")].every(x=>x.textContent==="—"));
 d.getElementById("batchCalculate").click();
 assert.equal(current().querySelector(".batch-trial-status").textContent,"確定申告参考");
 assert.match(current().textContent,/1,896円/);
 // All select editors except the separately printed mortgage cap have
 // a print-only mirror, including the two new insurance eligibility fields.
 const printedSelects=[...current().querySelectorAll("select:not([data-field=mortgageCapClass])")];
 assert.equal(printedSelects.length,6);
 assert.equal(current().querySelectorAll(".batch-print-value").length,6);
 for(const select of printedSelects)assert.equal(select.parentNode.querySelector(".batch-print-value").textContent,select.selectedOptions[0].textContent);
 for(const prefix of ["source","target"])assert.equal(choose(1,prefix+"Insurance_otherClaimUnder23").value,"");
 type(0,"label","架空改姓");
 assert.doesNotMatch(d.querySelector("#batchRows tr:nth-child(1)").textContent,/57,000円/,
  "A name edit must erase stale amount without losing keyboard focus");
 assert.match(d.querySelector("#batchRows tr:nth-child(1)").textContent,/HOLD/);
 assert.match(d.querySelector("#batchRows tr:nth-child(2)").textContent,/109,000円/,
  "Unrelated taxpayer retains their last estimate");
 assert.equal(d.getElementById("batchDownload").disabled,true);
 change(0,"label","架空改姓");
 assert.equal(choose(0,"confirmed").checked,false);
 assert.equal(choose(0,"forecastReviewed").checked,false);
 assert.equal(d.getElementById("batchDownload").disabled,true);
 change(1,"municipality","standard");
 assert.equal(choose(1,"confirmed").checked,false);
 assert.equal(d.querySelector("#batchRows tr:nth-child(2) .batch-result").textContent,"—");
 assert.equal(d.querySelector("#batchRows tr:nth-child(2) .batch-resident-levy").textContent,"—");
 // A newly read family slip is independent of the previous two rows.
 reviews[0]={year:2025,eligibleForManualTransfer:true,sourceIndicators:{hasDependents:true},
  candidates:{salaryGross:6500000,salaryIncomeReference:4760000,socialInsurance:1340000,deductionsReference:3030000}};
 d.getElementById("batchScan").click();
 for(let n=0;n<12&&d.querySelectorAll("#batchRows tr").length<2;n++)
  await new Promise(resolve=>setImmediate(resolve));
 change(0,"municipality","standard");
 change(0,"familySourceText","S,40,600000\nR,20,600000,0");
 d.querySelector('[data-copy-family="0"]').click();
 assert.equal(choose(0,"familyTargetText").value,"S,41,600000\nR,21,600000,0");
 assert.equal(choose(0,"familyReviewed").checked,false);assert.equal(choose(1,"familyTargetText").value,"");
 change(0,"confirmed",true);change(0,"noExclusions",true);change(0,"forecastReviewed",true);
 d.getElementById("batchCalculate").click();
 assert.equal(d.querySelector("#batchRows tr .batch-result").textContent,"—");
 change(0,"familyReviewed",true);
 d.getElementById("batchCalculate").click();
 assert.equal(d.querySelector("#batchRows tr .batch-result").textContent,"53,000円");
 assert.deepEqual([...d.querySelectorAll("#batchRows tr:first-child .batch-family-result")].map(x=>x.textContent),
  ["3,030,000円","1,010,000円","780,000円"]);
 assert.equal(d.querySelector("#batchRows tr:nth-child(2) .batch-result").textContent,"—");
 choose(0,"familySourceText").value="なし";
 win.dispatchEvent(new win.Event("beforeprint"));
 assert.equal(d.querySelector("#batchRows tr .batch-result").textContent,"—");
 assert.ok([...d.querySelectorAll("#batchRows tr:first-child .batch-family-result")].every(x=>x.textContent==="—"));
 assert.equal(d.getElementById("batchDownload").disabled,true);
 reviews[0]={year:2025,eligibleForManualTransfer:true,sourceIndicators:{hasDependents:true,hasLifeInsurance:true,hasEarthquakeInsurance:true},
  candidates:{salaryGross:6500000,salaryIncomeReference:4760000,socialInsurance:1340000,deductionsReference:3120000}};
 d.getElementById("batchScan").click();
 for(let n=0;n<12&&d.querySelectorAll("#batchRows tr").length<2;n++)
  await new Promise(resolve=>setImmediate(resolve));
 change(0,"municipality","standard");
 change(0,"familySourceText","S,40,600000\nR,20,600000,0");
 change(0,"familyTargetText","S,41,600000\nR,21,600000,0");
 change(0,"sourceInsurance_generalNew","120000");change(0,"sourceInsurance_earthquake","50000");
 change(0,"targetInsurance_generalOld","12345");change(0,"insuranceReviewed",true);
 d.querySelector('[data-copy-premiums="0"]').click();
 assert.equal(choose(0,"targetInsurance_generalNew").value,"120000");
 assert.equal(choose(0,"targetInsurance_earthquake").value,"50000");
 assert.equal(choose(0,"targetInsurance_generalOld").value,"");
 assert.equal(choose(0,"insuranceReviewed").checked,false);
 assert.equal(choose(1,"targetInsurance_generalNew").value,"");
 change(0,"confirmed",true);change(0,"noExclusions",true);change(0,"forecastReviewed",true);change(0,"familyReviewed",true);
 d.getElementById("batchCalculate").click();
 assert.equal(d.querySelector("#batchRows tr .batch-result").textContent,"—");
 change(0,"insuranceReviewed",true);
 change(1,"municipality","standard");change(1,"confirmed",true);change(1,"noExclusions",true);
 d.getElementById("batchCalculate").click();
 assert.equal(d.querySelector("#batchRows tr .batch-result").textContent,"51,000円");
 assert.equal(current().querySelector(".batch-result").textContent,"109,000円");
 assert.deepEqual([...d.querySelectorAll("#batchRows tr:first-child .batch-insurance-result")].map(x=>x.textContent),
  ["90,000円","60,000円","28,000円","50,000円","25,000円","適用"]);
 assert.equal(d.querySelector("#batchRows tr").children.length,d.querySelectorAll("#batchTable th").length);
 // New eligibility selector participates in stale-result/print protection,
 // without invalidating the unrelated taxpayer.
 change(0,"targetInsurance_otherClaimUnder23","yes");
 assert.equal(choose(0,"insuranceReviewed").checked,false);
 assert.equal(d.querySelector("#batchRows tr .batch-result").textContent,"—");
 assert.equal(current().querySelector(".batch-result").textContent,"109,000円");
 assert.equal(d.getElementById("batchDownload").disabled,true);
 change(0,"targetInsurance_otherClaimUnder23","");
 for(const key of ["confirmed","noExclusions","forecastReviewed","familyReviewed","insuranceReviewed"])change(0,key,true);
 d.getElementById("batchCalculate").click();
 assert.equal(d.querySelector("#batchRows tr .batch-result").textContent,"51,000円");
 choose(0,"sourceInsurance_generalNew").value="0";
 win.dispatchEvent(new win.Event("beforeprint"));
 assert.equal(d.querySelector("#batchRows tr .batch-result").textContent,"—");
 assert.ok([...d.querySelectorAll("#batchRows tr:first-child .batch-insurance-result")].every(x=>x.textContent==="—"));
 assert.equal(current().querySelector(".batch-result").textContent,"109,000円");
 assert.equal(choose(0,"insuranceReviewed").checked,false);
 assert.equal(d.getElementById("batchDownload").disabled,true);
 reviews[0]={year:2025,eligibleForManualTransfer:true,sourceIndicators:{hasDisability:true},
  candidates:{salaryGross:7000000,salaryIncomeReference:5200000,socialInsurance:1000000,deductionsReference:1900000}};
 d.getElementById("batchScan").click();
 for(let n=0;n<12&&d.querySelectorAll("#batchRows tr").length<2;n++)await new Promise(resolve=>setImmediate(resolve));
 change(0,"municipality","standard");
 for(const key of ["familySourceText","familyTargetText"])change(0,key,"なし");
 for(const key of ["otherSourceText","otherTargetText"])change(0,key,"ordinary,none,none,0,0,120000");
 for(const key of ["confirmed","noExclusions","forecastReviewed","familyReviewed","insuranceReviewed"])change(0,key,true);
 d.getElementById("batchCalculate").click();assert.equal(d.querySelector("#batchRows tr .batch-result").textContent,"—");
 change(0,"otherReviewed",true);d.getElementById("batchCalculate").click();
 assert.deepEqual([...d.querySelectorAll("#batchRows tr:first-child .batch-other-result")].map(x=>x.textContent),
  ["390,000円","120,000円","390,000円","380,000円","120,000円","880,000円"]);
 choose(0,"otherSourceText").value="なし";win.dispatchEvent(new win.Event("beforeprint"));
 assert.ok([...d.querySelectorAll("#batchRows tr:first-child .batch-other-result")].every(x=>x.textContent==="—"));
 assert.equal(choose(0,"otherReviewed").checked,false);
 // Direct amount on a basic second row: no additional family confirmations.
 change(1,"medicalNetPaidYen","300000");
 assert.equal(choose(1,"filing").value,"return");
 change(1,"municipality","standard");change(1,"confirmed",true);change(1,"noExclusions",true);
 d.getElementById("batchCalculate").click();
 assert.notEqual(current().querySelector(".batch-result").textContent,"—");
 assert.equal(current().querySelector(".batch-comparison").textContent,"—");
 assert.deepEqual([...current().querySelectorAll(".batch-medical-result")].map(x=>x.textContent),["200,000円","300,000円","100,000円"]);
 assert.equal(d.querySelector("#batchRows tr").children.length,d.querySelectorAll("#batchTable th").length);
 choose(1,"medicalNetPaidYen").value="100000";win.dispatchEvent(new win.Event("beforeprint"));
 assert.ok([...current().querySelectorAll(".batch-medical-result")].every(x=>x.textContent==="—"));
 assert.equal(current().querySelector(".batch-result").textContent,"—");
 // High-salary source: G46/G47, independently claimed eligible child, no blank detail review.
 reviews[0]={year:2025,eligibleForManualTransfer:true,sourceIndicators:{hasIncomeAdjustment:true},candidates:{salaryGross:9000000,salaryIncomeReference:7000000,socialInsurance:1000000,deductionsReference:1580000}};
 d.getElementById("batchScan").click();
 for(let n=0;n<12&&d.querySelectorAll("#batchRows tr").length<2;n++)await new Promise(resolve=>setImmediate(resolve));
 change(0,"municipality","standard");change(0,"sourceBasicYen","580000");change(0,"sourceAdjustmentYen","50000");
 change(0,"sourceAdjustmentExtras","10,0,0");change(0,"targetAdjustmentExtras","11,0,0");
 for(const key of ["confirmed","noExclusions","forecastReviewed","highReviewed"])change(0,key,true);
 d.getElementById("batchCalculate").click();
 const highFirst=d.querySelector("#batchRows tr");
 assert.notEqual(highFirst.querySelector(".batch-result").textContent,"—");
 assert.deepEqual([...highFirst.querySelectorAll(".batch-high-result")].map(x=>x.textContent),["580,000円","50,000円","620,000円","50,000円","7,000,000円"]);
 assert.ok([...highFirst.querySelectorAll(".batch-high-result")].every(x=>x.dataset.mobileEmpty==="false"));
 assert.equal(highFirst.children.length,d.querySelectorAll("#batchTable th").length);
 choose(0,"sourceAdjustmentYen").value="0";win.dispatchEvent(new win.Event("beforeprint"));
 assert.equal(d.querySelector("#batchRows tr .batch-result").textContent,"—");
 assert.ok([...d.querySelectorAll("#batchRows tr:first-child .batch-high-result")].every(x=>x.textContent==="—"&&x.dataset.mobileEmpty==="true"));
 // Housing credit source audit; a blank possible amount means full applied credit.
 reviews[0]={year:2025,eligibleForManualTransfer:true,sourceIndicators:{hasMortgage:true},candidates:{salaryGross:7000000,salaryIncomeReference:5200000,socialInsurance:1000000,deductionsReference:1630000}};
 d.getElementById("batchScan").click();
 for(let n=0;n<12&&d.querySelectorAll("#batchRows tr").length<2;n++)await new Promise(resolve=>setImmediate(resolve));
 change(0,"municipality","standard");change(0,"mortgageSourceApplied","286500");change(0,"mortgageSourcePossible","500000");
 change(0,"mortgageMoveInYear","2021");change(0,"mortgageCapClass","standard5");
 for(const key of ["confirmed","noExclusions","forecastReviewed","mortgageReviewed"])change(0,key,true);
 d.getElementById("batchCalculate").click();
 const mortgageFirst=d.querySelector("#batchRows tr");
 assert.notEqual(mortgageFirst.querySelector(".batch-result").textContent,"—");
 assert.deepEqual([...mortgageFirst.querySelectorAll(".batch-mortgage-result")].map(x=>x.textContent),["286,500円","500,000円","278,500円","97,500円"]);
 assert.equal(mortgageFirst.children.length,d.querySelectorAll("#batchTable th").length);
 assert.match(mortgageFirst.querySelector(".batch-reason").textContent,/確申：全件探索最大/);
 const economicCells=[...mortgageFirst.querySelectorAll(".batch-economics")];
 assert.equal(economicCells.length,4);
 assert.match(economicCells[0].textContent,/円$/);
 assert.match(economicCells[1].textContent,/^\d+\.\d{2}%$/);
 // Confirm only the supplementary settlement on the same mortgage row.
 change(0,"filing","return");
 for(const key of ["confirmed","noExclusions","forecastReviewed","mortgageReviewed"])change(0,key,true);
 change(0,"settlementYear","2026");change(0,"settlementWithheld","300000");change(0,"settlementAdvance","0");
 d.getElementById("batchCalculate").click();
 const first=()=>d.querySelector("#batchRows tr:first-child");
 assert.equal(first().querySelector(".batch-settlement-status").textContent,"HOLD");
 assert.ok([...first().querySelectorAll(".batch-settlement-result")].every(x=>x.textContent==="—"));
 const limit=first().querySelector(".batch-result").textContent;assert.notEqual(limit,"—");
 change(0,"settlementReviewed",true);d.getElementById("batchCalculate").click();
 assert.equal(first().querySelector(".batch-result").textContent,limit);
 assert.equal(first().querySelector(".batch-settlement-status").textContent,"精算参考");
 assert.equal(first().querySelectorAll(".batch-settlement-result").length,8);
 const se=[...first().querySelectorAll(".batch-settlement-economics")];
 assert.equal(se.length,3);assert.match(se[0].textContent,/円$/);assert.match(se[1].textContent,/^-?\d+\.\d{2}%$/);assert.match(se[2].textContent,/円$/);
 assert.ok([...first().querySelectorAll(".batch-settlement-result")].every(x=>x.textContent.endsWith("円")));
 assert.ok([...d.querySelectorAll("#batchRows tr:nth-child(2) .batch-settlement-result")].every(x=>x.textContent==="—"));
 choose(0,"settlementWithheld").value="0";win.dispatchEvent(new win.Event("beforeprint"));
 assert.equal(choose(0,"settlementReviewed").checked,false);
 assert.ok([...first().querySelectorAll(".batch-settlement-result,.batch-settlement-economics")].every(x=>x.textContent==="—"));
 assert.equal(d.getElementById("batchDownload").disabled,true);
 assert.equal(d.getElementById("batchPrint").disabled,true);
 change(0,"settlementReviewed",true);d.getElementById("batchCalculate").click();
 assert.equal(first().querySelector(".batch-settlement-status").textContent,"精算参考");
 choose(0,"mortgageSourceApplied").value="286499";win.dispatchEvent(new win.Event("beforeprint"));
 assert.equal(d.querySelector("#batchRows tr .batch-result").textContent,"—");
 assert.ok([...d.querySelectorAll("#batchRows tr:first-child .batch-mortgage-result")].every(x=>x.textContent==="—"));
 assert.ok([...d.querySelectorAll("#batchRows tr:first-child .batch-economics")].every(x=>x.textContent==="—"));
 // Partial original G26 and image grid: explicit action, no effect on other recipients.
 for(const [schema,reason] of [["furusato-positioned-gcodes/v1","CODE_G26_AMOUNT_UNVERIFIED"],["furusato-slip-grid-review/v1","GRID_SOCIAL_AMOUNT_UNVERIFIED"]]){
 reviews[0]={schema,year:2025,eligibleForManualTransfer:false,reasons:[reason],candidates:{salaryGross:7000000,salaryIncomeReference:5200000,deductionsReference:630000}};
 d.getElementById("batchScan").click();
 for(let n=0;n<12&&d.querySelectorAll("#batchRows tr").length<2;n++)await new Promise(resolve=>setImmediate(resolve));
 assert.equal(choose(0,"socialInsurance").value,"");
 d.querySelector('[data-confirm-social-zero="0"]').click();
 assert.equal(choose(0,"socialInsurance").value,"0");
 assert.equal(choose(0,"confirmed").checked,false);assert.equal(choose(0,"forecastReviewed").checked,false);
 assert.equal(choose(1,"socialInsurance").value,"1000000");
 assert.equal(d.querySelector("#batchRows tr .batch-result").textContent,"—");
 assert.equal(d.querySelector('[data-confirm-social-zero="0"]'),null);
 }
 // Page-specific reader errors retain no raw text and cannot become a
 // legitimate negative. Other pages stay available for manual confirmation.
 for(const [error,reviewFailure,expected,phase,detail] of [
  [Object.assign(Error("OCR_WORKER_RECOGNIZE"),{ocrPhase:"ORIGINAL"}),false,"OCR_WORKER_RECOGNIZE","ORIGINAL"],
  [Object.assign(Error("OCR_WORKER_RECOGNIZE_WASM_MEMORY"),{ocrPhase:"ORIGINAL"}),false,"OCR_WORKER_RECOGNIZE_WASM_MEMORY","ORIGINAL"],
  ...["WASM_BOUNDS","WASM_OOM","WASM_GROWTH_DENIED"].map(detail=>[Object.assign(Error("OCR_WORKER_RECOGNIZE_WASM_MEMORY"),{ocrPhase:"ORIGINAL",ocrMemoryDetail:detail}),false,"OCR_WORKER_RECOGNIZE_WASM_MEMORY","ORIGINAL",detail]),
  [Object.assign(Error("OCR_WORKER_RECOGNIZE_WASM_MEMORY"),{ocrPhase:"ORIGINAL",ocrMemoryDetail:"PRIVATE_BATCH_SENTINEL"}),false,"OCR_WORKER_RECOGNIZE_WASM_MEMORY","ORIGINAL"],
  [Object.assign(Error("OCR_WORKER_INIT"),{ocrPhase:"JPN_INIT_API",ocrMemoryDetail:"WASM_OOM"}),false,"OCR_WORKER_INIT","JPN_INIT_API"],
  [Object.assign(Error("OCR_WORKER_INIT"),{ocrPhase:"JPN_INIT_API"}),false,"OCR_WORKER_INIT","JPN_INIT_API"],
  [Object.assign(Error("PRIVATE_BATCH_SENTINEL"),{ocrPhase:"PRIVATE_PHASE_SENTINEL"}),false,"BATCH_PAGE_READ",undefined],
  [null,true,"BILINGUAL_RECHECK_FAILED",undefined]
 ]){
  injectedReadError=error;injectedReviewFailure=reviewFailure;
  d.getElementById("batchScan").click();
  for(let n=0;n<30&&d.getElementById("batchScan").disabled;n++)await new Promise(resolve=>setImmediate(resolve));
  const rows=[...d.querySelectorAll("#batchRows tr")];
  assert.equal(rows.length,2);assert.equal(rows[0].dataset.readFailureStage,undefined);
  assert.equal(rows[1].dataset.readFailureStage,expected);
  assert.equal(rows[1].dataset.readFailurePhase,phase);
  assert.equal(rows[1].dataset.readFailureMemoryDetail,detail);
  assert.equal(rows[0].dataset.readFailureMemoryDetail,undefined);
  assert.match(rows[1].querySelector(".batch-reason").textContent,/読取不能：/);
  const completion=d.getElementById("batchStatus").textContent;
  assert.match(completion,/原票確認待ち[01]ページ、読取不能1ページ/);
  assert.doesNotMatch(completion,/PRIVATE_BATCH_SENTINEL|PRIVATE_PHASE_SENTINEL/);
  if(["OCR_WORKER_RECOGNIZE_WASM_MEMORY","OCR_WORKER_INIT"].includes(expected)){
   assert.match(completion,/端末内OCRに障害/);assert.match(completion,/ページを再読み込み/);
   assert.match(rows[1].querySelector(".batch-reason").textContent,/端末内OCR障害/);
  }else assert.doesNotMatch(completion,/ページを再読み込み/);
  assert.equal(d.getElementById("batchCalculate").disabled,false);
  assert.equal(choose(1,"confirmed").disabled,true);
  assert.equal(rows[1].querySelector(".batch-result").textContent,"—");
  assert.doesNotMatch(rows[1].outerHTML,/PRIVATE_BATCH_SENTINEL|PRIVATE_PHASE_SENTINEL/);
 }
 injectedReadError=null;injectedReviewFailure=false;
 d.getElementById("batchScan").click();
 for(let n=0;n<30&&d.getElementById("batchScan").disabled;n++)await new Promise(resolve=>setImmediate(resolve));
 assert.equal(d.querySelector("#batchRows tr:nth-child(2)").dataset.readFailureStage,undefined);
 assert.equal(d.querySelector("#batchRows tr:nth-child(2)").dataset.readFailureMemoryDetail,undefined);
 assert.match(d.getElementById("batchStatus").textContent,/読取不能0ページ/);
 assert.doesNotMatch(d.getElementById("batchStatus").textContent,/端末内OCRに障害/);
 assert.equal(choose(1,"confirmed").disabled,false);
 console.log("PUBLIC_WEB_BATCH_FIXED_FAILURE_DIAGNOSTICS_PASS; synthetic only; HOLD");
 // Mixed physical layout: page 1 contains left/right, page 2 one slip.
 // Reset earlier deliberately damaged fixtures before this independent case.
 reviews[0]={year:2025,eligibleForManualTransfer:true,candidates:candidatesA,recipientName:"架空一郎"};
 reviews[1]={year:2026,eligibleForManualTransfer:true,candidates:candidatesB,recipientName:"架空二郎"};
 injectTwoUp=true;
 d.getElementById("batchScan").click();
 for(let n=0;n<30&&d.getElementById("batchScan").disabled;n++)await new Promise(resolve=>setImmediate(resolve));
 const mixed=[...d.querySelectorAll("#batchRows tr")];
 assert.equal(mixed.length,3);
 assert.deepEqual(mixed.map(row=>row.children[0].textContent),["1（左）","1（右）","2"]);
 assert.equal(choose(0,"label").value,"架空一郎");
 assert.equal(choose(1,"label").value,"架空右側");
 assert.equal(choose(2,"label").value,"架空二郎");
 assert.equal(choose(0,"salaryGross").value,"5000000");
 assert.equal(choose(1,"salaryGross").value,"7000000");
 assert.ok(mixed.every(row=>row.querySelector(".batch-result").textContent==="—"));
 assert.match(d.getElementById("batchStatus").textContent,/確認候補3人分/);
 injectTwoUp=false;
 console.log("PUBLIC_WEB_MIXED_TWO_UP_BATCH_ROWS_SYNTHETIC_PASS");
 // Explicit common municipality fills only empty, readable rows; never
 // changes a prior individual selection or confirms a taxpayer.
 change(0,"municipality","designated");
 const common=d.getElementById("batchCommonMunicipality"),apply=d.getElementById("batchApplyMunicipality");
 assert.equal(apply.disabled,true);
 common.value="standard";ev("change",common);
 assert.equal(apply.disabled,false);
 apply.click();
 assert.equal(choose(0,"municipality").value,"designated");
 assert.equal(choose(1,"municipality").value,"standard");
 assert.equal(choose(2,"municipality").value,"standard");
 assert.ok([...d.querySelectorAll('#batchRows [data-field="confirmed"],#batchRows [data-field="noExclusions"]')].every(el=>!el.checked));
 assert.ok([...d.querySelectorAll("#batchRows .batch-result")].every(el=>el.textContent==="—"));
 assert.equal(common.value,"");
 assert.equal(apply.disabled,true);
 console.log("PUBLIC_WEB_COMMON_MUNICIPALITY_FILL_EMPTY_ONLY_PASS");
 // Native source correction updates an untouched same-year target field
 // immediately, but does not overwrite a separately edited forecast.
 reviews[1]={...reviews[1],schema:"furusato-two-up-native-review/v1",sourceIndicators:{hasLifeInsurance:true},optionalCandidates:{sourceInsurance_generalNew:90000}};
 d.getElementById("batchScan").click();
 for(let n=0;n<30&&d.getElementById("batchScan").disabled;n++)await new Promise(resolve=>setImmediate(resolve));
 assert.equal(choose(1,"targetInsurance_generalNew").value,"90000");
 type(1,"sourceInsurance_generalNew","92000");
 assert.equal(choose(1,"targetInsurance_generalNew").value,"92000");
 type(1,"targetInsurance_generalNew","93000");
 type(1,"sourceInsurance_generalNew","94000");
 assert.equal(choose(1,"targetInsurance_generalNew").value,"93000");
 assert.equal(choose(1,"insuranceReviewed").checked,false);
 assert.equal(choose(1,"confirmed").checked,false);
 assert.equal(d.querySelectorAll("#batchRows .batch-result")[1].textContent,"—");
 console.log("PUBLIC_WEB_SAME_YEAR_PREMIUM_LIVE_CORRECTION_PASS");
 // History restoration must not re-expose rows, labels or derived values.
 const historyEvent=(type,persisted)=>{const ev=new win.Event(type);Object.defineProperty(ev,"persisted",{value:persisted});win.dispatchEvent(ev);};
 change(0,"label","SYNTHETIC_HISTORY_LABEL");
 historyEvent("pageshow",false);
 assert.equal(choose(0,"label").value,"SYNTHETIC_HISTORY_LABEL");
 historyEvent("pagehide",true);
 assert.equal(d.querySelectorAll("#batchRows tr[data-page]").length,0);
 assert.equal(d.querySelector('#batchRows [data-field="label"]'),null);
 assert.equal(d.getElementById("batchDownload").disabled,true);
 assert.equal(d.getElementById("batchPrint").disabled,true);
 assert.equal(d.getElementById("batchPdf").value,"");
 historyEvent("pageshow",true);
 assert.equal(d.querySelector('#batchRows [data-field="label"]'),null);
 win.close();
 console.log("PUBLIC_WEB_EDITABLE_BATCH_DOM_FICTIONAL_NAME_2026_PASS");
})().catch(e=>{console.error(e);process.exitCode=1;win.close();});
