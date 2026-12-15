"use strict";
/**
 * Real headless Chromium OCR startup smoke; synthetic canvas only.
 * Never sends a document, calls Google, or opens a public port.
 * Success means the local WASM/jpn model starts, NOT OCR accuracy.
 */
const assert=require("node:assert/strict");
const path=require("node:path");
const zlib=require("node:zlib");
const {chromium,webkit}=require("../../gas/node_modules/playwright");
const root=path.resolve(__dirname,"..","dist");
// A one-page PDF with ONLY an RGB image XObject, no BT/Tj/Text operators.
// All pixels are synthetic. The PDF is assembled in memory and never
// uploaded to GitHub, an artifact or any remote server.
function imageOnlyPdf(blank=false){
 const w=1100,h=800,pixels=Buffer.alloc(w*h*3,255);
 if(!blank){
  for(let y=80;y<730;y++)for(let x=60;x<1020;x++){
   const stroke=(y%91<5&&x%37<26)||(x%131<4&&y%41<27);
   if(stroke){
    const i=(y*w+x)*3;
    pixels[i]=pixels[i+1]=pixels[i+2]=30;
   }
  }
 }
 const encoded=zlib.deflateSync(pixels,{level:6});
 const objects=[
  Buffer.from("<< /Type /Catalog /Pages 2 0 R >>"),
  Buffer.from("<< /Type /Pages /Count 1 /Kids [3 0 R] >>"),
  Buffer.from("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 1100 800] /Resources << /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>"),
  Buffer.from("<< /Length 31 >>\nstream\nq 1100 0 0 800 0 0 cm /Im0 Do Q\nendstream"),
  Buffer.concat([Buffer.from("<< /Type /XObject /Subtype /Image /Width 1100 /Height 800 /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode /Length "+encoded.length+" >>\nstream\n"),encoded,Buffer.from("\nendstream")])
 ];
 const blocks=[Buffer.from("%PDF-1.4\n%\xE2\xE3\xCF\xD3\n","binary")],offsets=[0];
 let length=blocks[0].length;
 for(let i=0;i<objects.length;i++){
  offsets.push(length);
  const obj=Buffer.concat([Buffer.from((i+1)+" 0 obj\n"),objects[i],Buffer.from("\nendobj\n")]);
  blocks.push(obj);length+=obj.length;
 }
 const start=length;
 const xref=["xref","0 "+(objects.length+1),"0000000000 65535 f "];
 for(let i=1;i<offsets.length;i++)xref.push(String(offsets[i]).padStart(10,"0")+" 00000 n ");
 const trailer=Buffer.from(xref.join("\n")+"\ntrailer\n<< /Size "+(objects.length+1)+" /Root 1 0 R >>\nstartxref\n"+start+"\n%%EOF\n");
 blocks.push(trailer);
 return Buffer.concat(blocks);
}

// Two *fictional* taxpayers: one synthetic image-only slip per PDF page.
// No personal names or real salary statements are embedded in the fixture.
function twoPageImagePdf(){
 const w=1100,h=800,pixels=Buffer.alloc(w*h*3,255);
 for(let y=80;y<730;y++)for(let x=60;x<1020;x++){
  if((y%91<5&&x%37<26)||(x%131<4&&y%41<27)){
   const i=(y*w+x)*3;pixels[i]=pixels[i+1]=pixels[i+2]=30;
  }
 }
 const image=zlib.deflateSync(pixels,{level:6});
 const stream=Buffer.from("q 1100 0 0 800 0 0 cm /Im0 Do Q");
 const objects=[
  Buffer.from("<< /Type /Catalog /Pages 2 0 R >>"),
  Buffer.from("<< /Type /Pages /Count 2 /Kids [3 0 R 6 0 R] >>"),
  Buffer.from("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 1100 800] /Resources << /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>"),
  Buffer.concat([Buffer.from("<< /Length "+stream.length+" >>\nstream\n"),stream,Buffer.from("\nendstream")]),
  Buffer.concat([Buffer.from("<< /Type /XObject /Subtype /Image /Width 1100 /Height 800 /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode /Length "+image.length+" >>\nstream\n"),image,Buffer.from("\nendstream")]),
  Buffer.from("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 1100 800] /Resources << /XObject << /Im0 5 0 R >> >> /Contents 7 0 R >>"),
  Buffer.concat([Buffer.from("<< /Length "+stream.length+" >>\nstream\n"),stream,Buffer.from("\nendstream")])
 ];
 const blocks=[Buffer.from("%PDF-1.4\n%\\xE2\\xE3\\xCF\\xD3\n","binary")];
 const offsets=[0];let size=blocks[0].length;
 objects.forEach((obj,i)=>{
  offsets.push(size);
  const block=Buffer.concat([Buffer.from((i+1)+" 0 obj\n"),obj,Buffer.from("\nendobj\n")]);
  blocks.push(block);size+=block.length;
 });
 const xref=["xref","0 "+(objects.length+1),"0000000000 65535 f "];
 for(let i=1;i<offsets.length;i++)
  xref.push(String(offsets[i]).padStart(10,"0")+" 00000 n ");
 blocks.push(Buffer.from(xref.join("\n")+"\ntrailer\n<< /Size "+(objects.length+1)+" /Root 1 0 R >>\nstartxref\n"+size+"\n%%EOF\n"));
 return Buffer.concat(blocks);
}

