"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path"),http=require("node:http"),crypto=require("node:crypto");
const {chromium,webkit}=require("../../gas/node_modules/playwright");
const repeat=process.argv[3]==="--repeat-webkit";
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
  browser=await (repeat?webkit:chromium).launch({headless:true});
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
  if(!repeat){
   // Exercise a delayed fixed-fixture fetch, not a mocked OCR result.
   // Old review/consent must disappear before the network completes.
   let release,started,finished;
   const gate=new Promise(r=>release=r),requestStarted=new Promise(r=>started=r),requestFinished=new Promise(r=>finished=r);
   const delayed="**/__qa/qa-fixtures/08-positive-image.png";
   await p.route(delayed,async route=>{started();try{await gate;await route.continue();}finally{finished();}});
   try{
    await p.locator("#manualSingle").selectOption({label:"06-positive-electronic.pdf"});
    await p.locator("#manualLoadSingle").click();
    await p.waitForFunction(()=>document.querySelector("#slipFile").files[0]?.name==="06-positive-electronic.pdf");
    await p.locator("#slipScan").click();
    await p.waitForFunction(()=>!document.querySelector("#slipScan").disabled&&!document.querySelector("#slipReview").hidden&&document.querySelector("#slipReview p")?.textContent.startsWith("項目候補を抽出しました"),null,{timeout:30000});
    await p.locator("#slipConfirm").check();
    assert.equal(await p.locator("#slipTransfer").isEnabled(),true);
    await p.locator("#manualSingle").selectOption({label:"08-positive-image.png"});
    await p.locator("#manualLoadSingle").click();
    await requestStarted;
    assert.equal(await p.locator("#slipFile").evaluate(e=>e.files.length),0);
    assert.equal(await p.locator("#slipConfirm").isChecked(),false);
    assert.equal(await p.locator("#slipTransfer").isDisabled(),true);
    assert.match(await p.locator("#manualStatus").textContent(),/準備中/);
    await p.locator("#manualClearSingle").click();
    release();await requestFinished;
    // Wait for the previously delayed response and digest callback to settle.
    await p.waitForTimeout(500);
    assert.equal(await p.locator("#slipFile").evaluate(e=>e.files.length),0);
    assert.equal(await p.locator("#manualStatus").textContent(),"単票消去");
    assert.equal(await p.locator("#slipTransfer").isDisabled(),true);
    console.log("MANUAL_QA_M03_PENDING_FIXTURE_CLEAR_PASS");
   }finally{release();await p.unroute(delayed);}
   // M03 extended: start the real image reader and replace its source
   // before yielding back to the asynchronous decode/OCR continuation.
   await p.locator("#manualSingle").selectOption({label:"08-positive-image.png"});
   await p.locator("#manualLoadSingle").click();
   await p.waitForFunction(()=>document.querySelector("#slipFile").files[0]?.name==="08-positive-image.png"&&document.querySelector("#manualStatus").textContent.includes("選択済み"));
   await p.locator("#manualSingle").selectOption({label:"06-positive-electronic.pdf"});
   await p.evaluate(()=>{
    const scan=document.querySelector("#slipScan");
    if(scan.disabled)throw Error("M03 reader was not ready");
    scan.click();
    if(!scan.disabled)throw Error("M03 real image read did not begin");
    document.querySelector("#manualLoadSingle").click();
    if(document.querySelector("#slipFile").files.length!==0||!document.querySelector("#slipTransfer").disabled)
     throw Error("M03 stale source was still available");
   });
   await p.waitForFunction(()=>!document.querySelector("#slipScan").disabled&&document.querySelector("#slipFile").files[0]?.name==="06-positive-electronic.pdf"&&document.querySelector("#manualStatus").textContent.includes("選択済み"),null,{timeout:180000});
   assert.equal(await p.locator("#slipConfirm").isChecked(),false);
   assert.equal(await p.locator("#slipTransfer").isDisabled(),true);
   assert.equal(await p.locator('[name=salaryGross]').inputValue(),"");
   await p.locator("#slipScan").click();
   await p.waitForFunction(()=>!document.querySelector("#slipScan").disabled&&!document.querySelector("#slipConfirm").disabled&&document.querySelector("#slipReview p")?.textContent.startsWith("項目候補を抽出しました"),null,{timeout:30000});
   await p.locator("#slipConfirm").check();
   await p.locator("#slipTransfer").click();
   assert.equal(await p.locator('[name=salaryGross]').inputValue(),"7000000");
   await p.locator("#manualClearSingle").click();
   console.log("MANUAL_QA_M03_ACTIVE_IMAGE_READ_REPLACEMENT_PASS (hosted browser only)");
  }
  if(!repeat){
   const year=p.locator('[name=year]'),gross=p.locator('[name=salaryGross]');
   const form=p.locator("#calculator"),check=p.locator("#slipConfirm"),transfer=p.locator("#slipTransfer");
   async function candidate(){
    await p.locator("#manualClearSingle").click();
    await year.selectOption("2026");
    await p.locator("#manualSingle").selectOption({label:"06-positive-electronic.pdf"});
    await p.locator("#manualLoadSingle").click();
    await p.waitForFunction(()=>document.querySelector("#slipFile").files[0]?.name==="06-positive-electronic.pdf"&&document.querySelector("#manualStatus").textContent.includes("選択済み"));
    await p.locator("#slipScan").click();
    await p.waitForFunction(()=>!document.querySelector("#slipScan").disabled&&!document.querySelector("#slipConfirm").disabled&&!document.querySelector("#slipReview").hidden,null,{timeout:30000});
    await check.check();
    assert.equal(await transfer.isEnabled(),true);
   }
   async function blocked(){
    assert.equal(await check.isChecked(),false);
    assert.equal(await transfer.isDisabled(),true);
    assert.equal(await form.evaluate(e=>e.dataset.ocrReviewPending),"true");
   }
   await candidate();
   await year.selectOption("2025");
   await blocked();
   assert.equal(await gross.inputValue(),"");
   await year.selectOption("2026");
   await blocked();
   await candidate();
   await p.locator("#manualChangeGross").click();
   await blocked();
   assert.equal(await gross.inputValue(),"7000001");
   await candidate();
   await transfer.click();
   assert.equal(await gross.inputValue(),"7000000");
   assert.equal(await form.evaluate(e=>e.dataset.ocrYear),"2026");
   await p.locator("#manualChangeGross").click();
   assert.equal(await gross.inputValue(),"7000001");
   assert.equal(await form.evaluate(e=>e.dataset.ocrYear),"2026");
   assert.equal(await form.evaluate(e=>e.dataset.ocrOriginalGross),"7000000");
   assert.equal(await form.evaluate(e=>e.dataset.ocrManualReviewRequired),"true");
   assert.equal(await p.locator('[name=correctedSourceReviewed]').isChecked(),false);
   await blocked();
   await p.locator("#manualClearSingle").click();
   console.log("MANUAL_QA_M04_YEAR_AND_AMOUNT_INVALIDATION_PASS (hosted browser only)");
  }
  if(!repeat){
   // M05: exercise the real reader on a 20-page raster source, cancel
   // while it is running, then read a different fixed electronic PDF.
   const scan=p.locator("#batchScan"),status=p.locator("#batchStatus");
   const rows=p.locator("#batchRows > tr");
   async function loadBatch(name){
    await p.locator("#manualBatch").selectOption({label:name});
    await p.locator("#manualLoadBatch").click();
    await p.waitForFunction(n=>document.querySelector("#batchPdf").files[0]?.name===n&&document.querySelector("#manualStatus").textContent.includes("選択済み"),name);
   }
   async function assertEmpty(){
    assert.equal(await rows.count(),0);
    assert.equal(await p.locator("#batchPdf").evaluate(e=>e.files.length),0);
    assert.equal(await p.locator("#batchTable").isVisible(),false);
    for(const id of ["batchCalculate","batchDownload","batchPrint"])assert.equal(await p.locator("#"+id).isDisabled(),true);
   }
   await loadBatch("04-batch-20-pages.pdf");
   await scan.click();
   await p.waitForFunction(()=>document.querySelector("#batchScan").disabled&&document.querySelector("#batchStatus").textContent.includes(" / 20 ページを確認中"),null,{timeout:30000});
   await p.locator("#manualClearBatch").click();
   await assertEmpty();
   await p.waitForFunction(()=>!document.querySelector("#batchScan").disabled,null,{timeout:180000});
   await assertEmpty();
   assert.match(await status.textContent(),/一覧を消去/);
   await loadBatch("07-positive-mixed-batch.pdf");
   await scan.click();
   await p.waitForFunction(()=>!document.querySelector("#batchScan").disabled&&document.querySelector("#batchStatus").textContent.includes("2ページの処理が終了"),null,{timeout:180000});
   assert.equal(await rows.count(),2);
   assert.match(await status.textContent(),/確認候補1ページ、原票確認待ち1ページ、読取不能0ページ/);
   assert.equal(await rows.nth(0).locator('[data-field="salaryGross"]').inputValue(),"7000000");
   assert.equal(await p.locator("#batchRows > tr[data-read-failure-stage]").count(),0);
   assert.equal(await p.locator("#batchDownload").isDisabled(),true);
   assert.equal(await p.locator("#batchPrint").isDisabled(),true);
   // M08: actual browser CSV download of unconfirmed rows. HOLD is allowed
   // as a review report, but no derived donation amounts may escape.
   await p.locator("#batchCalculate").click();
   assert.match(await status.textContent(),/概算 0件、控除余地なし 0件、HOLD 2件/);
   const [file]=await Promise.all([p.waitForEvent("download"),p.locator("#batchDownload").click()]);
   assert.equal(file.suggestedFilename(),"furusato_batch_review.csv");
   assert.equal(await file.failure(),null);
   const csv=fs.readFileSync(await file.path());
   assert.deepEqual([...csv.subarray(0,3)],[239,187,191]);
   const lines=csv.toString("utf8").slice(1).trimEnd().split("\r\n");
   assert.equal(lines.length,3);
   const cells=line=>{const fields=line.match(/"(?:[^"]|"")*"/g);assert.equal(fields.join(","),line);return fields.map(s=>s.slice(1,-1).replace(/""/g,'"'));};
   const header=cells(lines[0]);
   for(const line of lines.slice(1)){
    const values=cells(line);assert.equal(values.length,header.length);
    for(const name of ["寄附上限額の概算","ワンストップ参考上限","確定申告参考上限（千円刻み）"]){
     assert.ok(header.includes(name));assert.equal(values[header.indexOf(name)],"");
    }
    assert.equal(values[header.indexOf("状態")],"HOLD");
   }
   // Observe the real button handler without opening a system print dialog.
   await p.evaluate(()=>{window.__qaPrintCalls=0;window.print=()=>{window.__qaPrintCalls++;};});
   await p.locator("#batchPrint").click();
   assert.equal(await p.evaluate(()=>window.__qaPrintCalls),1);
   assert.equal(await p.locator("body").evaluate(e=>e.classList.contains("batch-print")),true);
   await p.evaluate(()=>window.dispatchEvent(new Event("afterprint")));
   assert.equal(await p.locator("body").evaluate(e=>e.classList.contains("batch-print")),false);
   console.log("MANUAL_QA_M08_HOLD_CSV_AND_PRINT_HANDLER_PASS (not OS print acceptance)");
   // M06: exercise the persisted-page lifecycle with populated batch rows.
   await p.evaluate(()=>window.dispatchEvent(new PageTransitionEvent("pageshow",{persisted:true})));
   await assertEmpty();
   await p.locator("#manualClearBatch").click();
   await assertEmpty();
   console.log("MANUAL_QA_M05_CANCEL_AND_ELECTRONIC_RETRY_PASS (hosted browser only)");
  }
  if(!repeat){
   const gross=p.locator('[name=salaryGross]'),check=p.locator("#slipConfirm"),transfer=p.locator("#slipTransfer");
   async function confirmedCandidate(){
    await p.locator("#manualClearSingle").click();
    await p.locator('[name=year]').selectOption("2026");
    await p.locator("#manualSingle").selectOption({label:"06-positive-electronic.pdf"});
    await p.locator("#manualLoadSingle").click();
    await p.waitForFunction(()=>document.querySelector("#slipFile").files[0]?.name==="06-positive-electronic.pdf"&&document.querySelector("#manualStatus").textContent.includes("選択済み"));
    await p.locator("#slipScan").click();
    await p.waitForFunction(()=>!document.querySelector("#slipScan").disabled&&!document.querySelector("#slipConfirm").disabled&&!document.querySelector("#slipReview").hidden,null,{timeout:30000});
    await check.check();assert.equal(await transfer.isEnabled(),true);
   }
   async function assertFresh(){
    assert.equal(await gross.inputValue(),"");
    assert.equal(await p.locator("#slipFile").evaluate(e=>e.files.length),0);
    assert.equal(await check.isChecked(),false);
    assert.equal(await transfer.isDisabled(),true);
    assert.equal(await p.locator("#slipReview").isVisible(),false);
    assert.equal(await p.locator("#result").isVisible(),false);
    assert.equal(await p.locator("#calculator").evaluate(e=>e.dataset.ocrYear),undefined);
   }
   await confirmedCandidate();
   // M07: responsive viewport changes must preserve review state. This is
   // not a physical rotation or a pinch-zoom test.
   for(const viewport of [{width:844,height:390},{width:320,height:640},{width:390,height:844}]){
    await p.setViewportSize(viewport);
    for(const locator of [check,transfer]){
     assert.equal(await locator.isVisible(),true);
     const box=await locator.boundingBox();assert.ok(box&&box.width>0&&box.width<=viewport.width);
    }
    assert.equal(await check.isChecked(),true);assert.equal(await transfer.isEnabled(),true);
    assert.equal(await gross.inputValue(),"");
   }
   console.log("MANUAL_QA_M07_VIEWPORT_REVIEW_STATE_PASS (hosted browser only)");
   await transfer.click();assert.equal(await gross.inputValue(),"7000000");
   await p.evaluate(()=>window.dispatchEvent(new PageTransitionEvent("pagehide",{persisted:true})));
   await assertFresh();
   await p.evaluate(()=>window.dispatchEvent(new PageTransitionEvent("pageshow",{persisted:true})));
   await assertFresh();
   await confirmedCandidate();
   await transfer.click();assert.equal(await gross.inputValue(),"7000000");
   await p.reload();
   await p.locator("#qaProduct").waitFor({state:"visible",timeout:15000});
   await assertFresh();
   console.log("MANUAL_QA_M06_LIFECYCLE_AND_RELOAD_PASS (synthetic lifecycle, not physical BFCache)");
  }
  if(repeat){
   // No mocked recognition, reload, or successful retry substitution.
   await p.evaluate(()=>{const orig=Tesseract.createWorker;window.__qaWorkerStarts=0;Tesseract.createWorker=function(...args){window.__qaWorkerStarts++;return orig.apply(this,args);};});
   let navigations=0;p.on("framenavigated",frame=>{if(frame===p.mainFrame())navigations++;});
   const phaseCodes=new Set(["JPN_INIT_START","JPN_INIT_CORE","JPN_INIT_MODEL","JPN_INIT_API","ENG_INIT_START","ENG_INIT_CORE","ENG_INIT_MODEL","ENG_INIT_API","RAW_VETO","ORIGINAL","ENHANCED","SEPARATE_CROP","FIELD_CROP","BILINGUAL_CROP","GRID_DIGIT","GRID_HEADER","GRID_LABEL"]);
   async function scan(name,positive,attempt){
    await p.locator("#manualSingle").selectOption({label:name});
    await p.locator("#manualLoadSingle").click();
    await p.waitForFunction(n=>document.querySelector("#slipFile").files[0]?.name===n&&document.querySelector("#manualStatus").textContent.includes("選択済み"),name);
    const before=await p.evaluate(()=>window.__qaWorkerStarts);
    await p.locator("#slipScan").click();
    await p.waitForFunction(()=>!document.querySelector("#slipScan").disabled&&!document.querySelector("#slipReview").hidden,null,{timeout:180000});
    const state=await p.evaluate(()=>{const r=document.querySelector("#slipReview"),s=r.querySelector("p")?.textContent||"";return {starts:window.__qaWorkerStarts,phase:r.dataset.ocrFailurePhase||null,failed:s.startsWith("OCRを完了できませんでした"),recognized:s.startsWith("項目候補を抽出しました"),held:s.startsWith("読み取りを保留しました"),confirmed:document.querySelector("#slipConfirm").checked,transferDisabled:document.querySelector("#slipTransfer").disabled,blank:["salaryGross","socialInsurance","salaryIncomeReference","deductionsReference"].every(k=>document.querySelector("#calculator").elements.namedItem(k).value==="")};});
    console.log(JSON.stringify({schema:"manual-same-page-ocr/v1",id:Number(name.slice(0,2)),attempt,workerStarts:state.starts-before,phase:phaseCodes.has(state.phase)?state.phase:"NONE",readerFailed:state.failed,release:"HOLD"}));
    assert.ok(state.starts>before,"Expected a real OCR worker start");
    assert.equal(state.failed,false,"Reader failure is not content HOLD");
    assert.equal(state.confirmed,false);assert.equal(state.blank,true);
    assert.equal(state.recognized,positive);assert.equal(state.held,!positive);
    if(!positive)assert.equal(state.transferDisabled,true);
   }
   await scan("08-positive-image.png",true,1);
   await scan("17-bilingual-raster.pdf",true,1);
   for(let n=1;n<=10;n++)await scan("03-photo-not-slip.png",false,n);
   assert.equal(navigations,0);
   console.log("MANUAL_M02_SAME_DOCUMENT_REAL_WORKER_10_PASS");
  }
  assert.equal(external,0);
  await context.close();console.log("MANUAL_SYNTHETIC_QA_ISOLATION_SMOKE_PASS (not physical acceptance)");
 }finally{if(browser)await browser.close();await new Promise(r=>server.close(r));}
}
run(path.resolve(process.argv[2])).catch(e=>{console.error(e);process.exitCode=1;});
