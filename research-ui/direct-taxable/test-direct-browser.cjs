"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path"),http=require("node:http");
const {chromium,webkit}=require("playwright");
const {crossBucketGrid,crossBucketTrial}=require("./direct-input.js");
const files=new Map([["/","index.html"],["/direct-input.js","direct-input.js"],["/direct-input-ui.js","direct-input-ui.js"]]);
const server=http.createServer((req,res)=>{
 const file=files.get(req.url);
 if(req.method!=="GET"||!file){res.writeHead(404);res.end();return;}
 res.writeHead(200,{"Content-Type":file.endsWith(".html")?"text/html; charset=utf-8":"text/javascript; charset=utf-8","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"});
 res.end(fs.readFileSync(path.join(__dirname,file)));
});
(async()=>{
 await new Promise((resolve,reject)=>{server.once("error",reject);server.listen(0,"127.0.0.1",resolve);});
 const origin="http://127.0.0.1:"+server.address().port;
 try{
  for(const [name,engine] of [["chromium",chromium],["webkit",webkit]]){
   const browser=await engine.launch({headless:true});
   try{
    for(const width of [390,1366]){
     const context=await browser.newContext({viewport:{width,height:768}});
     const page=await context.newPage();
     const errors=[],external=[];
     page.on("pageerror",e=>errors.push(e.message));
     await context.route("**/*",route=>{if(route.request().url().startsWith(origin+"/"))return route.continue();external.push(route.request().url());return route.abort();});
     await page.goto(origin+"/");
     assert.equal(await page.locator("#research").isDisabled(),true);
     const fill=async(id,v)=>page.locator("#"+id).fill(String(v));
     await page.locator("#mode").selectOption("same");
     for(const [id,value] of Object.entries({nationalOrdinary:100000,nationalLong:50000000,totalIncome:52000000,personalDifference:0,trialDonation:103000}))await fill(id,value);
     await page.locator("#confirmed").check();
     await page.locator("#municipality").selectOption("standard");
     await page.locator("#trial").click();
     assert.match(await page.locator("#trialResult").textContent(),/端数を確認/);
     await fill("remainder",0);await fill("landRemainder",0);
     await page.locator("#trial").click();
     const v={year:2026,mode:"same",nationalOrdinary:100000,nationalLong:50000000,residentOrdinary:null,residentLong:null,totalIncome:52000000,personalDifference:0,remainder:0,confirmed:true};
     const trial=crossBucketTrial(v,"standard",103000,0,0);
     const shown=await page.locator("#trialResult").textContent();
     for(const amount of [trial.ordinary_applied,trial.land_applied,trial.national_saving,trial.local_saving,trial.cost])assert.ok(shown.includes(amount.toLocaleString("ja-JP")+"円"));
     await page.locator("#research").click();
     const grid=crossBucketGrid(v,"standard",0,0);
     const result=await page.locator("#researchResult").textContent();
     assert.match(result,/総合課税＋一般長期譲渡の研究範囲/);
     assert.ok(result.includes(grid.checked_count.toLocaleString("ja-JP")));
     if(!grid.boundary_passes)assert.ok(result.includes(grid.last_passing_grid_point.toLocaleString("ja-JP")+"円"));
     await fill("landRemainder",1);
     assert.equal(await page.locator("#trialResult").textContent(),"");
     assert.equal(await page.locator("#researchResult").textContent(),"");
     await page.locator("#research").click();
     assert.match(await page.locator("#researchResult").textContent(),/総合課税内のみ/);
     await page.locator("#totalIncome").fill("");
     assert.equal(await page.locator("#research").isDisabled(),true);
     assert.equal(await page.locator("#researchResult").textContent(),"");
     assert.equal(await page.locator("#trialResult").textContent(),"");
     assert.match(await page.locator("main").textContent(),/寄附限度額：未提供（研究専用）/);
     assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
     assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
     await page.locator('button[type="reset"]').click();
     assert.equal(await page.locator("#nationalOrdinary").inputValue(),"");
     assert.equal(await page.locator("#research").isDisabled(),true);
     await context.close();
     console.log("DIRECT_TAXABLE_REAL_BROWSER_PASS "+name+" "+width+"px; synthetic loopback; not physical iPhone");
    }
   }finally{await browser.close();}
  }
 }finally{await new Promise(resolve=>server.close(resolve));}
})().catch(e=>{console.error(e);process.exitCode=1;});
