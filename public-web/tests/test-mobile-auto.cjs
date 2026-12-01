"use strict";
const assert=require("node:assert/strict"),path=require("node:path");
const {webkit}=require("../../gas/node_modules/playwright");
const {createReviewServer}=require("../scripts/serve-review.cjs");
const {scoreAuto}=require("../quality/score-mobile-synthetic.cjs");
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
  browser=await webkit.launch({headless:true});const context=await browser.newContext({viewport:{width:390,height:844}});
  await context.route("**/*",route=>{const u=route.request().url();if(u.startsWith(origin+"/")||u.startsWith("blob:")||u.startsWith("data:"))return route.continue();external++;return route.abort();});
  const page=await context.newPage();
  let navigations=0;
  page.on("framenavigated",frame=>{if(frame===page.mainFrame())navigations++;});
  page.on("console",msg=>{if(/^MOBILE_QA_(?:CHECKPOINT [0-9]+ [0-9]+|BEGIN [0-9]+|NORMAL_HOLD [0-9]+ [A-Z_]+|FAILURE [0-9]+ [A-Z_]+)$/.test(msg.text()))console.log(msg.text());});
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
  await context.close();
 }finally{if(browser)await browser.close();await new Promise(r=>review.server.close(r));}
  // Remote static-host acceptance runs in its own fresh CI container.
  // Neither run can substitute for or retry the other.
})().catch(e=>{console.error(e);process.exitCode=1;});
