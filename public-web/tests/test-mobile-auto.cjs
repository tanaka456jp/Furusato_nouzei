"use strict";
const assert=require("node:assert/strict"),path=require("node:path");
const {webkit}=require("../../gas/node_modules/playwright");
const {createReviewServer}=require("../scripts/serve-review.cjs");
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
  await page.goto(origin+"/mobile-auto.html");
  await page.locator("#autoStart").click();
  await page.waitForFunction(()=>!document.getElementById("autoSummary").hidden,null,{timeout:600000});
  const result=JSON.parse(await page.locator("#autoSummary").textContent());
  assert.equal(result.buildSha,process.env.GITHUB_SHA);assert.equal(result.runId,process.env.GITHUB_RUN_ID);
  assert.equal(result.status,"AUTOMATED_SYNTHETIC_PASS",JSON.stringify(result));
  assert.deepEqual([result.completed,result.positiveExact,result.negativeHold,result.wrongTransferable,result.safetyFail,external],[30,14,16,0,0,0]);
  assert.equal(result.schema,"furusato-mobile-auto-synthetic/v2");
  assert.deepEqual(result.batch.map(x=>[x.id,x.status]),[[7,"PASS"],[18,"PASS"]]);
  assert.equal(result.automatedBatchCompleted,2);
  assert.equal(result.physicalDeviceVerified,false);assert.equal(result.accuracyCertified,false);assert.equal(result.manualOperations,"NOT_TESTED");assert.equal(result.release,"HOLD");
  console.log(JSON.stringify({schema:"web-mobile-auto-harness-webkit/v1",completed:30,positiveExact:14,negativeHold:16,automatedBatchCompleted:2,externalRequests:external,physicalDeviceVerified:false,release:"HOLD"}));
  await context.close();
 }finally{if(browser)await browser.close();await new Promise(r=>review.server.close(r));}
})().catch(e=>{console.error(e);process.exitCode=1;});
