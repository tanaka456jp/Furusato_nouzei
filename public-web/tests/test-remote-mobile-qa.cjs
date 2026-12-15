"use strict";
// Exercise the exact static bundle at a non-root path. No hosting account,
// real data, public network requests or deployment.
const assert=require("node:assert/strict"),fs=require("node:fs"),os=require("node:os"),path=require("node:path"),http=require("node:http"),crypto=require("node:crypto");
const {webkit}=require("../../gas/node_modules/playwright");
const {build}=require("../scripts/build-remote-mobile-qa.cjs");
const {audit}=require("../scripts/audit-remote-mobile-https.cjs");
const {scoreAuto}=require("../quality/score-mobile-synthetic.cjs");
const {mobileMemoryEvent,mobileMemory,mobileProgress}=require("./mobile-memory-diagnostic.cjs");
async function testRemote(){
 const parent=fs.mkdtempSync(path.join(os.tmpdir(),"furusato-remote-qa-")),site=path.join(parent,"site");
 let server,browser,intentionalClose=false;
 try{
  const built=build(site);
  assert.equal(built.fixtures,32);assert.equal(built.buildSha,process.env.GITHUB_SHA);assert.equal(built.runId,process.env.GITHUB_RUN_ID);
  const manifest=JSON.parse(fs.readFileSync(path.join(site,"QA_SITE_MANIFEST.json"),"utf8"));
  const files=new Map(manifest.files.map(x=>[x.path,x]));
  assert.equal(files.size,manifest.files.length);assert.equal(built.files,files.size+1);
  assert.deepEqual([...files.keys()].filter(n=>n.endsWith(".html")).sort(),["404.html","index.html"]);
  assert.ok(files.has("licenses/tessdata-LICENSE.txt"),"The packaged language models require their upstream license");
  for(const [n,e] of files){
   const bytes=fs.readFileSync(path.join(site,n));
   assert.equal(bytes.length,e.size);assert.equal(crypto.createHash("sha256").update(bytes).digest("hex"),e.sha256);
  }
  const html=fs.readFileSync(path.join(site,"index.html"),"utf8");
  assert.ok(html.includes('id="qaProduct" hidden inert aria-hidden="true"')&&html.includes('http-equiv="Content-Security-Policy"'));
  assert.ok(!/<a\b[^>]*\bhref=/i.test(html));
  const headers=Object.fromEntries(fs.readFileSync(path.join(site,"_headers"),"utf8").trim().split("\n").slice(1).map(line=>{const i=line.indexOf(":");return [line.slice(0,i).trim(),line.slice(i+1).trim()];}));
  // Independently verify Vercel's native config against the generic policy
  // and an explicit security contract. No fallback rewrites or functions.
  const vc=JSON.parse(fs.readFileSync(path.join(site,"vercel.json"),"utf8"));
  assert.deepEqual(Object.keys(vc),["headers"]);
  assert.equal(vc.headers.length,1);
  assert.deepEqual(Object.keys(vc.headers[0]).sort(),["headers","source"]);
  assert.equal(vc.headers[0].source,"/(.*)");
  const native=Object.fromEntries(vc.headers[0].headers.map(x=>[x.key,x.value]));
  assert.equal(vc.headers[0].headers.length,7);
  assert.deepEqual(native,headers);
  assert.deepEqual(native,{
   "Content-Security-Policy":"default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self'; img-src 'self' data: blob:; font-src 'none'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
   "X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY",
   "Referrer-Policy":"no-referrer","Permissions-Policy":"camera=(), microphone=(), geolocation=()",
   "X-Robots-Tag":"noindex, nofollow, noarchive","Cache-Control":"no-store"
  });
  assert.ok(files.has("vercel.json"));
  const types={".html":"text/html; charset=utf-8",".js":"text/javascript; charset=utf-8",".mjs":"text/javascript; charset=utf-8",".css":"text/css; charset=utf-8",".wasm":"application/wasm",".gz":"application/gzip",".json":"application/json",".png":"image/png",".jpg":"image/jpeg",".pdf":"application/pdf"};
  const prefix="/qa-check/";
  server=http.createServer((req,res)=>{
   for(const [k,v] of Object.entries(headers))res.setHeader(k,v);
   if(!["GET","HEAD"].includes(req.method)){res.writeHead(405);return res.end();}
   const name=req.url===prefix?"index.html":req.url?.startsWith(prefix)?req.url.slice(prefix.length):"";
   if(!files.has(name)&&name!=="QA_SITE_MANIFEST.json"){res.writeHead(404);return res.end();}
   const bytes=fs.readFileSync(path.join(site,name));
   res.writeHead(200,{"Content-Type":types[path.extname(name)]||"text/plain","Content-Length":bytes.length});res.end(req.method==="HEAD"?undefined:bytes);
  });
  await new Promise((resolve,reject)=>{server.once("error",reject);server.listen(0,"127.0.0.1",resolve);});
  const origin="http://127.0.0.1:"+server.address().port,url=origin+prefix;
  const expectedCore=process.env.FURUSATO_WEBKIT_EXPECTED_CORE_SHA256;
  if(expectedCore!==undefined){
   assert.equal(process.platform,"linux");assert.match(expectedCore,/^[0-9a-f]{64}$/);
   const response=await fetch(url+"vendor/tesseract/core/tesseract-core-lstm.wasm.js");
   assert.equal(response.status,200);
   const actual=crypto.createHash("sha256").update(Buffer.from(await response.arrayBuffer())).digest("hex");
   assert.equal(actual,expectedCore,"Unexpected served remote OCR research loader");
   console.log("WEB_REMOTE_RESEARCH_CORE_SHA256 "+actual);
  }
  for(const n of ["about.html","privacy.html","terms.html","MOBILE_QA_MANIFEST.json","scripts/serve-review.cjs","__qa/qa-fixtures/01-electronic-not-slip.pdf"])assert.equal((await fetch(url+n)).status,404);
  assert.equal((await fetch(url,{method:"POST"})).status,405);
  // Exercise the static HTTPS preflight logic against the isolated local
  // server via a test adapter. This is NOT a public HTTPS access result.
  const manifestBytes=fs.readFileSync(path.join(site,"QA_SITE_MANIFEST.json"));
  const preflight={url:"https://furusato-synthetic-mobile-qa.vercel.app",manifestBytes,
   manifestSha256:crypto.createHash("sha256").update(manifestBytes).digest("hex"),
   buildSha:built.buildSha,runId:built.runId};
  const localRequest=(u,options)=>fetch(url+new URL(u).pathname.slice(1),options);
  const checked=await audit(preflight,localRequest);
  assert.equal(checked.status,"STATIC_HTTP_PREFLIGHT_PASS");
  assert.equal(checked.verifiedAssets,manifest.files.length-3);
  assert.equal(checked.deniedRoutes,7);
  assert.equal(checked.browserRunVerified,false);
  await assert.rejects(audit({...preflight,url:"https://unrelated.vercel.app"},localRequest),/Unapproved QA host/);
  await assert.rejects(audit({...preflight,manifestSha256:"0".repeat(64)},localRequest),/Manifest pin mismatch/);
  await assert.rejects(audit(preflight,async()=>new Response("wrong",{status:200})),/Security header mismatch/);
  await assert.rejects(audit(preflight,async(u,opts)=>{
   const res=await localRequest(u,opts);
   const changed=Buffer.alloc(files.get("index.html").size,0);
   await res.body?.cancel();
   return new Response(changed,{status:200,headers:res.headers});
  }),/Root hash mismatch/);
  console.log(JSON.stringify({...checked,schema:"web-remote-host-preflight-local-adapter/v1",httpsHostVerified:false}));
  browser=await webkit.launch({headless:true});
  const nojs=await browser.newContext({javaScriptEnabled:false,viewport:{width:390,height:844}});
  const quiet=await nojs.newPage();await quiet.goto(url);assert.equal(await quiet.locator("#slipFile").isVisible(),false);assert.equal(await quiet.locator("#batchPdf").isVisible(),false);await nojs.close();
  const context=await browser.newContext({viewport:{width:390,height:844},acceptDownloads:true});let external=0;
  await context.route("**/*",route=>{const u=route.request().url();if(u.startsWith(url)||u.startsWith("blob:")||u.startsWith("data:"))return route.continue();external++;return route.abort();});
  const page=await context.newPage();
  browser.on("disconnected",()=>{if(!intentionalClose)console.error("REMOTE_WEBKIT_UNEXPECTED_DISCONNECT");});
  page.on("crash",()=>console.error("REMOTE_WEBKIT_PAGE_CRASH"));
  const memoryResearch=process.platform==="linux"&&process.env.FURUSATO_WEBKIT_MOBILE_MEMORY_RESEARCH==="1";
  if(memoryResearch){
   const runtime=browser.version(),progress=mobileProgress();
   page.on("console",msg=>{
    const event=mobileMemoryEvent(msg.text());
    progress.observe(event);
    if(event)console.log(JSON.stringify({schema:"web-mobile-case-memory/v1",buildSha:process.env.GITHUB_SHA,runtime,route:"remote",...event,memory:mobileMemory(),release:"HOLD"}));
   });
   page.on("crash",()=>console.log(JSON.stringify({schema:"web-mobile-case-interruption/v1",runtime,route:"remote",diagnostic:"PAGE_CRASH",buildSha:process.env.GITHUB_SHA,...progress.snapshot(),memory:mobileMemory(),release:"HOLD"})));
  }
  let navigations=0;
  page.on("framenavigated",frame=>{if(frame===page.mainFrame())navigations++;});
  // As in the local harness, expose fixed synthetic case/stage codes only.
  // Never print arbitrary page console or OCR text.
  page.on("console",msg=>{
   if(/^MOBILE_QA_(?:CHECKPOINT [0-9]+ [0-9]+|BEGIN [0-9]+|NORMAL_HOLD [0-9]+ [A-Z_]+|READ_FAILURE [0-9]+ [A-Z_]+|READ_PHASE [0-9]+ (?:RAW_VETO|ORIGINAL|ENHANCED|SEPARATE_CROP|FIELD_CROP|BILINGUAL_CROP|GRID_DIGIT|GRID_HEADER|GRID_LABEL|JPN_INIT_START|JPN_INIT_CORE|JPN_INIT_MODEL|JPN_INIT_API|ENG_INIT_START|ENG_INIT_CORE|ENG_INIT_MODEL|ENG_INIT_API)|BATCH_READ_FAILURE (?:7|18) [12] (?:OCR_WORKER_INIT|OCR_WORKER_RECOGNIZE|OCR_WORKER_RECOGNIZE_IMAGE_READ|OCR_WORKER_RECOGNIZE_FILE_READ|OCR_WORKER_RECOGNIZE_RUNTIME|OCR_WORKER_RECOGNIZE_WASM_MEMORY|OCR_WORKER_RECOGNIZE_WASM_TRAP|OCR_WORKER_RECOGNIZE_WASM_EXCEPTION|OCR_WORKER_RECOGNIZE_JS_TYPE|OCR_WORKER_RECOGNIZE_JS_RANGE|OCR_WORKER_RECOGNIZE_ENCODE|OCR_WORKER_PARAMETERS|OCR_WORKER_TERMINATE|OCR_WORKER_INIT_TIMEOUT|OCR_WORKER_RECOGNIZE_TIMEOUT|OCR_WORKER_PARAMETERS_TIMEOUT|OCR_WORKER_TERMINATE_TIMEOUT|BILINGUAL_RECHECK_FAILED|BATCH_PAGE_READ) (?:RAW_VETO|ORIGINAL|ENHANCED|SEPARATE_CROP|FIELD_CROP|BILINGUAL_CROP|GRID_DIGIT|GRID_HEADER|GRID_LABEL|JPN_INIT_START|JPN_INIT_CORE|JPN_INIT_MODEL|JPN_INIT_API|ENG_INIT_START|ENG_INIT_CORE|ENG_INIT_MODEL|ENG_INIT_API|NONE)|FAILURE [0-9]+ [A-Z_]+)$/.test(msg.text()))
    console.log("REMOTE_"+msg.text());
  });
  await page.goto(url);
  assert.equal(await page.locator("#slipFile").isVisible(),false);assert.equal(await page.locator("#batchPdf").isVisible(),false);
  await page.locator("#autoStart").click();
  await page.locator("#autoSummary").waitFor({state:"visible",timeout:600000});
  const result=JSON.parse(await page.locator("#autoSummary").textContent());
  const summary=scoreAuto(result,process.env.GITHUB_SHA,process.env.GITHUB_RUN_ID);
  // Report the exact fixed normal case IDs even when the assertion fails.
  // The independent scorer remains authoritative and rejects normal HOLD.
  const normalHoldIds=result.rows.filter(x=>x.expected==="EXACT"&&x.recognition==="HOLD").map(x=>x.id);
  console.log(JSON.stringify({schema:"web-remote-synthetic-qa-diagnostic/v1",normalHoldIds,positiveExact:summary.positiveExact,negativeHold:summary.negativeHold,batchPass:summary.batchPass,externalRequests:external,navigations,release:"HOLD"}));
  assert.equal(summary.status,"REPORTED_AUTOMATED_SYNTHETIC_PASS",JSON.stringify(summary));
  assert.deepEqual(normalHoldIds,[]);
  assert.ok(navigations>=32,"Every remote fixed case must use a fresh document");
  assert.equal(external,0);
  const event=page.waitForEvent("download",{timeout:15000});await page.locator("#autoDownload").click();
  const download=await event;assert.equal(download.suggestedFilename(),"mobile-auto-synthetic-result.json");
  assert.deepEqual(JSON.parse(fs.readFileSync(await download.path(),"utf8")),result);
  await context.close();
  console.log(JSON.stringify({schema:"web-remote-synthetic-qa-subpath/v1",completed:30,batchPass:2,externalRequests:0,physicalDeviceVerified:false,httpsHostVerified:false,release:"HOLD"}));
 }finally{
  intentionalClose=true;
  if(browser)await browser.close();
  if(server)await new Promise(resolve=>server.close(resolve));
  fs.rmSync(parent,{recursive:true,force:true});
 }
}
module.exports={testRemote};
if(require.main===module){testRemote().catch(error=>{console.error(error);process.exitCode=1;});}
