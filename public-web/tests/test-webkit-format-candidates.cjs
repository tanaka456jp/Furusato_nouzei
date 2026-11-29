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
const cases=[
 ["06-positive-electronic.pdf",current,true],
 ["15-bilingual-jpeg.jpg",current,false],
 ["17-bilingual-raster.pdf",current,false],
 ["29-jpeg-prior-year.jpg",prior,false],
 ["20-raster-period.pdf",null,false],
 ["25-jpeg-period.jpg",null,false]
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
    assert.ok(!required,"Electronic positive fixture must recover");
   }
   const record={fixture:name,expected:truth?"positive":"negative",status,elapsedMs:Date.now()-started};
   results.push(record);console.log(JSON.stringify(record));
  }
  assert.equal(external,0);
  const positives=results.filter(x=>x.expected==="positive");
  console.log(JSON.stringify({schema:"web-linux-webkit-real-synthetic-format/v1",buildSha:process.env.GITHUB_SHA,scope:"synthetic-headless-linux-not-iphone",positiveExact:positives.filter(x=>x.status==="EXACT_CANDIDATE").length,positiveHold:positives.filter(x=>x.status==="HOLD").length,negativeHold:results.filter(x=>x.expected==="negative"&&x.status==="HOLD").length,wrongTransferable:0,externalRequests:external,release:"HOLD"}));
  await context.close();
 }finally{
  if(browser)await browser.close();
  await new Promise(resolve=>review.server.close(resolve));
 }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
