"use strict";
// Fixed synthetic fixtures only; never pass a user-selected path.
// Linux WebKit is NOT physical iPhone Safari acceptance.
const assert=require("node:assert/strict");
const path=require("node:path");
const {webkit,chromium}=require("../../gas/node_modules/playwright");
const edge=process.env.FURUSATO_BROWSER_CHANNEL==="msedge";
const fresh=process.env.FURUSATO_WEBKIT_FRESH_BROWSER==="1";
assert.ok(!fresh||!edge,"Fresh browser comparison is Linux WebKit research only");
const scope=edge?"synthetic-headless-windows-edge":fresh?"synthetic-headless-linux-fresh-browser-research-not-iphone":"synthetic-headless-linux-not-iphone";
const {createReviewServer}=require("../scripts/serve-review.cjs");
const fixtures=path.resolve(__dirname,"../qa-fixtures");
// Match the one-button mobile harness: allow terminated OCR/PDF workers
// to settle before navigating to the next document. No recognition retry.
const RELEASE_SETTLE_MS=750;
// Optional Linux synthetic telemetry; no private inputs or OCR text.
const memoryResearch=!edge&&process.env.FURUSATO_WEBKIT_CASE_MEMORY_RESEARCH==="1";
const growthTrace=!edge&&process.env.FURUSATO_WEBKIT_GROW_TRACE==="1";
function caseMemory(){
 const read=file=>{try{return require("node:fs").readFileSync("/sys/fs/cgroup/"+file,"utf8").trim()}catch{return null}};
 const n=v=>v!==null&&/^\d+$/.test(v)?Number(v):null;
 const events=read("memory.events");
 const oom=events?.match(/^oom_kill (\d+)$/m);
 return {currentBytes:n(read("memory.current")),cumulativePeakBytes:n(read("memory.peak")),oomKill:oom?Number(oom[1]):null};
}
const current={year:"2026",salaryGross:"7000000",salaryIncomeReference:"5200000",deductionsReference:"1670000",socialInsurance:"1000000"};
const prior={year:"2025",salaryGross:"5000000",salaryIncomeReference:"3560000",deductionsReference:"1430000",socialInsurance:"750000"};
const varied={year:"2025",salaryGross:"6431200",salaryIncomeReference:"4704960",deductionsReference:"1389240",socialInsurance:"824600"};
// All ten positives recovered in PR run 46341518269 (job 141594477914).
// Require every recovered format; a normal HOLD is a regression, not a pass.
const cases=[
 ["06-positive-electronic.pdf",current,true],
 ["08-positive-image.png",current,true],
 ["09-positive-lines.png",current,true],
 ["10-bilingual-varied.png",varied,true],
 ["15-bilingual-jpeg.jpg",current,true],
 ["16-bilingual-low-contrast.png",current,true],
 ["17-bilingual-raster.pdf",current,true],
 ["19-bilingual-previous-year.png",prior,true],
 ["24-raster-prior-year.pdf",prior,true],
 ["29-jpeg-prior-year.jpg",prior,true],
 ...["11-bilingual-printed-period.png","12-bilingual-printed-minus.png","13-bilingual-duplicate-label.png","14-bilingual-conflicting-year.png",
 "20-raster-period.pdf","21-raster-minus.pdf","22-raster-duplicate.pdf","23-raster-year-conflict.pdf",
 "25-jpeg-period.jpg","26-jpeg-minus.jpg","27-jpeg-duplicate.jpg","28-jpeg-year-conflict.jpg"].map(name=>[name,null,false])
];
// Compare the packaged faint fixtures with the original browser transform.
// Test the exact packaged files that a physical iPhone user will select.
// Positive HOLD counts as a failure in this separate measurement cohort.
const faintCases=[
 ["08-positive-image.png",current,true,true],
 ["09-positive-lines.png",current,true,true],
 ["10-bilingual-varied.png",varied,true,true],
 ["19-bilingual-previous-year.png",prior,true,true],
 ["11-bilingual-printed-period.png",null,false,true],
 ["12-bilingual-printed-minus.png",null,false,true],
 ["13-bilingual-duplicate-label.png",null,false,true],
 ["14-bilingual-conflicting-year.png",null,false,true]
];
// Exercise the previously failing PDF between normal raster/JPEG sources
// after the full format suite. Each is a fresh scan, not a retry, and
// every single result must satisfy the normal exact/negative HOLD gates.
// This is a fixed synthetic stress cohort, not independent real-slip evidence.
const stressCases=Array.from({length:3},()=>[
 ["17-bilingual-raster.pdf",current,true,false,true],
 ["20-raster-period.pdf",null,false,false,true],
 ["29-jpeg-prior-year.jpg",prior,true,false,true]
]).flat();
async function faintFile(page,name){
 const packaged={"08-positive-image.png":"30-faint-08-positive-image.png","09-positive-lines.png":"31-faint-09-positive-lines.png","10-bilingual-varied.png":"32-faint-10-bilingual-varied.png","19-bilingual-previous-year.png":"33-faint-19-bilingual-previous-year.png","11-bilingual-printed-period.png":"34-faint-11-bilingual-printed-period.png","12-bilingual-printed-minus.png":"35-faint-12-bilingual-printed-minus.png","13-bilingual-duplicate-label.png":"36-faint-13-bilingual-duplicate-label.png","14-bilingual-conflicting-year.png":"37-faint-14-bilingual-conflicting-year.png"}[name];
 assert.ok(packaged);
 const image=await page.locator("#slipFile").evaluate(async input=>{
  const url=URL.createObjectURL(input.files[0]);
  const canvas=document.createElement("canvas");
  try{
   const img=await new Promise((resolve,reject)=>{
    const v=new Image();v.onload=()=>resolve(v);v.onerror=reject;v.src=url;
   });
   canvas.width=img.naturalWidth;canvas.height=img.naturalHeight;
   const ctx=canvas.getContext("2d",{willReadFrequently:true});
   ctx.drawImage(img,0,0);
   const pixels=ctx.getImageData(0,0,canvas.width,canvas.height);
   const d=pixels.data;
   for(let i=0;i<d.length;i+=4){
    const gray=Math.round((299*d[i]+587*d[i+1]+114*d[i+2])/1000);
    d[i]=d[i+1]=d[i+2]=170+Math.round(gray*85/255);
    d[i+3]=255;
   }
   ctx.putImageData(pixels,0,0);
   const triage=window.FurusatoImageQuality.assessCanvas(canvas);
   // All source pixels are >=170: the old <145 ink gate necessarily
   // rejected this family of images, even after downsampling.
   return {triage:triage.status,certified:triage.accuracyCertified,
    data:canvas.toDataURL("image/png").split(",")[1]};
  }finally{URL.revokeObjectURL(url);canvas.width=canvas.height=0;}
 });
 assert.equal(image.triage,"REVIEW","Faint synthetic print was rejected before OCR: "+name);
 assert.equal(image.certified,false);
 await page.locator("#slipFile").setInputFiles(path.join(fixtures,packaged));
 const matched=await page.locator("#slipFile").evaluate(async (input,expected)=>{
  const url=URL.createObjectURL(input.files[0]),canvas=document.createElement("canvas");
  const decode=src=>new Promise((resolve,reject)=>{
   const img=new Image();img.onload=()=>resolve(img);img.onerror=reject;img.src=src;
  });
  try{
   const [a,b]=await Promise.all([decode(url),decode("data:image/png;base64,"+expected)]);
   if(a.naturalWidth!==b.naturalWidth||a.naturalHeight!==b.naturalHeight)return false;
   canvas.width=a.naturalWidth;canvas.height=a.naturalHeight;
   const ctx=canvas.getContext("2d",{willReadFrequently:true});
   ctx.drawImage(a,0,0);const original=ctx.getImageData(0,0,canvas.width,canvas.height).data;
   ctx.drawImage(b,0,0);const reference=ctx.getImageData(0,0,canvas.width,canvas.height).data;
   return original.every((v,i)=>v===reference[i]);
  }finally{URL.revokeObjectURL(url);canvas.width=canvas.height=0;}
 },image.data);
 assert.equal(matched,true,"Packaged faint image differs from recovered transform: "+packaged);
}
async function main(){
 const review=createReviewServer({root:path.resolve(__dirname,"../dist"),port:0});
 await review.listen();
 const origin="http://127.0.0.1:"+review.server.address().port;
 const results=[],faintResults=[],stressResults=[];
 let browser,external=0;
 try{
  // Only trusted Linux synthetic research sets this pin. No product behavior changes.
  const expectedCore=process.env.FURUSATO_WEBKIT_EXPECTED_CORE_SHA256;
  if(expectedCore!==undefined){
   assert.equal(process.platform,"linux");assert.equal(edge,false);assert.match(expectedCore,/^[0-9a-f]{64}$/);
   const response=await fetch(origin+"/vendor/tesseract/core/tesseract-core-lstm.wasm.js");
   assert.equal(response.status,200);
   const actual=require("node:crypto").createHash("sha256").update(Buffer.from(await response.arrayBuffer())).digest("hex");
   assert.equal(actual,expectedCore,"Unexpected served OCR research loader");
   console.log("WEB_MOBILE_RESEARCH_CORE_SHA256 "+actual);
  }
  let context,page,generation=0;
  const startBrowser=async()=>{
   assert.equal(browser,undefined,"Previous browser must be closed");
   browser=edge?await chromium.launch({channel:"msedge",headless:true}):await webkit.launch({headless:true});
   generation++;
   context=await browser.newContext({viewport:{width:390,height:900}});
   await context.route("**/*",route=>{
    const u=route.request().url();
    if(u.startsWith(origin+"/")||u.startsWith("blob:")||u.startsWith("data:"))return route.continue();
    external++;return route.abort();
   });
   page=await context.newPage();
   if(growthTrace)page.on("console",msg=>{
    const line=msg.text();
    if(/^FURUSATO_GROW_TRACE (?:READY|BEGIN|OK|FAIL) [0-9]{1,10} [0-9]{1,10} [0-9]{1,10}$/.test(line))console.log(line);
   });
  };
  const stopBrowser=async()=>{
   await browser.close();
   assert.equal(browser.isConnected(),false);
   browser=undefined;context=undefined;page=undefined;
  };
  if(!fresh)await startBrowser();
  const field=n=>page.locator('#calculator [name="'+n+'"]');
  const keys=Object.keys(current).filter(k=>k!=="year");
  const blank=async()=>{for(const k of keys)assert.equal(await field(k).inputValue(),"","Unexpected transfer: "+k);};
  for(const [name,truth,required,faint,stress] of [...cases,...faintCases,...stressCases]){
   if(fresh)await startBrowser();
   if(fresh)console.log(JSON.stringify({schema:"web-fresh-browser-generation/v1",generation,fixture:name,release:"HOLD"}));
   await page.goto(origin+"/index.html",{waitUntil:"load"});
   await field("year").selectOption("2026");
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   await page.locator("#slipFile").setInputFiles(path.join(fixtures,name));
   if(faint)await faintFile(page,name);
   const memoryBefore=memoryResearch?caseMemory():null;
   if(memoryResearch)console.log(JSON.stringify({schema:"web-legacy-case-memory-before/v1",scope,generation,fixture:name,variant:stress?"stress":faint?"faint-170":"original",memory:memoryBefore,release:"HOLD"}));
   const started=Date.now();
   console.log(JSON.stringify({schema:"web-format-case-begin/v1",fixture:name,variant:stress?"stress":faint?"faint-170":"original"}));
   let crashObserved=false;
   const onCrash=()=>{crashObserved=true;};
   if(memoryResearch)page.on("crash",onCrash);
   try{
    await page.locator("#slipScan").click();
    await page.waitForFunction(()=>!document.getElementById("slipScan").disabled&&!document.getElementById("slipReview").hidden,null,{timeout:180000});
   }catch(error){
    if(memoryResearch)console.log(JSON.stringify({schema:"web-legacy-case-interruption/v1",scope,generation,fixture:name,variant:stress?"stress":faint?"faint-170":"original",diagnostic:crashObserved?"PAGE_CRASH":!browser.isConnected()?"BROWSER_DISCONNECTED":page.isClosed()?"PAGE_CLOSED":error?.name==="TimeoutError"?"WAIT_TIMEOUT":"OTHER_WAIT_FAILURE",memory:caseMemory(),release:"HOLD"}));
    throw error;
   }finally{
    if(memoryResearch)page.off("crash",onCrash);
   }
   const eligible=await page.locator("#slipTransfer").isEnabled();
   await blank();
   assert.equal(await page.locator("#result").isVisible(),false);
   assert.equal(await page.locator("#slipConfirm").isChecked(),false);
   let status="HOLD";
   if(eligible){
    assert.ok(truth,"Negative fixture became transferable: "+name);
    // A transfer attempt without checking the source must not populate fields.
    await page.locator("#slipTransfer").click();await blank();
    await page.locator("#slipConfirm").check();
    await page.locator("#slipTransfer").click();
    for(const k of keys)assert.equal(await field(k).inputValue(),truth[k],"Wrong synthetic candidate: "+name+" "+k);
    assert.equal(await page.locator("#calculator").getAttribute("data-ocr-year"),truth.year);
    assert.equal(await field("year").inputValue(),"2026");
    status="EXACT_CANDIDATE";
   }else{
    assert.equal(await page.locator("#slipConfirm").isEnabled(),false);
    // Report all observed results before failing mandatory regressions.
   }
   // Fixed stage codes only: never print OCR text or arbitrary UI content.
   const holdStage=status==="HOLD"?await page.locator("#slipReview").evaluate(el=>{
    const msg=el.querySelector("p")?.textContent||"";
    for(const stage of ["PDF_OPEN","PDF_PAGE_READ","PDF_PAGE","IMAGE_DECODE","IMAGE_OCR",...["OCR_WORKER_INIT","OCR_WORKER_RECOGNIZE","OCR_WORKER_RECOGNIZE_IMAGE_READ","OCR_WORKER_RECOGNIZE_FILE_READ","OCR_WORKER_RECOGNIZE_RUNTIME","OCR_WORKER_RECOGNIZE_WASM_MEMORY","OCR_WORKER_RECOGNIZE_WASM_TRAP","OCR_WORKER_RECOGNIZE_WASM_EXCEPTION","OCR_WORKER_RECOGNIZE_JS_TYPE","OCR_WORKER_RECOGNIZE_JS_RANGE","OCR_WORKER_RECOGNIZE_ENCODE","OCR_WORKER_PARAMETERS","OCR_WORKER_TERMINATE","OCR_WORKER_INIT_TIMEOUT","OCR_WORKER_RECOGNIZE_TIMEOUT","OCR_WORKER_PARAMETERS_TIMEOUT","OCR_WORKER_TERMINATE_TIMEOUT"]]){
     if(msg.includes("処理区分："+stage+"）"))return stage;
    }
    return msg.startsWith("OCRを完了できませんでした")?"READ_ERROR":"CANDIDATE_HOLD";
   }):null;
   // Keep the existing holdStage acceptance gate; add only fixed detail codes
   // for a content-level HOLD. Never print OCR text or arbitrary DOM text.
   const holdDetail=holdStage==="CANDIDATE_HOLD"?await page.locator("#slipReview").evaluate(el=>{
    const detail=el.querySelectorAll("p")[1]?.textContent||"";
    const rules=[
     ["薄い印字の補正前後の読み取り結果が一致しません","FAINT_SOURCE_DISAGREEMENT"],
     ["傾き補正前後の読み取り結果が一致しません","DESKEW_SOURCE_DISAGREEMENT"],
     ["金額欄の位置が2回の読み取りで一致しません","BILINGUAL_GEOMETRY_DISAGREEMENT"],
     ["金額欄の再読み取りで完全一致または必要な信頼度を確認できません","BILINGUAL_AMOUNT_UNVERIFIED"],
     ["金額欄の再読み取りを完了できません","BILINGUAL_RECHECK_FAILED"],
     ["所得年の読み取り結果が一致しません","YEAR_DISAGREEMENT"],
     ["必要な項目をすべて確認できません","INCOMPLETE_OCR"]
    ];
    return rules.find(([message])=>detail.includes(message))?.[1]||"OTHER_CANDIDATE_HOLD";
   }):null;
   const holdPhase=status==="HOLD"?await page.locator("#slipReview").evaluate(el=>{
    const allowed=["RAW_VETO","ORIGINAL","ENHANCED","SEPARATE_CROP","FIELD_CROP","BILINGUAL_CROP","GRID_DIGIT","GRID_HEADER","GRID_LABEL","JPN_INIT_START","JPN_INIT_CORE","JPN_INIT_MODEL","JPN_INIT_API","ENG_INIT_START","ENG_INIT_CORE","ENG_INIT_MODEL","ENG_INIT_API"];
    return allowed.includes(el.dataset.ocrFailurePhase)?el.dataset.ocrFailurePhase:null;
   }):null;
   const memoryDetail=holdStage==="OCR_WORKER_RECOGNIZE_WASM_MEMORY"?await page.locator("#slipReview").evaluate(el=>["WASM_BOUNDS","WASM_OOM","WASM_GROWTH_DENIED"].includes(el.dataset.ocrMemoryDetail)?el.dataset.ocrMemoryDetail:null):null;
   const record={fixture:name,variant:stress?"stress":faint?"faint-170":"original",expected:truth?"positive":"negative",required,status,holdStage,holdDetail,holdPhase,memoryDetail,elapsedMs:Date.now()-started};
   (stress?stressResults:faint?faintResults:results).push(record);console.log(JSON.stringify(record));
   if(memoryResearch)console.log(JSON.stringify({schema:"web-legacy-case-memory/v1",scope,generation,fixture:name,variant:record.variant,before:memoryBefore,after:caseMemory(),status,holdStage,holdPhase,memoryDetail,release:"HOLD"}));
   assert.ok((holdStage===null||holdStage==="CANDIDATE_HOLD")&&holdDetail!=="BILINGUAL_RECHECK_FAILED","Reader failure is not successful negative recognition: "+name+" "+holdStage+" "+holdDetail);
   if(stress)assert.equal(status,truth?"EXACT_CANDIDATE":"HOLD","Repeated format regression: "+name);
   // Keep the same document sequence and hard assertions; wait even on HOLD.
   await page.waitForTimeout(RELEASE_SETTLE_MS);
   if(fresh)await stopBrowser();
   if(memoryResearch)console.log(JSON.stringify({schema:"web-legacy-case-settled-memory/v1",scope,generation,fixture:name,variant:record.variant,memory:caseMemory(),release:"HOLD"}));
  }
  assert.equal(stressResults.length,9);
  assert.equal(stressResults.filter(x=>x.expected==="positive"&&x.status==="EXACT_CANDIDATE").length,6);
  assert.equal(stressResults.filter(x=>x.expected==="negative"&&x.status==="HOLD"&&x.holdStage==="CANDIDATE_HOLD").length,3);
  assert.equal(external,0);
  console.log(JSON.stringify({schema:"web-repeated-bilingual-format/v1",scope,buildSha:process.env.GITHUB_SHA,positiveExact:6,negativeHold:3,readerFailures:0,externalRequests:external,release:"HOLD"}));
  // Same build; fresh research opens a separate browser for the mixed-page route.
  if(fresh)await startBrowser();
  // Previously recovered normal raster page must also be usable in batch.
  await page.goto(origin+"/index.html",{waitUntil:"load"});
  await page.setViewportSize({width:390,height:900});
  await page.locator("#batchPdf").setInputFiles(path.join(fixtures,"18-bilingual-raster-mixed.pdf"));
  await page.locator("#batchScan").click();
  await page.waitForFunction(()=>!document.getElementById("batchScan").disabled&&document.querySelectorAll("#batchRows tr").length===2,null,{timeout:240000});
  const rows=page.locator("#batchRows tr"),first=rows.first(),second=rows.nth(1);
  assert.deepEqual(await page.locator("#batchRows .batch-result").allTextContents(),["—","—"]);
  const readFailures=await rows.evaluateAll(elements=>elements.flatMap((row,i)=>{
   const stage=row.dataset.readFailureStage,phase=row.dataset.readFailurePhase,detail=row.dataset.readFailureMemoryDetail;
   const stages=["OCR_WORKER_INIT","OCR_WORKER_RECOGNIZE","OCR_WORKER_RECOGNIZE_IMAGE_READ","OCR_WORKER_RECOGNIZE_FILE_READ","OCR_WORKER_RECOGNIZE_RUNTIME","OCR_WORKER_RECOGNIZE_WASM_MEMORY","OCR_WORKER_RECOGNIZE_WASM_TRAP","OCR_WORKER_RECOGNIZE_WASM_EXCEPTION","OCR_WORKER_RECOGNIZE_JS_TYPE","OCR_WORKER_RECOGNIZE_JS_RANGE","OCR_WORKER_RECOGNIZE_ENCODE","OCR_WORKER_PARAMETERS","OCR_WORKER_TERMINATE","OCR_WORKER_INIT_TIMEOUT","OCR_WORKER_RECOGNIZE_TIMEOUT","OCR_WORKER_PARAMETERS_TIMEOUT","OCR_WORKER_TERMINATE_TIMEOUT","BILINGUAL_RECHECK_FAILED","BATCH_PAGE_READ"],phases=["RAW_VETO","ORIGINAL","ENHANCED","SEPARATE_CROP","FIELD_CROP","BILINGUAL_CROP","GRID_DIGIT","GRID_HEADER","GRID_LABEL","JPN_INIT_START","JPN_INIT_CORE","JPN_INIT_MODEL","JPN_INIT_API","ENG_INIT_START","ENG_INIT_CORE","ENG_INIT_MODEL","ENG_INIT_API"];
   return row.querySelector(".batch-reason")?.textContent.includes("読取不能：")
    ?[{page:i+1,stage:stages.includes(stage)?stage:"BATCH_PAGE_READ",phase:phases.includes(phase)?phase:null,memoryDetail:stage==="OCR_WORKER_RECOGNIZE_WASM_MEMORY"&&["WASM_BOUNDS","WASM_OOM","WASM_GROWTH_DENIED"].includes(detail)?detail:null}]:[];
  }));
  console.log(JSON.stringify({schema:"web-mixed-raster-read-failures/v1",fixture:18,readFailures}));
  assert.deepEqual(readFailures,[],"Reader failure is not successful negative batch recognition");
  assert.equal(await second.locator('[data-field="confirmed"]').isEnabled(),false);
  const batchEligible=await first.locator('[data-field="confirmed"]').isEnabled();
  if(batchEligible){
   for(const k of keys)assert.equal(await first.locator('[data-field="'+k+'"]').inputValue(),current[k]);
   assert.equal(await first.locator('[data-field="sourceYear"]').inputValue(),current.year);
   await first.locator('[data-field="municipality"]').selectOption("standard");
   await first.locator('[data-field="confirmed"]').check();
   await first.locator('[data-field="noExclusions"]').check();
   await page.locator("#batchCalculate").click();
   assert.deepEqual(await page.locator("#batchRows .batch-result").allTextContents(),["109,000円","—"]);
  }
  console.log(JSON.stringify({schema:edge?"web-windows-edge-mixed-raster/v1":"web-linux-webkit-mixed-raster/v1",normal:batchEligible?"EXACT_CANDIDATE":"HOLD",negative:"HOLD",release:"HOLD"}));
  assert.equal(external,0);
  const positives=results.filter(x=>x.expected==="positive");
  assert.equal(positives.length,10);
  assert.equal(results.filter(x=>x.expected==="negative"&&x.status==="HOLD").length,12);
  console.log(JSON.stringify({schema:edge?"web-windows-edge-real-synthetic-format/v2":"web-linux-webkit-real-synthetic-format/v2",buildSha:process.env.GITHUB_SHA,scope,positiveExact:positives.filter(x=>x.status==="EXACT_CANDIDATE").length,positiveHold:positives.filter(x=>x.status==="HOLD").length,negativeHold:results.filter(x=>x.expected==="negative"&&x.status==="HOLD").length,wrongTransferable:0,externalRequests:external,release:"HOLD"}));
  // Trusted push 46424036313 confirmed all ten on both environments.
  assert.deepEqual(positives.filter(x=>x.status!=="EXACT_CANDIDATE").map(x=>x.fixture),[],"Previously recovered normal fixtures regressed: "+scope);
  assert.equal(batchEligible,true,"Previously recovered raster must also recover in mixed batch: "+scope);
  assert.equal(faintResults.length,8);
  const faintPositive=faintResults.filter(x=>x.expected==="positive");
  const faintNegative=faintResults.filter(x=>x.expected==="negative"&&x.status==="HOLD");
  assert.equal(faintPositive.length,4);
  assert.equal(faintNegative.length,4);
  console.log(JSON.stringify({schema:edge?"web-windows-edge-faint-print/v2":"web-linux-webkit-faint-print/v2",scope,buildSha:process.env.GITHUB_SHA,triageReview:8,positiveExact:faintPositive.filter(x=>x.status==="EXACT_CANDIDATE").length,positiveHold:faintPositive.filter(x=>x.status==="HOLD").length,negativeHold:faintNegative.length,wrongTransferable:0,externalRequests:external,release:"HOLD"}));
  // All four recovered on PC1 Edge and Linux WebKit, same trusted SHA.
  assert.deepEqual(faintPositive.filter(x=>x.status!=="EXACT_CANDIDATE").map(x=>x.fixture),[],"Previously recovered faint fixtures regressed: "+scope);
  assert.equal(generation,fresh?40:1,"Unexpected browser launch count");
  if(fresh){
   await stopBrowser();
   console.log(JSON.stringify({schema:"web-fresh-browser-comparison/v1",scope,buildSha:process.env.GITHUB_SHA,generation,completedCases:results.length+faintResults.length+stressResults.length,externalRequests:external,release:"HOLD"}));
  }else await context.close();
 }finally{
  if(browser)await browser.close();
  await new Promise(resolve=>review.server.close(resolve));
 }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
