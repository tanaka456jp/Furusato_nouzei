"use strict";
// Fixed synthetic fixtures only; never pass a user-selected path.
// Linux WebKit is NOT physical iPhone Safari acceptance.
const assert=require("node:assert/strict");
const path=require("node:path");
const {webkit}=require("../../gas/node_modules/playwright");
const {createReviewServer}=require("../scripts/serve-review.cjs");
const fixtures=path.resolve(__dirname,"../qa-fixtures");
const current={year:"2026",salaryGross:"7000000",salaryIncomeReference:"5200000",deductionsReference:"1670000",socialInsurance:"1000000"};
const prior={year:"2025",salaryGross:"5000000",salaryIncomeReference:"3560000",deductionsReference:"1430000",socialInsurance:"750000"};
const varied={year:"2025",salaryGross:"6431200",salaryIncomeReference:"4704960",deductionsReference:"1389240",socialInsurance:"824600"};
// Four previously recovered WebKit positives are now mandatory regressions.
// Six additional positive fixtures are measured, not assumed to recover.
const cases=[
 ["06-positive-electronic.pdf",current,true],
 ["08-positive-image.png",current,false],
 ["09-positive-lines.png",current,false],
 ["10-bilingual-varied.png",varied,false],
 ["15-bilingual-jpeg.jpg",current,true],
 ["16-bilingual-low-contrast.png",current,false],
 ["17-bilingual-raster.pdf",current,true],
 ["19-bilingual-previous-year.png",prior,false],
 ["24-raster-prior-year.pdf",prior,false],
 ["29-jpeg-prior-year.jpg",prior,true],
 ...["11-bilingual-printed-period.png","12-bilingual-printed-minus.png","13-bilingual-duplicate-label.png","14-bilingual-conflicting-year.png",
 "20-raster-period.pdf","21-raster-minus.pdf","22-raster-duplicate.pdf","23-raster-year-conflict.pdf",
 "25-jpeg-period.jpg","26-jpeg-minus.jpg","27-jpeg-duplicate.jpg","28-jpeg-year-conflict.jpg"].map(name=>[name,null,false])
];
async function main(){
 const review=createReviewServer({root:path.resolve(__dirname,"../dist"),port:0});
 await review.listen();
 const origin="http://127.0.0.1:"+review.server.address().port;
 const results=[];
 let browser,external=0;
 try{
  browser=await webkit.launch({headless:true});
  const context=await browser.newContext({viewport:{width:390,height:900}});
  await context.route("**/*",route=>{
   const u=route.request().url();
   if(u.startsWith(origin+"/")||u.startsWith("blob:")||u.startsWith("data:"))return route.continue();
   external++;return route.abort();
  });
  const page=await context.newPage();
  const field=n=>page.locator('#calculator [name="'+n+'"]');
  const keys=Object.keys(current).filter(k=>k!=="year");
  const blank=async()=>{for(const k of keys)assert.equal(await field(k).inputValue(),"","Unexpected transfer: "+k);};
  for(const [name,truth,required] of cases){
   await page.goto(origin+"/index.html",{waitUntil:"load"});
   await field("year").selectOption("2026");
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   await page.locator("#slipFile").setInputFiles(path.join(fixtures,name));
   const started=Date.now();
   await page.locator("#slipScan").click();
   await page.waitForFunction(()=>!document.getElementById("slipScan").disabled&&!document.getElementById("slipReview").hidden,null,{timeout:180000});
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
   const record={fixture:name,expected:truth?"positive":"negative",required,status,elapsedMs:Date.now()-started};
   results.push(record);console.log(JSON.stringify(record));
  }
  // Same browser and build, but independent mixed-page product route.
  // Previously recovered normal raster page must also be usable in batch.
  await page.goto(origin+"/index.html",{waitUntil:"load"});
  await page.setViewportSize({width:390,height:900});
  await page.locator("#batchPdf").setInputFiles(path.join(fixtures,"18-bilingual-raster-mixed.pdf"));
  await page.locator("#batchScan").click();
  await page.waitForFunction(()=>!document.getElementById("batchScan").disabled&&document.querySelectorAll("#batchRows tr").length===2,null,{timeout:240000});
  const rows=page.locator("#batchRows tr"),first=rows.first(),second=rows.nth(1);
  assert.deepEqual(await page.locator("#batchRows .batch-result").allTextContents(),["—","—"]);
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
  console.log(JSON.stringify({schema:"web-linux-webkit-mixed-raster/v1",normal:batchEligible?"EXACT_CANDIDATE":"HOLD",negative:"HOLD",release:"HOLD"}));
  assert.equal(external,0);
  const positives=results.filter(x=>x.expected==="positive");
  assert.equal(positives.length,10);
  assert.equal(results.filter(x=>x.expected==="negative"&&x.status==="HOLD").length,12);
  console.log(JSON.stringify({schema:"web-linux-webkit-real-synthetic-format/v2",buildSha:process.env.GITHUB_SHA,scope:"synthetic-headless-linux-not-iphone",positiveExact:positives.filter(x=>x.status==="EXACT_CANDIDATE").length,positiveHold:positives.filter(x=>x.status==="HOLD").length,negativeHold:results.filter(x=>x.expected==="negative"&&x.status==="HOLD").length,wrongTransferable:0,externalRequests:external,release:"HOLD"}));
  assert.deepEqual(results.filter(x=>x.required&&x.status!=="EXACT_CANDIDATE").map(x=>x.fixture),[],"Previously recovered WebKit fixtures regressed");
  assert.equal(batchEligible,true,"Previously recovered raster must also recover in mixed batch");
  await context.close();
 }finally{
  if(browser)await browser.close();
  await new Promise(resolve=>review.server.close(resolve));
 }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