async function main(){
 let requestCount=0;
 const review=require("../scripts/serve-review.cjs").createReviewServer({root,port:0});
 const server=review.server;
 server.on("request",(req,res)=>res.on("finish",()=>{if(res.statusCode===200)requestCount++;}));
 await review.listen();
 let browser;
 try{
  // Edge on Windows, WebKit on Linux, Chromium on Linux: all browser
  // engines use identical synthetic-only local PDF/OCR privacy gates.
  const channel=process.env.FURUSATO_BROWSER_CHANNEL;
  if(channel&&channel!=="msedge"&&channel!=="webkit")
    throw Error("UNAPPROVED_BROWSER_CHANNEL");
  browser=channel==="webkit"
    ?await webkit.launch({headless:true})
    :await chromium.launch(channel==="msedge"
      ?{headless:true,channel:"msedge"}:{headless:true});
  const page=await browser.newPage();
  const external=[];
  page.on("request",function(req){
   if(!req.url().startsWith("http://127.0.0.1:"))
    external.push(req.url().split("?")[0]);
  });
  const url="http://127.0.0.1:"+server.address().port+"/index.html";
  await page.goto(url,{waitUntil:"load",timeout:30000});
  // Real browser manual family route (fictional amounts only).
  const familyField=name=>page.locator('#calculator [name="'+name+'"]');
  await familyField("year").selectOption("2025");
  await familyField("municipality").selectOption("standard");
  await familyField("salaryGross").fill("6500000");
  await familyField("socialInsurance").fill("1340000");
  await familyField("hasSpouse").check();
  await familyField("hasDependents").check();
  await familyField("familySpouseAge").fill("40");
  await familyField("familySpouseIncome").fill("600000");
  await page.locator("#familyAdd").click();
  await page.locator('#familyRelatives [data-family="age"]').fill("20");
  await page.locator('#familyRelatives [data-family="income"]').fill("600000");
  await familyField("acknowledgedExclusions").check();
  await page.locator('#calculator button[type="submit"]').click();
  assert.equal(await page.locator("#result").getAttribute("class"),"result hold");
  await familyField("familyReviewed").check();
  await familyField("acknowledgedExclusions").check();
  await page.locator('#calculator button[type="submit"]').click();
  assert.equal(await page.locator("#result .amount").textContent(),"56,000円");
  await familyField("year").selectOption("2026");
  assert.equal(await familyField("familyReviewed").isChecked(),false);
  assert.equal(await page.locator("#result").isHidden(),true);
  await familyField("familyReviewed").check();
  await familyField("acknowledgedExclusions").check();
  await page.locator('#calculator button[type="submit"]').click();
  assert.equal(await page.locator("#result .amount").textContent(),"53,000円");
  // Reviewed premiums and household, same synthetic 2026 case.
  await familyField("hasLifeInsurance").check();
  await familyField("hasEarthquakeInsurance").check();
  await familyField("targetInsurance_generalNew").fill("120000");
  await familyField("targetInsurance_earthquake").fill("50000");
  await familyField("familyReviewed").check();
  await familyField("acknowledgedExclusions").check();
  await page.locator('#calculator button[type="submit"]').click();
  assert.equal(await page.locator("#result").getAttribute("class"),"result hold");
  await familyField("insuranceReviewed").check();
  await familyField("acknowledgedExclusions").check();
  await page.locator('#calculator button[type="submit"]').click();
  assert.equal(await page.locator("#result .amount").textContent(),"51,000円");
  assert.match(await page.locator("#result").textContent(),/特例：適用/);
  await familyField("targetInsurance_generalNew").fill("80000");
  assert.equal(await familyField("insuranceReviewed").isChecked(),false);
  assert.equal(await familyField("familyReviewed").isChecked(),false);
  assert.equal(await page.locator("#result").isHidden(),true);
  await familyField("targetInsurance_generalNew").fill("120000");
  await familyField("familyReviewed").check();
  await familyField("insuranceReviewed").check();
  await familyField("acknowledgedExclusions").check();
  await page.locator('#calculator button[type="submit"]').click();
  assert.equal(await page.locator("#result .amount").textContent(),"51,000円");

  // Regression: Japanese comparison labels must not collapse to a narrow strip.
  const resultViewport=page.viewportSize();
  await page.locator("#result details").first().evaluate(el=>{el.open=true;});
  for(const width of [320,375,390,700]){
   await page.setViewportSize({width,height:844});
   const g=await page.evaluate(()=>{
    const root=document.getElementById("result"),pairs=[...root.querySelectorAll("dl")].filter(dl=>dl.getClientRects().length>0);
    return {count:pairs.length,fit:root.scrollWidth<=root.clientWidth+1,
     stacked:pairs.every(dl=>[...dl.children].every(el=>el.getBoundingClientRect().width>=dl.clientWidth-2)),
     visible:pairs.every(dl=>[...dl.children].every(el=>el.scrollWidth<=el.clientWidth+1))};
   });
   assert.ok(g.count>0&&g.fit&&g.stacked&&g.visible,JSON.stringify({width,...g}));
  }
  await page.setViewportSize(resultViewport);
  console.log("PUBLIC_SINGLE_RESULT_MOBILE_STACKED_LAYOUT_PASS; hosted browser only");
  // Actual local PDF bytes, real canvas + PDF.js decode, no native print.
  await page.evaluate(()=>{
   Object.defineProperty(navigator,"canShare",{configurable:true,value:()=>true});
   Object.defineProperty(navigator,"share",{configurable:true,value:payload=>{
    window.__syntheticShareProof={count:payload.files.length,name:payload.files[0].name,type:payload.files[0].type};
    window.__syntheticPdfShareCalls=(window.__syntheticPdfShareCalls||0)+1;
    return new Promise((resolve,reject)=>{window.__rejectSyntheticPdf=()=>reject(new Error("synthetic share failure"));});
   }});
   window.__pdfPrintCalls=0;
   window.__pdfOriginalPrint=window.print;
   window.print=()=>window.__pdfPrintCalls++;
  });
  await page.locator("#result [data-direct-pdf]").click();
  await page.waitForFunction(()=>window.__syntheticPdfShareCalls===1);
  await page.locator("#result [data-direct-pdf]").click();
  assert.equal(await page.evaluate(()=>window.__syntheticPdfShareCalls),1,"pending share must not launch twice");
  await page.evaluate(()=>window.__rejectSyntheticPdf());
  await page.waitForFunction(()=>document.querySelector("#result [data-direct-pdf]")?.dataset.pdfDownloadFallback==="true");
  await page.evaluate(()=>{delete window.__rejectSyntheticPdf;delete window.__syntheticPdfShareCalls;});
  console.log("PUBLIC_PDF_PENDING_SHARE_DUPLICATE_GUARD_PASS; mocked native share");
  assert.deepEqual(await page.evaluate(()=>window.__syntheticShareProof),{count:1,name:"furusato_result.pdf",type:"application/pdf"});
  console.log("PUBLIC_PDF_SHARE_REJECTION_FALLBACK_PASS; mocked share only");
  const pdfDownloadEvent=page.waitForEvent("download");
  await page.locator("#result [data-direct-pdf]").click();
  const savedPdf=await pdfDownloadEvent;
  const pdfBytes=require("node:fs").readFileSync(await savedPdf.path());
  assert.equal(savedPdf.suggestedFilename(),"furusato_result.pdf");
  assert.equal(pdfBytes.subarray(0,8).toString(),"%PDF-1.4");
  const inspectSavedPdf=async bytes=>page.evaluate(async encoded=>{
   const lib=await import("./vendor/pdf.mjs");
   lib.GlobalWorkerOptions.workerSrc=new URL("./vendor/pdf.worker.mjs",location.href).href;
   const task=lib.getDocument({data:Uint8Array.from(atob(encoded),c=>c.charCodeAt(0))});
   try{
    const pdf=await task.promise,ink=[];
    if(pdf.numPages<1||pdf.numPages>32)throw Error("PDF_PAGE_COUNT");
    for(let i=1;i<=pdf.numPages;i++){
     const p=await pdf.getPage(i),viewport=p.getViewport({scale:.5});
     if(Math.abs(viewport.width-297.64)>1||Math.abs(viewport.height-420.945)>1)throw Error("PDF_NOT_A4");
     const canvas=document.createElement("canvas");canvas.width=Math.ceil(viewport.width);canvas.height=Math.ceil(viewport.height);
     try{
      const ctx=canvas.getContext("2d");
      await p.render({canvas,canvasContext:ctx,viewport}).promise;
      const data=ctx.getImageData(0,0,canvas.width,canvas.height).data;
      let dark=0;for(let n=0;n<data.length;n+=4)if(data[n]<200&&data[n+3]>0)dark++;
      ink.push(dark);
     }finally{canvas.width=0;canvas.height=0;p.cleanup();}
    }
    return {pages:pdf.numPages,ink};
   }finally{await task.destroy();}
  },bytes.toString("base64"));
  const proof=await inspectSavedPdf(pdfBytes);
  assert.ok(proof.pages>=1&&proof.ink.length===proof.pages&&proof.ink.every(n=>n>100),JSON.stringify(proof));
  assert.equal(await page.evaluate(()=>window.__pdfPrintCalls),0);
  await savedPdf.delete();
  await page.evaluate(()=>{window.print=window.__pdfOriginalPrint;delete window.__pdfOriginalPrint;delete navigator.canShare;delete navigator.share;delete window.__syntheticShareProof;});
  console.log("PUBLIC_LOCAL_PDF_REAL_DOWNLOAD_AND_RENDER_PASS; no native print; synthetic only");
  await page.locator('#familyRelatives [data-family="income"]').evaluate(el=>{el.value="850001";});
  await page.evaluate(()=>window.dispatchEvent(new Event("beforeprint")));
  assert.equal(await page.locator("#result").getAttribute("class"),"result hold");
  await page.locator('#calculator button[type="reset"]').click();
  assert.equal(await page.locator("#familyRelatives .family-relative").count(),0);
  assert.equal(await familyField("familyReviewed").isChecked(),false);

  // Positive real text-layer fixture: no OCR mock, no real taxpayer data.
  if(process.env.FURUSATO_POSITIVE_FIXTURES==="1"){
   const fixtures=path.resolve(__dirname,"../qa-fixtures");
   await familyField("year").selectOption("2026");
   await familyField("municipality").selectOption("standard");
   await page.locator("#slipFile").setInputFiles(path.join(fixtures,"06-positive-electronic.pdf"));
   await page.locator("#slipScan").click();
   await page.waitForFunction(()=>!document.getElementById("slipScan").disabled,null,{timeout:30000});
   assert.equal(await page.locator("#slipTransfer").isDisabled(),false);
   assert.equal(await familyField("salaryGross").inputValue(),"");
   const beforeConsent=await page.locator("#slipReview").textContent();
   assert.match(beforeConsent,/項目候補を抽出しました/);
   await page.locator("#slipTransfer").click();
   await page.locator("#slipTransfer").click();
   for(const key of ["salaryGross","salaryIncomeReference","deductionsReference","socialInsurance"])
     assert.equal(await familyField(key).inputValue(),"");
   assert.ok((await page.locator("#slipReview").textContent()).startsWith(beforeConsent));
   assert.equal(await page.locator("#slipConsentWarning").count(),1);
   assert.equal(await page.locator("#slipConfirm").isChecked(),false);
   await page.locator("#slipConfirm").check();
   await page.locator("#slipTransfer").click();
   assert.equal(await familyField("salaryGross").inputValue(),"7000000");
   await familyField("municipality").selectOption("standard");
   await familyField("acknowledgedExclusions").check();
   await page.locator('#calculator button[type="submit"]').click();
   assert.equal(await page.locator("#result .amount").textContent(),"109,000円");
   await page.locator("#batchPdf").setInputFiles(path.join(fixtures,"07-positive-mixed-batch.pdf"));
   await page.locator("#batchScan").click();
   await page.waitForFunction(()=>!document.getElementById("batchScan").disabled&&document.querySelectorAll("#batchRows tr").length===2,null,{timeout:30000});
   await page.locator("#batchCalculate").click();
   assert.deepEqual(await page.locator("#batchRows .batch-result").allTextContents(),["—","—"]);
   await page.locator('#batchRows select[data-field="municipality"]').first().selectOption("standard");
   await page.locator('#batchRows input[data-field="confirmed"]').first().check();
   await page.locator('#batchRows input[data-field="noExclusions"]').first().check();
   await page.locator("#batchCalculate").click();
   assert.deepEqual(await page.locator("#batchRows .batch-result").allTextContents(),["109,000円","—"]);
   const downloading=page.waitForEvent("download");
   await page.locator("#batchDownload").click();
   const download=await downloading;
   const csv=require("node:fs").readFileSync(await download.path(),"utf8");
   const lines=csv.trim().split(/\r?\n/).map(line=>line.split('","').map(value=>value.replace(/^"|"$/g,"")));
   assert.equal(lines.length,3);assert.equal(lines[1][11],"109000");
   assert.equal(lines[2][11],"");assert.equal(lines[2][12],"HOLD");
   await download.delete();
   // Mock only the OS share handoff; check real CSV file contents and no navigation.
   const shareUrl=page.url();
   await page.evaluate(()=>{
    Object.defineProperty(navigator,"canShare",{configurable:true,value:()=>true});
    Object.defineProperty(navigator,"share",{configurable:true,value:async payload=>{
     const file=payload.files[0];
     window.__csvShareProof={count:payload.files.length,name:file.name,type:file.type,text:await file.text()};
    }});
   });
   await page.locator("#batchShareCsv").click();
   await page.waitForFunction(()=>document.getElementById("batchShareHelp").textContent.includes("共有操作が終了"));
   const shareProof=await page.evaluate(()=>window.__csvShareProof);
   assert.deepEqual({count:shareProof.count,name:shareProof.name,type:shareProof.type},{count:1,name:"furusato_batch_review.csv",type:"text/csv"});
   assert.equal(shareProof.text.replace(/^\ufeff/,""),csv.replace(/^\ufeff/,""));
   assert.equal(page.url(),shareUrl);
   assert.deepEqual(await page.locator("#batchRows .batch-result").allTextContents(),["109,000円","—"]);
   await page.evaluate(()=>{Object.defineProperty(navigator,"share",{configurable:true,value:()=>Promise.reject(new DOMException("synthetic cancel","AbortError"))});});
   await page.locator("#batchShareCsv").click();
   await page.waitForFunction(()=>document.getElementById("batchShareHelp").textContent.includes("中止"));
   await page.evaluate(()=>{Object.defineProperty(navigator,"share",{configurable:true,value:()=>Promise.reject(new Error("synthetic reject"))});});
   await page.locator("#batchShareCsv").click();
   await page.waitForFunction(()=>document.getElementById("batchShareHelp").textContent.includes("開けません"));
   assert.equal(await page.locator("#batchDownload").isEnabled(),true);
   await page.evaluate(()=>{delete navigator.share;delete navigator.canShare;delete window.__csvShareProof;});
   console.log("PUBLIC_CSV_NATIVE_SHARE_HANDOFF_AND_CANCEL_FALLBACK_PASS; OS share mocked; synthetic only");
   // The batch PDF uses the same fail-closed output predicates as CSV.
   await page.evaluate(()=>{Object.defineProperty(navigator,"canShare",{configurable:true,value:()=>false});});
   // Capture only synthetic report canvas text immediately before it is rasterized.
   await page.evaluate(()=>{
    const proto=CanvasRenderingContext2D.prototype;
    window.__reportDrawOriginal=proto.fillText;window.__reportDraw=[];
    proto.fillText=function(text,...args){
     if(this.canvas.width===1000&&this.canvas.height===1414)window.__reportDraw.push(String(text));
     return window.__reportDrawOriginal.call(this,text,...args);
    };
   });
   const batchPdfEvent=page.waitForEvent("download");
   try{await page.locator("#batchDirectPdf").click();}
   finally{await page.evaluate(()=>{CanvasRenderingContext2D.prototype.fillText=window.__reportDrawOriginal;delete window.__reportDrawOriginal;});}
   const reportLines=await page.evaluate(()=>{const lines=window.__reportDraw;delete window.__reportDraw;return lines;});
   const holdLine=reportLines.findIndex(l=>/PDFページ 2.*HOLD/.test(l));
   assert.ok(holdLine>=0,"held row must be printed explicitly");
   assert.ok(reportLines.slice(0,holdLine).some(l=>l.includes("寄附上限額の概算：109,000円")),"verified first row must carry the correct amount");
   assert.ok(!reportLines.slice(holdLine+1).some(l=>/寄附上限額の概算：/.test(l)),"held row must have no numeric ceiling");
   const batchPdf=await batchPdfEvent;
   assert.equal(batchPdf.suggestedFilename(),"furusato_batch_result.pdf");
   const batchBytes=require("node:fs").readFileSync(await batchPdf.path());
   assert.equal(batchBytes.subarray(0,8).toString(),"%PDF-1.4");
   const batchProof=await inspectSavedPdf(batchBytes);
   assert.ok(batchProof.ink.length===batchProof.pages&&batchProof.ink.every(n=>n>100),JSON.stringify(batchProof));
   await batchPdf.delete();
   console.log("PUBLIC_BATCH_DIRECT_PDF_ACCEPTED_AND_HOLD_RENDER_PASS; synthetic only");
   await page.evaluate(()=>{
    Object.defineProperty(navigator,"canShare",{configurable:true,value:()=>true});
    Object.defineProperty(navigator,"share",{configurable:true,value:()=>new Promise((resolve,reject)=>{
     window.__latePdfReject=()=>reject(new Error("synthetic delayed share failure"));
    })});
   });
   await page.locator("#batchDirectPdf").click();
   await page.waitForFunction(()=>typeof window.__latePdfReject==="function");
   const confirmed=page.locator('#batchRows input[data-field="confirmed"]').first();
   await confirmed.uncheck();
   assert.equal(await page.locator("#batchDirectPdf").isDisabled(),true);
   assert.equal(await page.locator("#batchPrintHelp").isHidden(),true);
   await page.evaluate(async()=>{window.__latePdfReject();await Promise.resolve();await Promise.resolve();delete window.__latePdfReject;});
   assert.equal(await page.locator("#batchPrintHelp").textContent(),"");
   assert.equal(await page.locator("#batchDirectPdf").getAttribute("data-pdf-download-fallback"),null);
   await page.evaluate(()=>{delete navigator.share;delete navigator.canShare;});
   await confirmed.check();
   await page.locator('#batchRows input[data-field="noExclusions"]').first().check();
   await page.locator("#batchCalculate").click();
   assert.deepEqual(await page.locator("#batchRows .batch-result").allTextContents(),["109,000円","—"]);
   console.log("PUBLIC_BATCH_PENDING_PDF_SHARE_INVALIDATION_PASS; OS share mocked");
   // Actual browser history after actual CSV download; not iOS OS preview.
   await page.goto(url+"?qa=after-csv",{waitUntil:"load",timeout:30000});
   await page.goBack({waitUntil:"load",timeout:30000});
   await page.waitForFunction(()=>location.search===""&&document.getElementById("batchRows").children.length===0&&document.getElementById("result").hidden,null,{timeout:15000});
   assert.equal(await familyField("salaryGross").inputValue(),"");
   assert.equal(await page.locator("#batchDownload").isDisabled(),true);
   assert.equal(await page.locator("#batchPdf").evaluate(el=>el.files.length),0);
   console.log("PUBLIC_ACTUAL_DOWNLOAD_THEN_HISTORY_BACK_CLEARED_PASS; hosted browser only");
   await page.locator("#batchClear").click();
   await page.locator('#calculator button[type="reset"]').click();
   console.log("PUBLIC_POSITIVE_REAL_PDF_AND_MIXED_CSV_PASS; synthetic only");
  }

  // Separate, non-artifact native PDF integration test. Real PDF.js,
  // real browser UI, no mocked review objects and no private input.
  if(process.env.FURUSATO_TWO_UP_FIXTURE){
   await familyField("year").selectOption("2026");
   await page.locator("#batchPdf").setInputFiles(process.env.FURUSATO_TWO_UP_FIXTURE);
   await page.locator("#batchScan").click();
   await page.waitForFunction(()=>!document.getElementById("batchScan").disabled,null,{timeout:30000});
   const rows=page.locator("#batchRows tr");
   assert.equal(await rows.count(),5);
   assert.deepEqual(await rows.locator("td:first-child").allTextContents(),["1（左）","1（右）","2（左）","2（右）","3"]);
   const field=(i,k)=>rows.nth(i).locator('[data-field="'+k+'"]');
   assert.equal(await field(0,"salaryGross").inputValue(),"7000000");
   assert.equal(await field(0,"label").inputValue(),"架空一郎");
   assert.equal(await field(1,"confirmed").isDisabled(),true);
   assert.equal(await field(2,"salaryGross").inputValue(),"7000000");
   assert.equal(await field(3,"salaryGross").inputValue(),"5000000");
   assert.equal(await field(3,"socialInsurance").inputValue(),"");
   assert.equal(await rows.nth(3).locator("[data-confirm-social-zero]").count(),1);
   assert.equal(await field(4,"salaryGross").inputValue(),"7000000");
   await page.locator("#batchCalculate").click();
   assert.deepEqual(await rows.locator(".batch-result").allTextContents(),["—","—","—","—","—"]);
   await field(0,"municipality").selectOption("standard");
   await field(0,"confirmed").check();
   await field(0,"noExclusions").check();
   await page.locator("#batchCalculate").click();
   assert.deepEqual(await rows.locator(".batch-result").allTextContents(),["109,000円","—","—","—","—"]);
   await field(0,"salaryGross").fill("7000001");
   assert.equal(await rows.nth(0).locator(".batch-result").textContent(),"—");
   await page.locator("#batchClear").click();
   assert.equal(await rows.count(),0);
   assert.equal(external.length,0);
   console.log("PUBLIC_NATIVE_TWO_UP_REAL_PDF_BROWSER_MIXED_HOLD_PASS; synthetic only; no deploy");
  }

  const status=await page.evaluate(async function(){
   if(typeof Tesseract==="undefined"||!Tesseract.createWorker)
    throw Error("TESSERACT_NOT_LOADED");
   const lib=await import("./vendor/pdf.mjs");
   if(typeof lib.getDocument!=="function")throw Error("PDF_RUNTIME_NOT_LOADED");
   const worker=await Tesseract.createWorker("jpn",Tesseract.OEM.LSTM_ONLY,{
     workerPath:new URL("./vendor/tesseract/worker.min.js",location.href).href,
     corePath:new URL("./vendor/tesseract/core",location.href).href,
     langPath:new URL("./vendor/tesseract/lang",location.href).href,
     workerBlobURL:false,cacheMethod:"none"
   });
   try{
    const canvas=document.createElement("canvas");
    canvas.width=1400;canvas.height=800;
    const ctx=canvas.getContext("2d");
    ctx.fillStyle="white";ctx.fillRect(0,0,1400,800);
    ctx.fillStyle="black";ctx.font="48px sans-serif";
    ctx.fillText("令和8年分　給与所得の源泉徴収票",60,120);
    ctx.fillText("支払金額　7,000,000円",60,220);
    const outcome=await worker.recognize(canvas,{}, {text:true,blocks:true});
    canvas.width=0;canvas.height=0;
    if(!window.FurusatoPerspective||
       typeof window.FurusatoPerspective.tryRectify!=="function")
      throw Error("PERSPECTIVE_MODULE_NOT_LOADED");
    // A real Chromium Canvas path, but still a purely SYNTHETIC dark-background
    // photo. No tax information or private documents are used.
    const photo=document.createElement("canvas");
    photo.width=1200;photo.height=900;
    const pctx=photo.getContext("2d");
    pctx.fillStyle="#181818";pctx.fillRect(0,0,1200,900);
    pctx.beginPath();
    pctx.moveTo(180,80);pctx.lineTo(1080,120);
    pctx.lineTo(1000,850);pctx.lineTo(220,800);
    pctx.closePath();
    pctx.fillStyle="#f7f7f7";pctx.fill();
    // Real browser canvas rotation path (synthetic ruled page only).
    const ruled=document.createElement("canvas");ruled.width=1200;ruled.height=840;
    const rc=ruled.getContext("2d");rc.fillStyle="#fff";rc.fillRect(0,0,1200,840);
    rc.translate(600,420);rc.rotate(3.2*Math.PI/180);rc.strokeStyle="#181818";rc.lineWidth=5;
    for(const y of [-270,-150,-30,90,210]){rc.beginPath();rc.moveTo(-500,y);rc.lineTo(500,y);rc.stroke();}
    const corrected=window.FurusatoPerspective.tryDeskew(ruled);
    const deskew={status:corrected.status,degrees:corrected.degrees,width:corrected.canvas?.width||0,height:corrected.canvas?.height||0,autoApproved:corrected.autoApproved};
    if(corrected.canvas){corrected.canvas.width=0;corrected.canvas.height=0;}
    ruled.width=0;ruled.height=0;
    const rectified=window.FurusatoPerspective.tryRectify(photo);
    pctx.fillStyle="#181818";pctx.fillRect(0,0,1200,900);
    pctx.fillStyle="#f7f7f7";pctx.fillRect(65,80,545,740);pctx.fillRect(690,160,420,580);
    const ambiguous=window.FurusatoPerspective.tryRectify(photo);
    const ambiguity={status:ambiguous.status,canvas:!!ambiguous.canvas,autoApproved:ambiguous.autoApproved};
    if(ambiguous.canvas){ambiguous.canvas.width=0;ambiguous.canvas.height=0;}
    photo.width=0;photo.height=0;
    const geometry={status:rectified.status,
      width:rectified.canvas?.width||0,height:rectified.canvas?.height||0};
    if(rectified.canvas){
      rectified.canvas.width=0;rectified.canvas.height=0;
    }
    return {textType:typeof outcome?.data?.text,
      confidence:outcome?.data?.confidence,blocksReturned:Array.isArray(outcome?.data?.blocks),geometry,ambiguity,deskew};
   }finally{await worker.terminate();}
  },{timeout:180000});
  assert.equal(status.textType,"string");
  assert.ok(Number.isFinite(status.confidence));
  assert.equal(status.blocksReturned,true,"OCR word position output is unavailable");
  assert.equal(status.geometry.status,"APPLIED");
  assert.equal(status.deskew.status,"APPLIED");
  assert.ok(Math.abs(status.deskew.degrees-3.2)<=.10001);
  assert.ok(status.deskew.width>=1200&&status.deskew.height>=840);
  assert.equal(status.deskew.autoApproved,false);
  assert.deepEqual(status.ambiguity,{status:"AMBIGUOUS_PAGE",canvas:false,autoApproved:false});
  assert.ok(status.geometry.width>=750&&status.geometry.height>=400);
  assert.ok(status.geometry.width*status.geometry.height<=3200000);

  // PDF.js must see an actual single-page image-only PDF, report no text,
  // rasterize it locally and call two-pass OCR. The fake OCR result below
  // proves routing and review gates, NOT real Japanese text accuracy.
  const sample=imageOnlyPdf();
  const pdfSnapshot=await page.evaluate(async raw=>{
   const pdfjs=await import("./vendor/pdf.mjs");
   pdfjs.GlobalWorkerOptions.workerSrc="./vendor/pdf.worker.mjs";
   const instance=await pdfjs.getDocument({data:new Uint8Array(raw)}).promise;
   try{
    const one=await instance.getPage(1);
    const layer=await one.getTextContent();
    return {pages:instance.numPages,count:layer.items.length};
   }finally{if(typeof instance.destroy==="function")await instance.destroy();}
  },Array.from(sample));
  assert.deepEqual(pdfSnapshot,{pages:1,count:0});

  // A synthetic-only direct PDF.js rendering probe. Show the exception
  // name/message for THIS GENERATED PDF only, never for a real upload.
  const renderProbe=await page.evaluate(async raw=>{
   const pdfjs=await import("./vendor/pdf.mjs");
   pdfjs.GlobalWorkerOptions.workerSrc="./vendor/pdf.worker.mjs";
   const task=pdfjs.getDocument({data:new Uint8Array(raw),
    disableAutoFetch:true,disableStream:true,
    isEvalSupported:false,useSystemFonts:false,stopAtErrors:true});
   const document=await task.promise;
   try{
    const page=await document.getPage(1);
    const viewport=page.getViewport({scale:1});
    const scale=Math.min(3,2600/Math.max(viewport.width,viewport.height));
    const view=page.getViewport({scale});
    const canvas=window.document.createElement("canvas");
    canvas.width=Math.ceil(view.width);canvas.height=Math.ceil(view.height);
    try{
     await page.render({canvas,canvasContext:canvas.getContext("2d"),viewport:view}).promise;
     return {status:"OK",width:canvas.width,height:canvas.height};
    }catch(err){
     return {status:"FAIL",name:String(err?.name||""),message:String(err?.message||"").slice(0,250)};
    }finally{canvas.width=0;canvas.height=0;}
   }finally{if(typeof task.destroy==="function")await task.destroy();}
  },Array.from(sample));
  assert.equal(renderProbe.status,"OK",JSON.stringify(renderProbe));
  const fixture=[
   "令和8年分 給与所得の源泉徴収票",
   "支払金額 7,000,000円",
   "給与所得控除後の金額 5,200,000円",
   "所得控除の額の合計額 1,670,000円",
   "社会保険料等の金額 1,000,000円"
  ].join("\n");
  // Observe actual PDF.js resource order on the same generated PDF.
  await page.evaluate(async raw=>{
   const pdfjs=await import("./vendor/pdf.mjs");
   const task=pdfjs.getDocument({data:new Uint8Array(raw)});
   const doc=await task.promise,one=await doc.getPage(1);
   const tp=Object.getPrototypeOf(task),pp=Object.getPrototypeOf(one);
   await task.destroy();
   const destroy=tp.destroy,cleanup=pp.cleanup;
   window.__pdfReleaseProbe={tp,pp,destroy,cleanup,events:[]};
   tp.destroy=async function(){
    const value=await destroy.apply(this,arguments);
    window.__pdfReleaseProbe.events.push("destroyed");
    return value;
   };
   pp.cleanup=function(){
    const value=cleanup.apply(this,arguments);
    window.__pdfReleaseProbe.events.push("cleanup");
    return value;
   };
  },Array.from(sample));
  await page.evaluate(ocrText=>{
   window.__syntheticPdfOcrCalls=0;
   Tesseract.createWorker=async()=>{
    window.__pdfReleaseProbe?.events.push("ocr-start");
    return {
    recognize:async()=>{
     window.__syntheticPdfOcrCalls++;
     // Deliberately low page-wide confidence: identity/address text
     // is outside the five tax-relevant OCR quality targets.
     return {data:{text:ocrText,confidence:0}};
    },
    terminate:async()=>{}
   };};
  },fixture);
  await page.locator("#slipFile").setInputFiles({
   name:"synthetic-image-only.pdf",mimeType:"application/pdf",buffer:sample
  });
  await page.locator("#slipScan").click();
  try{
    await page.waitForFunction(()=>
      document.getElementById("slipScan").disabled===false &&
      (document.getElementById("slipReview").textContent.includes("候補") ||
       document.getElementById("slipReview").textContent.includes("保留")),
      null,{timeout:30000});
  }catch(_){
    // These strings come exclusively from generated synthetic PDFs and
    // generic UI messages, never from real documents or uploaded data.
    const state=await page.evaluate(()=>({
      disabled:document.getElementById("slipScan").disabled,
      reason:document.getElementById("slipReview").textContent.slice(0,220),
      ocrCalls:window.__syntheticPdfOcrCalls
    }));
    throw Error("SYNTHETIC_IMAGE_ONLY_PDF_ROUTE_FAILED:"+JSON.stringify(state));
  }
  const route=await page.evaluate(()=>({
   calls:window.__syntheticPdfOcrCalls,
   transferable:!document.getElementById("slipTransfer").disabled,
   before:document.querySelector('[name="salaryGross"]').value
  }));
  const releaseEvents=await page.evaluate(()=>{
   const p=window.__pdfReleaseProbe;
   p.tp.destroy=p.destroy;p.pp.cleanup=p.cleanup;
   delete window.__pdfReleaseProbe;
   return p.events;
  });
  assert.ok(releaseEvents.includes("cleanup"),"rendered page cleanup must occur");
  assert.equal(releaseEvents.filter(e=>e==="destroyed").length,1,"single PDF worker destroyed exactly once");
  assert.ok(releaseEvents.indexOf("cleanup")<releaseEvents.indexOf("ocr-start"));
  assert.ok(releaseEvents.indexOf("destroyed")<releaseEvents.indexOf("ocr-start"),"single PDF worker must finish teardown before OCR");
  assert.equal(route.calls,2,"image-only PDF must take the two-pass OCR path");
  assert.equal(route.transferable,true,"mocked matching OCR still requires manual confirmation");
  assert.equal(route.before,"");
  await page.locator("#slipTransfer").click();
  assert.equal(await page.locator('[name="salaryGross"]').inputValue(),"");
  await page.locator("#slipConfirm").check();
  await page.locator("#slipTransfer").click();
  assert.equal(await page.locator('[name="salaryGross"]').inputValue(),"7000000");
  // Real browser / actual PDF.js two-page image-only document acceptance:
  // independent person-by-page processing, no automatic estimates, per-row
  // review and supported-condition checks, HOLD for an unverified row.
  await page.locator("#batchPdf").setInputFiles({
   name:"fictional-two-page-slips.pdf",
   mimeType:"application/pdf",buffer:twoPageImagePdf()
  });
  const beforeBatchCalls=await page.evaluate(()=>window.__syntheticPdfOcrCalls);
  await page.locator("#batchScan").click();
  try{
   await page.waitForFunction(()=>
    document.getElementById("batchScan").disabled===false &&
    document.querySelectorAll("#batchRows tr").length===2,
    null,{timeout:30000});
  }catch(_){
   const probe=await page.evaluate(()=>({
    scanDisabled:document.getElementById("batchScan").disabled,
    status:document.getElementById("batchStatus").textContent.slice(0,160),
    rowCount:document.querySelectorAll("#batchRows tr").length,
    reader:!!window.FurusatoBatchPdf,
    core:!!window.FurusatoBatchCore
   }));
   throw Error("SYNTHETIC_BATCH_TWO_PAGE_TEST_FAILED:"+JSON.stringify(probe));
  }
  assert.equal(await page.evaluate(()=>window.__syntheticPdfOcrCalls),
   beforeBatchCalls+4,"two scan pages require four exact tax-field OCR reads");
  assert.equal(await page.locator("#batchRows tr").count(),2);
  assert.equal(await page.locator("#batchDownload").isDisabled(),true);
  await page.locator("#batchCalculate").click();
  assert.equal(await page.locator("#batchRows .batch-result").first().textContent(),"—",
   "bulk estimate must not calculate without manual source verification");
  const municipality=page.locator('#batchRows select[data-field="municipality"]').first();
  await municipality.focus();
  await municipality.selectOption("standard");
  assert.equal(await page.evaluate(()=>document.activeElement?.dataset.field),"municipality");
  const editedSalary=page.locator('#batchRows input[data-field="salaryGross"]').first();
  const salaryValue=await editedSalary.inputValue();
  await editedSalary.fill(String(Number(salaryValue)+1000));
  await editedSalary.press("Tab");
  assert.equal(await page.evaluate(()=>document.activeElement?.dataset.field),"salaryIncomeReference");
  await editedSalary.fill(salaryValue);
  await page.locator('#batchRows [data-confirm-basic="0"]').click();
  assert.equal(await page.locator('#batchRows input[data-field="confirmed"]').first().isChecked(),true);
  assert.equal(await page.locator('#batchRows input[data-field="noExclusions"]').first().isChecked(),true);
  await page.locator("#batchCalculate").click();
  const results=await page.locator("#batchRows .batch-result").allTextContents();
  assert.deepEqual(results,["109,000円","—"],
   "unverified second taxpayer must stay HOLD, never inherit first consent");
  await page.locator('#batchRows select[data-field="municipality"]').nth(1).selectOption("designated");
  await page.locator('#batchRows input[data-field="confirmed"]').nth(1).check();
  await page.locator('#batchRows input[data-field="noExclusions"]').nth(1).check();
  await page.locator("#batchCalculate").click();
  assert.deepEqual(await page.locator("#batchRows .batch-result").allTextContents(),
    ["109,000円","109,000円"],
    "each independently confirmed taxpayer must get a separate result");
  const firstRow=page.locator("#batchRows tr").first();
  const secondRow=page.locator("#batchRows tr").nth(1);
  // Real browser responsive viewport checks (not physical mobile devices).
  const desktopViewport=page.viewportSize();
  for(const width of [360,390,700]){
   await page.setViewportSize({width,height:844});
   const geometry=await page.evaluate(()=>{
    const table=document.getElementById("batchTable"),viewport=table.closest(".batch-viewport");
    const rows=[...table.tBodies[0].rows];
    const box=table.getBoundingClientRect();
    return {mode:getComputedStyle(table).display,tableWidth:box.width,
     viewportWidth:viewport.clientWidth,viewportScroll:viewport.scrollWidth,
     rowCount:rows.length,
     labels:rows.every(row=>[...row.cells].every(cell=>!!cell.dataset.columnLabel&&!!cell.getAttribute("headers"))),
     cellsFit:rows.every(row=>[...row.cells].filter(cell=>getComputedStyle(cell).display!=="none").every(cell=>cell.getBoundingClientRect().width<=row.getBoundingClientRect().width)),
     oneInputPerRecipient:rows.every(row=>row.querySelectorAll('[data-field="trialInput"]').length===1),
     blankOptionalHidden:rows.every(row=>getComputedStyle(row.querySelector(".batch-high-result")).display==="none"),
     resultVisible:rows.every(row=>getComputedStyle(row.querySelector(".batch-result")).display!=="none")};
   });
   assert.equal(geometry.mode,"block");
   assert.ok(geometry.tableWidth<=geometry.viewportWidth+1,JSON.stringify(geometry));
   assert.ok(geometry.viewportScroll<=geometry.viewportWidth+1,JSON.stringify(geometry));
   assert.equal(geometry.rowCount,2);
   assert.ok(geometry.labels&&geometry.cellsFit&&geometry.oneInputPerRecipient&&geometry.blankOptionalHidden&&geometry.resultVisible,JSON.stringify(geometry));
  }
  // Portrait -> landscape -> portrait on the same loaded synthetic rows.
  // This exercises responsive browser CSS, not native device rotation.
  for(const viewport of [{width:844,height:390},{width:390,height:844}]){
   await page.setViewportSize(viewport);
   assert.deepEqual(await page.locator("#batchRows .batch-result").allTextContents(),["109,000円","109,000円"]);
   assert.equal(await firstRow.locator('[data-field="confirmed"]').isChecked(),true);
   assert.equal(await secondRow.locator('[data-field="confirmed"]').isChecked(),true);
   for(const id of ["batchCalculate","batchDownload","batchPrint","batchClear"]){
    const button=page.locator("#"+id);
    assert.equal(await button.isVisible(),true);
    await button.scrollIntoViewIfNeeded();
    assert.equal(await button.evaluate(el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0&&r.left>=-1&&r.right<=innerWidth+1;}),true,id);
   }
  }
  console.log("PUBLIC_BATCH_ROTATION_VIEWPORT_SYNTHETIC_PASS; native orientation and OS print/save not tested");
  await firstRow.locator('[data-field="trialInput"]').fill("120000");
  assert.equal(await firstRow.locator(".batch-result").textContent(),"—");
  assert.equal(await firstRow.locator('[data-field="confirmed"]').isChecked(),true);
  assert.equal(await secondRow.locator(".batch-result").textContent(),"109,000円");
  assert.equal(await page.locator("#batchDownload").isDisabled(),true);
  await page.setViewportSize(desktopViewport);
  assert.equal(await page.locator("#batchTable").evaluate(el=>getComputedStyle(el).display),"table");
  assert.equal(await firstRow.locator('[data-field="trialInput"]').inputValue(),"120000");
  await page.locator("#batchCalculate").click();
  console.log("PUBLIC_BATCH_RESPONSIVE_VIEWPORT_SYNTHETIC_PASS; 360/390/700 CSS pixels; physical devices not tested");
  assert.deepEqual(await firstRow.locator(".batch-comparison").allTextContents(),
    ["109,000円","109,000円","120,000円","9,104円","7,104円"]);
  assert.equal(await firstRow.locator(".batch-trial-status").textContent(),"確定申告参考");
  await firstRow.locator('[data-field="trialInput"]').evaluate(el=>{el.value="3000";});
  await page.evaluate(()=>window.dispatchEvent(new Event("beforeprint")));
  assert.equal(await firstRow.locator(".batch-trial-status").textContent(),"HOLD");
  assert.equal(await page.locator("#batchDownload").isDisabled(),true);
  await page.locator("#batchCalculate").click();
  assert.deepEqual(await firstRow.locator(".batch-comparison").allTextContents(),
    ["109,000円","109,000円","3,000円","1,896円","0円"]);
  // Explicit family review of a synthetic no-family slip, then reject a
  // contradictory target-year family and leave the other taxpayer intact.
  await firstRow.locator(".batch-family-editor:not(.batch-insurance-editor):not(.batch-other-editor) summary").click();
  await firstRow.locator('[data-field="familySourceText"]').fill("なし");
  await firstRow.locator('[data-field="familyTargetText"]').fill("なし");
  await firstRow.locator('[data-field="confirmed"]').check();
  await firstRow.locator('[data-field="noExclusions"]').check();
  await firstRow.locator('[data-field="familyReviewed"]').check();
  await page.locator("#batchCalculate").click();
  assert.equal(await firstRow.locator(".batch-result").textContent(),"109,000円");
  assert.deepEqual(await firstRow.locator(".batch-family-result").allTextContents(),["1,670,000円","0円","0円"]);
  await firstRow.locator('[data-field="familyTargetText"]').fill("S,40,0");
  assert.equal(await firstRow.locator(".batch-result").textContent(),"—");
  assert.equal(await firstRow.locator('[data-field="familyReviewed"]').isChecked(),false);
  assert.equal(await secondRow.locator(".batch-result").textContent(),"109,000円");
  await firstRow.locator('[data-field="confirmed"]').check();
  await firstRow.locator('[data-field="noExclusions"]').check();
  await firstRow.locator('[data-field="familyReviewed"]').check();
  await page.locator("#batchCalculate").click();
  assert.equal(await firstRow.locator(".batch-result").textContent(),"—");
  assert.equal(await secondRow.locator(".batch-result").textContent(),"109,000円");
  // Same-year synthetic no-insurance source: reviewed zeros must retain
  // the existing reference, while conflicting original premiums HOLD.
  await firstRow.locator('[data-field="familyTargetText"]').fill("なし");
  await firstRow.locator(".batch-insurance-editor summary").click();
  await firstRow.locator('[data-field="sourceInsurance_generalNew"]').fill("0");
  await firstRow.locator('[data-field="targetInsurance_generalNew"]').fill("0");
  await firstRow.locator('[data-field="confirmed"]').check();
  await firstRow.locator('[data-field="noExclusions"]').check();
  await firstRow.locator('[data-field="familyReviewed"]').check();
  await firstRow.locator('[data-field="insuranceReviewed"]').check();
  await page.locator("#batchCalculate").click();
  assert.equal(await firstRow.locator(".batch-result").textContent(),"109,000円");
  assert.deepEqual(await firstRow.locator(".batch-insurance-result").allTextContents(),["0円","0円","0円","0円","0円","対象外"]);
  await firstRow.locator('[data-field="sourceInsurance_generalNew"]').fill("120000");
  assert.equal(await firstRow.locator(".batch-result").textContent(),"—");
  assert.equal(await firstRow.locator('[data-field="insuranceReviewed"]').isChecked(),false);
  assert.equal(await secondRow.locator(".batch-result").textContent(),"109,000円");
  await firstRow.locator('[data-field="confirmed"]').check();
  await firstRow.locator('[data-field="noExclusions"]').check();
  await firstRow.locator('[data-field="familyReviewed"]').check();
  await firstRow.locator('[data-field="insuranceReviewed"]').check();
  await page.locator("#batchCalculate").click();
  assert.equal(await firstRow.locator(".batch-result").textContent(),"—");
  assert.equal(await secondRow.locator(".batch-result").textContent(),"109,000円");
  assert.equal(await page.locator("#batchDownload").isEnabled(),true);
  await page.locator("#batchClear").click();
  assert.equal(await page.locator("#batchRows tr").count(),0);
  assert.equal(await page.locator("#batchDownload").isDisabled(),true);
  assert.equal(await page.locator("#batchScan").isDisabled(),false);
  assert.equal(await page.evaluate(()=>window.FurusatoBatchPdf.isSingleBusy()),false);

  // Repeated PDF scans must finish both OCR passes and release the PDF.js
  // document before the next scan is enabled. This exercises the real
  // browser's worker lifecycle, but measures no memory-retention proof.
  for(let attempt=0;attempt<3;attempt++){
   await page.locator("#slipFile").setInputFiles({
    name:"synthetic-repeat-"+attempt+".pdf",
    mimeType:"application/pdf",buffer:sample
   });
   const previousCalls=await page.evaluate(()=>window.__syntheticPdfOcrCalls);
   await page.locator("#slipScan").click();
   await page.waitForFunction(()=>document.getElementById("slipScan").disabled===false &&
      document.getElementById("slipReview").textContent.includes("候補"),
    null,{timeout:30000});
   assert.equal(await page.evaluate(()=>window.__syntheticPdfOcrCalls),previousCalls+2,
     "every synthetic repeat must perform exactly two recognition passes");
   assert.equal(await page.locator("#slipTransfer").isEnabled(),true);
   assert.equal(await page.locator('[name="salaryGross"]').inputValue(),"",
     "new PDF scan must invalidate previously transferred OCR salary");
  }
  // A File API read may finish AFTER the picker has been cancelled.
  // The stale byte buffer must be discarded before PDF.js starts loading.
  await page.evaluate(()=>{
   const original=File.prototype.arrayBuffer;
   window.__pdfBytesProbe={original};
   window.__pdfBytesStarted=false;
   window.__releasePdfBytes=null;
   File.prototype.arrayBuffer=function(){
    if(this.name!=="synthetic-delayed-pdf-bytes.pdf")
     return original.call(this);
    window.__pdfBytesStarted=true;
    const source=this;
    return new Promise((resolve,reject)=>{
     window.__releasePdfBytes=()=>original.call(source).then(resolve,reject);
    });
   };
  });
  try{
   const beforeBytesOcr=await page.evaluate(()=>window.__syntheticPdfOcrCalls);
   await page.locator("#slipFile").setInputFiles({
    name:"synthetic-delayed-pdf-bytes.pdf",
    mimeType:"application/pdf",buffer:sample
   });
   await page.locator("#slipScan").click();
   await page.waitForFunction(()=>window.__pdfBytesStarted,
     null,{timeout:30000});
   await page.locator("#slipFile").setInputFiles({
    name:"synthetic-after-bytes-swap.pdf",
    mimeType:"application/pdf",buffer:sample
   });
   await page.evaluate(()=>window.__releasePdfBytes());
   await page.waitForFunction(()=>
    document.getElementById("slipScan").disabled===false,
    null,{timeout:30000});
   assert.equal(await page.locator("#slipTransfer").isEnabled(),false);
   assert.equal(await page.evaluate(()=>window.__syntheticPdfOcrCalls),
    beforeBytesOcr,"cancelled raw PDF bytes must never start a recognition");
   assert.equal(await page.evaluate(()=>
    document.getElementById("calculator").dataset.ocrReviewPending),"true");
  }finally{
   await page.evaluate(()=>{
    File.prototype.arrayBuffer=window.__pdfBytesProbe.original;
    delete window.__pdfBytesProbe;
   });
  }

  // Distinct from OCR cancellation: interrupt an in-progress PDF text
  // extraction. The PDF.js loading-task worker must be destroyed BEFORE
  // the blocked text-extraction Promise is manually released.
  await page.evaluate(async raw=>{
   const pdfjs=await import("./vendor/pdf.mjs");
   const probe=pdfjs.getDocument({data:new Uint8Array(raw)});
   const document=await probe.promise;
   const one=await document.getPage(1);
   const taskPrototype=Object.getPrototypeOf(probe);
   const pagePrototype=Object.getPrototypeOf(one);
   await probe.destroy();
   const originalDestroy=taskPrototype.destroy;
   const originalText=pagePrototype.streamTextContent;
   window.__pdfCancellationProbe={
    taskPrototype,pagePrototype,originalDestroy,originalText
   };
   window.__pdfCancelLoads=0;
   window.__pdfTextPending=false;
   window.__pdfTextCancelled=0;
   taskPrototype.destroy=function(){
    window.__pdfCancelLoads++;
    return originalDestroy.apply(this,arguments);
   };
   pagePrototype.streamTextContent=function(){
    window.__pdfTextPending=true;
    // The reader stays pending until the production cancel path closes it.
    return new ReadableStream({
     cancel(){window.__pdfTextCancelled++;}
    });
   };
  },Array.from(sample));
  try{
   await page.locator("#slipFile").setInputFiles({
    name:"synthetic-blocked-text-old.pdf",mimeType:"application/pdf",buffer:sample
   });
   await page.locator("#slipScan").click();
   await page.waitForFunction(()=>window.__pdfTextPending,
     null,{timeout:30000});
   await page.locator("#slipFile").setInputFiles({
    name:"synthetic-blocked-text-new.pdf",mimeType:"application/pdf",buffer:sample
   });
   await page.waitForFunction(()=>window.__pdfTextCancelled===1,
     null,{timeout:30000});
   await page.waitForFunction(()=>window.__pdfCancelLoads===1,
     null,{timeout:30000});
   await page.waitForFunction(()=>
    document.getElementById("slipScan").disabled===false,
    null,{timeout:30000});
   const cancelled=await page.evaluate(()=>({
    destroyed:window.__pdfCancelLoads,
    pending:document.getElementById("calculator").dataset.ocrReviewPending,
    transfer:document.getElementById("slipTransfer").disabled
   }));
   assert.equal(cancelled.destroyed,1,
    "PDF loading task must be destroyed only once");
   assert.equal(cancelled.pending,"true");
   assert.equal(cancelled.transfer,true);
  }finally{
   await page.evaluate(()=>{
    const x=window.__pdfCancellationProbe;
    x.taskPrototype.destroy=x.originalDestroy;
    x.pagePrototype.streamTextContent=x.originalText;
    delete window.__pdfCancellationProbe;
   });
  }

  // Also cancel PDF page rendering itself. A blocked renderer must receive
  // renderTask.cancel() and reject, instead of waiting for a large raster to
  // complete before the next PDF can be read.
  await page.evaluate(async raw=>{
   const pdfjs=await import("./vendor/pdf.mjs");
   const probe=pdfjs.getDocument({data:new Uint8Array(raw)});
   const document=await probe.promise;
   const one=await document.getPage(1);
   const prototype=Object.getPrototypeOf(one);
   await probe.destroy();
   const originalRender=prototype.render;
   window.__pdfRenderProbe={prototype,originalRender};
   window.__pdfRenderStarted=false;
   window.__pdfRenderCancelled=0;
   prototype.render=function(){
    window.__pdfRenderStarted=true;
    let rejectRender;
    return {
     promise:new Promise((_resolve,reject)=>{rejectRender=reject;}),
     cancel(){
      window.__pdfRenderCancelled++;
      rejectRender(Error("SYNTHETIC_RENDER_CANCELLED"));
     }
    };
   };
  },Array.from(sample));
  try{
   await page.locator("#slipFile").setInputFiles({
    name:"synthetic-blocked-render-old.pdf",mimeType:"application/pdf",
    buffer:sample
   });
   await page.locator("#slipScan").click();
   await page.waitForFunction(()=>window.__pdfRenderStarted,
     null,{timeout:30000});
   await page.locator("#slipFile").setInputFiles({
    name:"synthetic-blocked-render-new.pdf",mimeType:"application/pdf",
    buffer:sample
   });
   await page.waitForFunction(()=>window.__pdfRenderCancelled===1,
     null,{timeout:30000});
   await page.waitForFunction(()=>
    document.getElementById("slipScan").disabled===false,
    null,{timeout:30000});
   assert.equal(await page.locator("#slipTransfer").isEnabled(),false);
   assert.equal(await page.locator("#result").isVisible(),false);
   assert.equal(await page.evaluate(()=>
    document.getElementById("calculator").dataset.ocrReviewPending),"true");
  }finally{
   await page.evaluate(()=>{
    const x=window.__pdfRenderProbe;
    x.prototype.render=x.originalRender;
    delete window.__pdfRenderProbe;
   });
  }

  // Cancel a PDF OCR mid-recognition by selecting another synthetic source.
  // The stale scan must not proceed to the contrast pass or resurrect the
  // old candidate, even if its worker returns after source replacement.
  await page.evaluate(ocrText=>{
   window.__cancelSyntheticCalls=0;
   window.__cancelSyntheticTerminations=0;
   window.__releaseSyntheticRecognition=null;
   window.__releaseSyntheticTermination=null;
   Tesseract.createWorker=async()=>({
    recognize:async()=>{
     window.__cancelSyntheticCalls++;
     if(window.__cancelSyntheticCalls===1)
       await new Promise(resolve=>{window.__releaseSyntheticRecognition=resolve;});
     return {data:{text:ocrText,confidence:97}};
    },
    terminate:async()=>{
     window.__cancelSyntheticTerminations++;
     await new Promise(resolve=>{window.__releaseSyntheticTermination=resolve;});
    }
   });
  },fixture);
  await page.locator("#slipFile").setInputFiles({
   name:"synthetic-abort-old.pdf",mimeType:"application/pdf",buffer:sample
  });
  await page.locator("#slipScan").click();
  await page.waitForFunction(()=>typeof window.__releaseSyntheticRecognition==="function",
    null,{timeout:30000});
  await page.locator("#slipFile").setInputFiles({
   name:"synthetic-abort-new.pdf",mimeType:"application/pdf",buffer:sample
  });
  // A stale recognition must trigger immediate worker termination. Do
  // not release the synthetic in-flight Promise until the stop is observed.
  await page.waitForFunction(()=>window.__cancelSyntheticTerminations===1&&typeof window.__releaseSyntheticTermination==="function",
    null,{timeout:30000});
  assert.equal(await page.locator("#slipScan").isDisabled(),true,
    "prevent overlapping PDF workers until cleanup finishes");
  await page.evaluate(()=>window.__releaseSyntheticTermination());
  // Recognition intentionally remains pending after termination; only
  // after PDF teardown and unlocking may the abandoned reply arrive.
  await page.waitForFunction(()=>document.getElementById("slipScan").disabled===false,
    null,{timeout:30000});
  assert.equal(await page.locator("#slipTransfer").isEnabled(),false);
  await page.evaluate(()=>window.__releaseSyntheticRecognition());
  const aborted=await page.evaluate(()=>({
   calls:window.__cancelSyntheticCalls,
   terminated:window.__cancelSyntheticTerminations,
   pending:document.getElementById("calculator").dataset.ocrReviewPending,
   transferable:!document.getElementById("slipTransfer").disabled
  }));
  assert.equal(aborted.calls,1,"stale PDF must skip the second OCR pass");
  assert.equal(aborted.terminated,1,"stale PDF worker must terminate");
  assert.equal(aborted.pending,"true","new source must remain review pending");
  assert.equal(aborted.transferable,false,"no stale source may be transferred");
  // A completely blank one-page PDF is also image-only but fails quality
  // screening, not promoted into a transfer candidate by the mocked OCR.
  await page.locator("#slipFile").setInputFiles({
   name:"synthetic-blank-page.pdf",mimeType:"application/pdf",
   buffer:imageOnlyPdf(true)
  });
  await page.locator("#slipScan").click();
  await page.waitForFunction(()=>
   document.getElementById("slipScan").disabled===false &&
   document.getElementById("slipReview").textContent.includes("OCRを完了できません"),
   {timeout:30000});
  assert.equal(await page.locator("#slipTransfer").isEnabled(),false);
  assert.equal(await page.locator('[name="salaryGross"]').inputValue(),"");
  assert.equal(await page.locator("#result").isVisible(),false);
  // PDF.js loading-task worker cleanup applies on both success and HOLD paths.

  // Eager getTextContent() would allocate the entire malicious text
  // layer first. Bound stream chunks before assembling/flattening them.
  await page.evaluate(async raw=>{
   const pdfjs=await import("./vendor/pdf.mjs");
   const task=pdfjs.getDocument({data:new Uint8Array(raw)});
   const document=await task.promise;
   const one=await document.getPage(1);
   const prototype=Object.getPrototypeOf(one);
   await task.destroy();
   window.__streamGuardProbe={prototype,original:prototype.streamTextContent};
   window.__streamGuardCancelled=0;
   prototype.streamTextContent=function(){
    return new ReadableStream({
     start(controller){
      controller.enqueue({items:Array.from({length:4001},(_v,i)=>({
       str:"1",transform:[1,0,0,1,i,1]
      }))});
     },
     cancel(){window.__streamGuardCancelled++;}
    });
   };
  },Array.from(sample));
  try{
   const countBeforeStream=await page.evaluate(()=>window.__syntheticPdfOcrCalls);
   await page.locator("#slipFile").setInputFiles({
    name:"synthetic-oversized-text-layer.pdf",
    mimeType:"application/pdf",buffer:sample
   });
   await page.locator("#slipScan").click();
   await page.waitForFunction(()=>
     document.getElementById("slipScan").disabled===false &&
     document.getElementById("slipReview").textContent.includes("OCRを完了できません"),
     null,{timeout:30000});
   assert.equal(await page.evaluate(()=>window.__streamGuardCancelled),1,
     "oversized PDF text reader must be cancelled");
   assert.equal(await page.evaluate(()=>window.__syntheticPdfOcrCalls),
     countBeforeStream,"oversized PDF text must not fall back to OCR");
   assert.equal(await page.locator("#slipTransfer").isEnabled(),false);
   assert.equal(await page.locator("#result").isVisible(),false);
  }finally{
   await page.evaluate(()=>{
    const a=window.__streamGuardProbe;
    a.prototype.streamTextContent=a.original;
    delete window.__streamGuardProbe;
   });
  }
  // A pending ReadableStream reader must be cancelled promptly on file
  // replacement, without waiting for an unbounded text layer to arrive.
  await page.evaluate(async raw=>{
   const pdfjs=await import("./vendor/pdf.mjs");
   const task=pdfjs.getDocument({data:new Uint8Array(raw)});
   const document=await task.promise;
   const one=await document.getPage(1);
   const prototype=Object.getPrototypeOf(one);
   await task.destroy();
   window.__streamCancelProbe={prototype,original:prototype.streamTextContent};
   window.__streamReadingStarted=false;
   window.__streamCancelCalls=0;
   prototype.streamTextContent=function(){
    return new ReadableStream({
     start(){window.__streamReadingStarted=true;},
     cancel(){window.__streamCancelCalls++;}
    });
   };
  },Array.from(sample));
  try{
   await page.locator("#slipFile").setInputFiles({
    name:"synthetic-stalled-text-layer.pdf",
    mimeType:"application/pdf",buffer:sample
   });
   await page.locator("#slipScan").click();
   await page.waitForFunction(()=>window.__streamReadingStarted,
    null,{timeout:30000});
   await page.locator("#slipFile").setInputFiles({
    name:"synthetic-after-stalled-stream.pdf",
    mimeType:"application/pdf",buffer:sample
   });
   await page.waitForFunction(()=>window.__streamCancelCalls===1,
    null,{timeout:30000});
   await page.waitForFunction(()=>
    document.getElementById("slipScan").disabled===false,
    null,{timeout:30000});
   assert.equal(await page.locator("#slipTransfer").isEnabled(),false);
   assert.equal(await page.evaluate(()=>
    document.getElementById("calculator").dataset.ocrReviewPending),"true");
  }finally{
   await page.evaluate(()=>{
    const a=window.__streamCancelProbe;
    a.prototype.streamTextContent=a.original;
    delete window.__streamCancelProbe;
   });
  }

  // An extremely small forged PNG advertising 50,000 x 50,000 pixels
  // must be rejected before any decode or OCR, with no source upload.
  const oversizedHeader=Buffer.from([
    137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82,
    0,0,195,80,0,0,195,80
  ]);
  const beforeOversize=await page.evaluate(()=>window.__syntheticPdfOcrCalls);
  await page.locator("#slipFile").setInputFiles({
    name:"synthetic-oversize.png",mimeType:"image/png",buffer:oversizedHeader
  });
  await page.locator("#slipScan").click();
  await page.waitForFunction(()=>
    document.getElementById("slipScan").disabled===false &&
    document.getElementById("slipReview").textContent.includes("OCRを完了できません"),
    null,{timeout:30000});
  assert.equal(await page.evaluate(()=>window.__syntheticPdfOcrCalls),beforeOversize);
  assert.equal(await page.locator("#slipTransfer").isEnabled(),false);
  assert.equal(await page.locator("#slipConfirm").isEnabled(),false);
  // A synthetically forged 48MP PNG header is refused before decode.
  const largePhotoHeader=Buffer.from([
    137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82,
    0,0,31,128,0,0,23,160
  ]); // 8064 x 6048; metadata only, not a real photo
  const callsBeforeHighRes=await page.evaluate(()=>window.__syntheticPdfOcrCalls);
  await page.locator("#slipFile").setInputFiles({
    name:"synthetic-48mp-header.png",mimeType:"image/png",
    buffer:largePhotoHeader
  });
  await page.locator("#slipScan").click();
  await page.waitForFunction(() =>
    document.getElementById("slipScan").disabled===false &&
    document.getElementById("slipReview").textContent.includes("OCRを完了できません"),
    null,{timeout:30000});
  assert.equal(await page.evaluate(()=>window.__syntheticPdfOcrCalls),callsBeforeHighRes);
  assert.equal(await page.locator("#slipTransfer").isEnabled(),false);
  assert.equal(await page.locator("#slipConfirm").isEnabled(),false);
  // Static synthetic WebP rectangles, generated losslessly from solid
  // RGB pixels. No withholding slip or personal information is embedded.
  // Browser decoding is real; recognized text below is mocked and
  // cannot establish any OCR accuracy.
  const smallWebp=Buffer.from("UklGRkwAAABXRUJQVlA4TD8AAAAvMcLHAA8w//M///MfeFDTRpJzAcDzZ/PMvg/tyRH9n4DzyeY//uO/IWrFhZv/+I//+I//+A/GHuU//uO/aQcA","base64");
  const normalWebp=Buffer.from("UklGRkQAAABXRUJQVlA4TDgAAAAvH8OVAA8w//M///MfeDDTtk35g94A7J3qiP5PwPI///N/ZZ2Dw3/8x3/8x3/8x39/Fv/zP/+3ww==","base64");
  await page.evaluate(ocrText=>{
    window.__webpSyntheticCalls=0;
    Tesseract.createWorker=async()=>({
      recognize:async()=>{window.__webpSyntheticCalls++;return {data:{text:ocrText,confidence:97}};},
      terminate:async()=>{}
    });
  },fixture);
  await page.locator("#slipFile").setInputFiles({name:"synthetic-small.webp",mimeType:"image/webp",buffer:smallWebp});
  await page.locator("#slipScan").click();
  await page.waitForFunction(()=>!document.getElementById("slipScan").disabled &&
    document.getElementById("slipReview").textContent.includes("横幅750"),null,{timeout:30000});
  assert.equal(await page.evaluate(()=>window.__webpSyntheticCalls),0);
  assert.equal(await page.locator("#slipTransfer").isEnabled(),false);
  assert.equal(await page.locator("#slipConfirm").isEnabled(),false);
  await page.locator("#slipFile").setInputFiles({name:"synthetic-normal.webp",mimeType:"image/webp",buffer:normalWebp});
  await page.locator("#slipScan").click();
  await page.waitForFunction(()=>!document.getElementById("slipScan").disabled &&
    document.getElementById("slipReview").textContent.includes("候補"),null,{timeout:30000});
  assert.equal(await page.evaluate(()=>window.__webpSyntheticCalls),2);
  assert.equal(await page.locator('[name="salaryGross"]').inputValue(),"");
  assert.equal(await page.locator("#slipConfirm").isChecked(),false);
  assert.deepEqual(external,[],"External network request attempted");
  assert.ok(requestCount>=8,"OCR assets not fetched");
  console.log((process.env.FURUSATO_BROWSER_CHANNEL==="msedge"?
   "PUBLIC_OCR_WINDOWS_EDGE_LOCAL_WASM_BOOT_PASS":
   process.env.FURUSATO_BROWSER_CHANNEL==="webkit"?
   "PUBLIC_OCR_LINUX_WEBKIT_LOCAL_WASM_BOOT_PASS":
   "PUBLIC_OCR_CHROMIUM_LOCAL_WASM_BOOT_PASS")+
   "; synthetic only; OCR accuracy NOT CERTIFIED");
  await page.close();
 }finally{
  if(browser)await browser.close();
  await new Promise(resolve=>server.close(resolve));
 }
}
main().catch(err=>{
 console.error("PUBLIC_OCR_CHROMIUM_LOCAL_BOOT_FAILED: "+
  String(err?.message||"unknown").slice(0,600));
 process.exitCode=1;
});
