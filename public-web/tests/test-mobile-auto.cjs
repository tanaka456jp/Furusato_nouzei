"use strict";
const assert=require("node:assert/strict"),path=require("node:path"),fs=require("node:fs");
const {webkit}=require("../../gas/node_modules/playwright");
const {createReviewServer}=require("../scripts/serve-review.cjs");
const {scoreAuto}=require("../quality/score-mobile-synthetic.cjs");
const {mobileMemoryEvent,mobileMemory,mobileProgress}=require("./mobile-memory-diagnostic.cjs");
(async()=>{
 const root=path.resolve(__dirname,"../dist");
 const ordinary=createReviewServer({root,port:0});await ordinary.listen();
 try{const origin="http://127.0.0.1:"+ordinary.server.address().port;
 for(const p of ["/mobile-auto.html","/__qa/mobile-auto.js","/__qa/qa-fixtures/06-positive-electronic.pdf","/__qa/template.json"])assert.equal((await fetch(origin+p)).status,404);
 }finally{await new Promise(r=>ordinary.server.close(r));}
 const review=createReviewServer({root,port:0,autoQa:true});await review.listen();
 const origin="http://127.0.0.1:"+review.server.address().port;
 let browser,external=0;
 try{
  for(const p of ["/__qa/qa-fixtures/private.pdf","/__qa/quality/score-private.cjs","/__qa/qa-fixtures/06-positive-electronic.pdf?x=1","/MOBILE_QA_MANIFEST.json"])assert.equal((await fetch(origin+p)).status,404);
  assert.equal((await fetch(origin+"/__qa/template.json",{method:"POST"})).status,405);
  // In the opt-in memory-configuration study, verify the exact bytes
  // served at the pinned LSTM loader URL before any browser reads.
  const expectedCore=process.env.FURUSATO_WEBKIT_EXPECTED_CORE_SHA256;
  if(expectedCore!==undefined){
   assert.equal(process.platform,"linux");assert.match(expectedCore,/^[0-9a-f]{64}$/);
   const response=await fetch(origin+"/vendor/tesseract/core/tesseract-core-lstm.wasm.js");
   assert.equal(response.status,200);
   const actual=require("node:crypto").createHash("sha256").update(Buffer.from(await response.arrayBuffer())).digest("hex");
   assert.equal(actual,expectedCore,"Unexpected served OCR research loader");
   console.log("WEB_MOBILE_RESEARCH_CORE_SHA256 "+actual);
  }
  browser=await webkit.launch({headless:true});const context=await browser.newContext({viewport:{width:390,height:844}});
  await context.route("**/*",route=>{const u=route.request().url();if(u.startsWith(origin+"/")||u.startsWith("blob:")||u.startsWith("data:"))return route.continue();external++;return route.abort();});
  const page=await context.newPage();
  const memoryResearch=process.platform==="linux"&&process.env.FURUSATO_WEBKIT_MOBILE_MEMORY_RESEARCH==="1";
  if(memoryResearch){
   const runtime=browser.version(),progress=mobileProgress();
   page.on("console",msg=>{
    const event=mobileMemoryEvent(msg.text());
    progress.observe(event);
    if(event)console.log(JSON.stringify({schema:"web-mobile-case-memory/v1",buildSha:process.env.GITHUB_SHA,runtime,...event,memory:mobileMemory(),release:"HOLD"}));
   });
   page.on("crash",()=>console.log(JSON.stringify({schema:"web-mobile-case-interruption/v1",runtime,diagnostic:"PAGE_CRASH",buildSha:process.env.GITHUB_SHA,...progress.snapshot(),memory:mobileMemory(),release:"HOLD"})));
  }
  let navigations=0;
  page.on("framenavigated",frame=>{if(frame===page.mainFrame())navigations++;});
  page.on("console",msg=>{if(/^MOBILE_QA_(?:CHECKPOINT [0-9]+ [0-9]+|BEGIN [0-9]+|NORMAL_HOLD [0-9]+ [A-Z_]+|READ_FAILURE [0-9]+ [A-Z_]+|READ_PHASE [0-9]+ (?:RAW_VETO|ORIGINAL|ENHANCED|SEPARATE_CROP|FIELD_CROP|BILINGUAL_CROP|GRID_DIGIT|GRID_HEADER|GRID_LABEL|JPN_INIT_START|JPN_INIT_CORE|JPN_INIT_MODEL|JPN_INIT_API|ENG_INIT_START|ENG_INIT_CORE|ENG_INIT_MODEL|ENG_INIT_API)|BATCH_READ_FAILURE (?:7|18) [12] (?:OCR_WORKER_INIT|OCR_WORKER_RECOGNIZE|OCR_WORKER_RECOGNIZE_IMAGE_READ|OCR_WORKER_RECOGNIZE_FILE_READ|OCR_WORKER_RECOGNIZE_RUNTIME|OCR_WORKER_RECOGNIZE_WASM_MEMORY|OCR_WORKER_RECOGNIZE_WASM_TRAP|OCR_WORKER_RECOGNIZE_WASM_EXCEPTION|OCR_WORKER_RECOGNIZE_JS_TYPE|OCR_WORKER_RECOGNIZE_JS_RANGE|OCR_WORKER_RECOGNIZE_ENCODE|OCR_WORKER_PARAMETERS|OCR_WORKER_TERMINATE|OCR_WORKER_INIT_TIMEOUT|OCR_WORKER_RECOGNIZE_TIMEOUT|OCR_WORKER_PARAMETERS_TIMEOUT|OCR_WORKER_TERMINATE_TIMEOUT|BILINGUAL_RECHECK_FAILED|BATCH_PAGE_READ) (?:RAW_VETO|ORIGINAL|ENHANCED|SEPARATE_CROP|FIELD_CROP|BILINGUAL_CROP|GRID_DIGIT|GRID_HEADER|GRID_LABEL|JPN_INIT_START|JPN_INIT_CORE|JPN_INIT_MODEL|JPN_INIT_API|ENG_INIT_START|ENG_INIT_CORE|ENG_INIT_MODEL|ENG_INIT_API|NONE)|FAILURE [0-9]+ [A-Z_]+)$/.test(msg.text()))console.log(msg.text());});
  await page.goto(origin+"/mobile-auto.html");
  await page.locator("#autoStart").click();
  await page.locator("#autoSummary").waitFor({state:"visible",timeout:600000});
  const result=JSON.parse(await page.locator("#autoSummary").textContent());
  assert.equal(result.buildSha,process.env.GITHUB_SHA);assert.equal(result.runId,process.env.GITHUB_RUN_ID);
  assert.equal(result.status,"AUTOMATED_SYNTHETIC_PASS",JSON.stringify(result));
  assert.deepEqual([result.completed,result.positiveExact,result.negativeHold,result.wrongTransferable,result.safetyFail,external],[30,14,16,0,0,0]);
  assert.equal(result.schema,"furusato-mobile-auto-synthetic/v3");
  assert.equal(result.failedFixture,null);
  assert.equal(scoreAuto(result,process.env.GITHUB_SHA,process.env.GITHUB_RUN_ID).status,"REPORTED_AUTOMATED_SYNTHETIC_PASS");
  assert.ok(navigations>=32,"Each fixed case must use a fresh document");
  assert.equal(await page.evaluate(()=>sessionStorage.getItem("furusato-synthetic-auto-checkpoint-v3")),null);
  assert.deepEqual(result.batch.map(x=>[x.id,x.status]),[[7,"PASS"],[18,"PASS"]]);
  assert.equal(result.automatedBatchCompleted,2);
  assert.equal(result.physicalDeviceVerified,false);assert.equal(result.accuracyCertified,false);assert.equal(result.manualOperations,"NOT_TESTED");assert.equal(result.release,"HOLD");
  console.log(JSON.stringify({schema:"web-mobile-auto-harness-webkit/v1",completed:30,positiveExact:14,negativeHold:16,automatedBatchCompleted:2,externalRequests:external,physicalDeviceVerified:false,release:"HOLD"}));
  // Simulate a reload during an active test; it must never fabricate a pass.
  await page.evaluate(({sha,run})=>sessionStorage.setItem("furusato-synthetic-auto-checkpoint-v3",JSON.stringify({buildSha:sha,runId:run,phase:"ACTIVE",rows:[],batch:[]})),{sha:process.env.GITHUB_SHA,run:process.env.GITHUB_RUN_ID});
  await page.reload();
  await page.locator("#autoSummary").waitFor({state:"visible",timeout:15000});
  const interrupted=JSON.parse(await page.locator("#autoSummary").textContent());
  assert.equal(scoreAuto(interrupted,process.env.GITHUB_SHA,process.env.GITHUB_RUN_ID).status,"INCOMPLETE");
  assert.equal(interrupted.status,"INCOMPLETE");assert.equal(interrupted.reason,"INTERRUPTED");assert.equal(interrupted.completed,0);
  assert.equal(await page.evaluate(()=>sessionStorage.getItem("furusato-synthetic-auto-checkpoint-v3")),null);
  // A known fixture transport failure is not a negative OCR result or a pass.
  await page.route("**/__qa/qa-fixtures/06-positive-electronic.pdf",route=>route.fulfill({status:503,body:"synthetic failure"}));
  await page.reload();await page.locator("#autoStart").click();
  await page.locator("#autoSummary").waitFor({state:"visible",timeout:15000});
  const missing=JSON.parse(await page.locator("#autoSummary").textContent());
  assert.equal(missing.status,"FAIL");assert.equal(missing.reason,"FIXTURE_FETCH_FAILED");
  assert.equal(scoreAuto(missing,process.env.GITHUB_SHA,process.env.GITHUB_RUN_ID).status,"FAIL");
  assert.equal(missing.failedFixture,6);assert.equal(missing.completed,0);assert.equal(missing.negativeHold,0);
  assert.equal(await page.evaluate(()=>sessionStorage.getItem("furusato-synthetic-auto-checkpoint-v3")),null);
  // Inject an actual reader failure on the first negative image, using a
  // fresh context with a synthetic checkpoint. This is a fault-injection
  // test only; never use its fabricated prefix as recognition evidence.
  const faultContext=await browser.newContext({viewport:{width:390,height:844}});
  let faultExternal=0;
  try{
   await faultContext.route("**/*",route=>{const u=route.request().url();if(u.startsWith(origin+"/")||u.startsWith("blob:")||u.startsWith("data:"))return route.continue();faultExternal++;return route.abort();});
   const fault=await faultContext.newPage();
   // Replace only the local pinned runtime script in this isolated test.
   await fault.route("**/vendor/tesseract/tesseract.min.js",route=>route.fulfill({contentType:"application/javascript",body:'window.Tesseract={OEM:{LSTM_ONLY:1},createWorker:async()=>{throw Error("SYNTHETIC_PRIVATE_FAILURE");}};'}));
   await fault.goto(origin+"/mobile-auto.html");
   await fault.evaluate(({sha,run,rows})=>sessionStorage.setItem("furusato-synthetic-auto-checkpoint-v3",JSON.stringify({buildSha:sha,runId:run,phase:"READY",rows,batch:[]})),{sha:process.env.GITHUB_SHA,run:process.env.GITHUB_RUN_ID,rows:result.rows.slice(0,14)});
   await fault.reload();
   await fault.locator("#autoSummary").waitFor({state:"visible",timeout:20000});
   const failed=JSON.parse(await fault.locator("#autoSummary").textContent());
   assert.equal(failed.status,"FAIL");
   assert.equal(failed.reason,"SYNTHETIC_ASSERTION_FAILED");
   assert.equal(failed.failedFixture,11);
   assert.equal(failed.completed,14);assert.equal(failed.negativeHold,0);
   assert.equal(scoreAuto(failed,process.env.GITHUB_SHA,process.env.GITHUB_RUN_ID).status,"FAIL");
   assert.ok(!JSON.stringify(failed).includes("SYNTHETIC_PRIVATE_FAILURE"));
   assert.equal(faultExternal,0);
   console.log("WEB_MOBILE_NEGATIVE_WORKER_FAILURE_NOT_HOLD_PASS");
  }finally{await faultContext.close();}
  // Timeout stage must survive the JSON export, without retaining raw errors.
  const timeoutContext=await browser.newContext({viewport:{width:390,height:844}});
  try{
   await timeoutContext.route("**/*",route=>{const u=route.request().url();return u.startsWith(origin+"/")||u.startsWith("blob:")||u.startsWith("data:")?route.continue():route.abort();});
   await timeoutContext.addInitScript(()=>{const original=window.setTimeout;window.setTimeout=function(fn,ms,...args){return original.call(this,fn,ms===45000?100:ms,...args);};});
   const fault=await timeoutContext.newPage();
   await fault.route("**/vendor/tesseract/tesseract.min.js",route=>route.fulfill({contentType:"application/javascript",body:'window.Tesseract={OEM:{LSTM_ONLY:1},createWorker:()=>new Promise(()=>{})};'}));
   await fault.goto(origin+"/mobile-auto.html");
   await fault.evaluate(({sha,run,rows})=>sessionStorage.setItem("furusato-synthetic-auto-checkpoint-v3",JSON.stringify({buildSha:sha,runId:run,phase:"READY",rows,batch:[]})),{sha:process.env.GITHUB_SHA,run:process.env.GITHUB_RUN_ID,rows:result.rows.slice(0,5)});
   await fault.reload();
   await fault.locator("#autoSummary").waitFor({state:"visible",timeout:20000});
   const failed=JSON.parse(await fault.locator("#autoSummary").textContent());
   assert.equal(failed.status,"FAIL");assert.equal(failed.failedFixture,16);assert.equal(failed.completed,5);assert.equal(failed.negativeHold,0);
   assert.equal(failed.reason,"OCR_WORKER_INIT_TIMEOUT:JPN_INIT_START");
   assert.equal(scoreAuto(failed,process.env.GITHUB_SHA,process.env.GITHUB_RUN_ID).status,"FAIL");
   console.log("WEB_MOBILE_TIMEOUT_STAGE_EXPORTED");
  }finally{await timeoutContext.close();}
  // Keep the real positive electronic page, but inject a reader exception
  // on the negative page. The batch UI must fail closed; its HOLD alone
  // cannot qualify the mixed-document acceptance as a pass.
  const batchFaultContext=await browser.newContext({viewport:{width:390,height:844}});
  let batchFaultExternal=0;
  try{
   await batchFaultContext.route("**/*",route=>{const u=route.request().url();if(u.startsWith(origin+"/")||u.startsWith("blob:")||u.startsWith("data:"))return route.continue();batchFaultExternal++;return route.abort();});
   const fault=await batchFaultContext.newPage();
   const prefix='(()=>{const reader=window.FurusatoBatchPdf;window.FurusatoBatchPdf=Object.freeze({...reader,readPage:async(...args)=>{if(args[2]===2)throw Error("SYNTHETIC_PRIVATE_BATCH_FAILURE");return reader.readPage(...args);}});})();\n';
   await fault.route("**/batch.js",route=>route.fulfill({contentType:"application/javascript",body:prefix+fs.readFileSync(path.join(root,"batch.js"),"utf8")}));
   await fault.goto(origin+"/mobile-auto.html");
   await fault.evaluate(({sha,run,rows})=>sessionStorage.setItem("furusato-synthetic-auto-checkpoint-v3",JSON.stringify({buildSha:sha,runId:run,phase:"READY",rows,batch:[]})),{sha:process.env.GITHUB_SHA,run:process.env.GITHUB_RUN_ID,rows:result.rows});
   await fault.reload();
   await fault.locator("#autoSummary").waitFor({state:"visible",timeout:30000});
   const failed=JSON.parse(await fault.locator("#autoSummary").textContent());
   assert.equal(failed.status,"FAIL");assert.equal(failed.reason,"SYNTHETIC_ASSERTION_FAILED");
   assert.equal(failed.failedFixture,7);assert.equal(failed.completed,30);
   assert.deepEqual(failed.batch,[{id:7,status:"FAIL",seconds:null}]);
   assert.equal(scoreAuto(failed,process.env.GITHUB_SHA,process.env.GITHUB_RUN_ID).status,"FAIL");
   assert.ok(!JSON.stringify(failed).includes("SYNTHETIC_PRIVATE_BATCH_FAILURE"));
   assert.equal(batchFaultExternal,0);
   console.log("WEB_MOBILE_NEGATIVE_BATCH_READER_FAILURE_NOT_HOLD_PASS");
  }finally{await batchFaultContext.close();}
  await context.close();
 }finally{if(browser)await browser.close();await new Promise(r=>review.server.close(r));}
  // Remote static-host acceptance runs in its own fresh CI container.
  // Neither run can substitute for or retry the other.
})().catch(e=>{console.error(e);process.exitCode=1;});
