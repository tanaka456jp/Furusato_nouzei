"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path"),http=require("node:http"),crypto=require("node:crypto");
const {chromium}=require("../../gas/node_modules/playwright");
async function run(site){
 const m=JSON.parse(fs.readFileSync(path.join(site,"QA_SITE_MANIFEST.json"),"utf8"));
 assert.equal(m.schema,"furusato-remote-manual-synthetic-qa/v1");assert.equal(m.syntheticOnly,true);assert.equal(m.release,"HOLD");
 const files=new Map(m.files.map(f=>[f.path,f]));assert.equal(files.size,m.files.length);
 assert.equal([...files.keys()].filter(n=>n.startsWith("__qa/qa-fixtures/")).length,37);
 assert.equal(files.has("__qa/mobile-auto.js"),false);
 const hash=b=>crypto.createHash("sha256").update(b).digest("hex");
 for(const [n,f] of files){const b=fs.readFileSync(path.join(site,n));assert.equal(b.length,f.size);assert.equal(hash(b),f.sha256);}
 const vc=JSON.parse(fs.readFileSync(path.join(site,"vercel.json"),"utf8"));assert.equal(vc.headers[0].headers.length,7);
 const types={".html":"text/html; charset=utf-8",".js":"text/javascript; charset=utf-8",".mjs":"text/javascript; charset=utf-8",".css":"text/css",".pdf":"application/pdf",".png":"image/png",".jpg":"image/jpeg",".json":"application/json",".wasm":"application/wasm",".gz":"application/gzip"};
 const server=http.createServer((req,res)=>{
  for(const h of vc.headers[0].headers)res.setHeader(h.key,h.value);
  const n=req.url==="/"?"index.html":req.url?.slice(1);
  if(req.method!=="GET"||!files.has(n)){res.writeHead(404);return res.end();}
  res.setHeader("Content-Type",types[path.extname(n)]||"text/plain");res.end(fs.readFileSync(path.join(site,n)));
 });
 let browser;
 try{
  await new Promise(r=>server.listen(0,"127.0.0.1",r));const origin="http://127.0.0.1:"+server.address().port+"/";
  browser=await chromium.launch({headless:true});
  const nojs=await browser.newContext({javaScriptEnabled:false});const quiet=await nojs.newPage();await quiet.goto(origin);assert.equal(await quiet.locator("#qaProduct").isVisible(),false);await nojs.close();
  const context=await browser.newContext({viewport:{width:390,height:844}});let external=0;
  await context.route("**/*",r=>{const u=r.request().url();if(u.startsWith(origin)||u.startsWith("blob:")||u.startsWith("data:"))return r.continue();external++;return r.abort();});
  const p=await context.newPage();await p.goto(origin);await p.locator("#qaProduct").waitFor({state:"visible",timeout:15000});
  assert.equal(await p.locator("#slipFile").isVisible(),false);assert.equal(await p.locator("#batchPdf").isVisible(),false);
  assert.equal(await p.locator('[name=salaryGross]').evaluate(e=>e.readOnly),true);
  await p.locator("#manualExample").click();assert.equal(await p.locator('[name=salaryGross]').inputValue(),"7000000");
  await p.locator("#manualChangeGross").click();assert.equal(await p.locator('[name=salaryGross]').inputValue(),"7000001");
  await p.locator("#manualSingle").selectOption({label:"06-positive-electronic.pdf"});
  await p.locator("#manualLoadSingle").click();await p.waitForFunction(()=>document.querySelector("#slipFile").files[0]?.name==="06-positive-electronic.pdf");
  await p.locator("#slipScan").click();await p.locator("#slipReview").waitFor({state:"visible",timeout:30000});
  assert.equal(await p.locator("#slipConfirm").isChecked(),false);
  await p.locator("#manualClearSingle").click();assert.equal(await p.locator("#slipFile").evaluate(e=>e.files.length),0);
  await p.locator("#slipFile").setInputFiles({name:"unapproved.txt",mimeType:"text/plain",buffer:Buffer.from("synthetic blocked")});
  assert.equal(await p.locator("#slipFile").evaluate(e=>e.files.length),0);
  assert.equal(external,0);
  await context.close();console.log("MANUAL_SYNTHETIC_QA_ISOLATION_SMOKE_PASS (not physical acceptance)");
 }finally{if(browser)await browser.close();await new Promise(r=>server.close(r));}
}
run(path.resolve(process.argv[2])).catch(e=>{console.error(e);process.exitCode=1;});
