"use strict";
/** Synthetic document ONLY. A DOM integration test, NOT real OCR accuracy. */
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path");
const {JSDOM}=require("../../gas/node_modules/jsdom");
const root=path.resolve(__dirname,"..");
const dist=path.join(root,"dist");
const html=fs.readFileSync(path.join(dist,"index.html"),"utf8");
const script=function(name){return fs.readFileSync(path.join(dist,name),"utf8");};
const text=[
 "令和8年分 給与所得の源泉徴収票",
 "支払金額 7,000,000円",
 "給与所得控除後の金額 5,200,000円",
 "所得控除の額の合計額 1,670,000円",
 "社会保険料等の金額 1,000,000円"
].join("\n");
// Minimal binary headers for synthetic JPEG/PNG file objects.
const pngHeader=Uint8Array.from([
 137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82,0,0,4,176,0,0,3,32
]);
const jpegHeader=Uint8Array.from([
 255,216,255,224,0,4,1,1,255,192,0,7,8,3,32,4,176,255,218
]);
function syntheticRasterFile(name,type="image/png",size=1024){
 return {name,type,size,slice(){
  return {arrayBuffer:async()=>{
   const data=type==="image/jpeg"?jpegHeader:pngHeader;
   return data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength);
  }};
 }};
}

async function main(mode="normal"){
 const dom=new JSDOM(html,{url:"https://offline-review.invalid/index.html",
  runScripts:"outside-only"});
 const win=dom.window,doc=win.document;
 const form=doc.getElementById("calculator");
 const file=doc.getElementById("slipFile");
 const scan=doc.getElementById("slipScan");
 const transfer=doc.getElementById("slipTransfer");
 const check=doc.getElementById("slipConfirm");
 assert.equal(check.disabled,true,"confirmation disabled until candidates appear");
 let recognized=0,terminated=0,networkAttempts=0;
 let holdRecognizer=false,releaseRecognition=null;
 let holdTermination=false,releaseTermination=null;
 win.fetch=function(){networkAttempts++;throw Error("NETWORK_FORBIDDEN");};
 win.createImageBitmap=async()=>({width:1200,height:800,close(){}});
 win.HTMLCanvasElement.prototype.getContext=function(){
   return {
    fillStyle:"white",drawImage(){},fillRect(){},
    getImageData(x,y,width,height){
      const w=width||1200,h=height||800;
      const data=new Uint8ClampedArray(w*h*4);
      for(let y=0;y<h;y++)for(let x=0;x<w;x++){
        let i=(y*w+x)*4;
        let v=(x%29<4||y%41<3)?38:247;
        data[i]=data[i+1]=data[i+2]=v;data[i+3]=255;
      }
      return {data};
    },
    putImageData(){}
   };
 };
// Fake PNG header only; the recognition engine itself is mocked.
 win.HTMLCanvasElement.prototype.toBlob=function(callback,mime){
   assert.equal(mime,"image/png");
   const bytes=new win.Uint8Array(33);
   bytes.set([137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82]);
   const view=new win.DataView(bytes.buffer);
   view.setUint32(16,this.width);view.setUint32(20,this.height);
   callback({type:"image/png",size:bytes.length,arrayBuffer:async()=>bytes.buffer});
 };
 win.Tesseract={
   OEM:{LSTM_ONLY:1},
   createWorker:async(lang,oem,opts)=>{
     assert.equal(lang,"jpn");
     assert.equal(oem,1);
     assert.equal(opts.workerBlobURL,false);
     assert.equal(opts.cacheMethod,"none");
     assert.equal(opts.corePath,"https://offline-review.invalid/vendor/tesseract/core/tesseract-core-lstm.wasm.js");
     assert.ok(opts.workerPath.includes("/vendor/tesseract/worker.min.js"));
     assert.ok(opts.langPath.includes("/vendor/tesseract/lang"));
     return {
       recognize:async(bytes)=>{
         assert.ok(bytes instanceof win.Uint8Array);
         assert.equal(bytes[0],137);
         recognized++;
         // The synthetic page-wide confidence is intentionally low:
         // irrelevant identity/address text must not veto correct tax fields.
         if(holdRecognizer)return await new Promise(resolve=>{
           releaseRecognition=()=>resolve({data:{text:text,confidence:0}});
         });
         return {data:{text:text,confidence:0}};
       },
       terminate:async()=>{
         terminated++;
         if(holdTermination)await new Promise(resolve=>{releaseTermination=resolve;});
       }
     };
   }
 };
 win.eval(script("engine.js"));
 win.eval(script("resident-levy.js"));
 win.eval(script("app.js"));
 win.eval(script("ocr-review.js"));
 win.eval(script("ocr-quality.js"));
 win.eval(script("ocr-image-header.js"));
 win.eval(script("ocr-perspective.js"));
 win.eval(script("ocr.js"));
 const baselineWorkerFactory=win.Tesseract.createWorker;
 function field(name){return form.elements.namedItem(name);}
 // A poisoned document is intentionally not reused for the other tests.
 if(mode==="init-callback"||mode==="init-rejection"){
   const rejected=mode==="init-rejection";
   let starts=0,stops=0,reads=0,resolveLate,decodes=0,headers=0;
   const originalDecode=win.createImageBitmap;
   win.createImageBitmap=async(...args)=>{decodes++;return originalDecode(...args);};
   const source=syntheticRasterFile("synthetic-init-callback.png");
   const originalSlice=source.slice;
   source.slice=(...args)=>{headers++;return originalSlice(...args);};
   win.Tesseract.createWorker=async(_lang,_oem,opts)=>{
     starts++;
     opts.logger({status:"loading language traineddata",progress:0});
     opts.logger({status:"PRIVATE_PROGRESS_SENTINEL"});
     if(rejected){opts.logger({status:"initializing api"});throw Error("PRIVATE_INIT_REJECTION_SENTINEL");}
     opts.errorHandler("PRIVATE_INIT_CALLBACK_SENTINEL");
     return new Promise(resolve=>{resolveLate=resolve;});
   };
   field("year").value="2026";
   Object.defineProperty(file,"files",{configurable:true,value:[source]});
   file.dispatchEvent(new win.Event("change",{bubbles:true}));
   scan.click();
   for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
   assert.equal(scan.disabled,false,"init callback must settle before watchdog");
   assert.equal(starts,1);assert.equal(transfer.disabled,true);assert.equal(check.disabled,true);
   assert.match(doc.getElementById("slipReview").textContent,/処理区分：OCR_WORKER_INIT[）]/);
   assert.equal(doc.getElementById("slipReview").dataset.ocrFailurePhase,rejected?"JPN_INIT_API":"JPN_INIT_MODEL");
   assert.doesNotMatch(doc.getElementById("slipReview").textContent,/PRIVATE_(?:INIT_CALLBACK|INIT_REJECTION|PROGRESS)_SENTINEL/);
   assert.match(doc.getElementById("slipReview").textContent,/ページを再読み込み/);
   if(!rejected){
     resolveLate({recognize:async()=>{reads++;return {data:{text}};},terminate:async()=>{stops++;}});
     await new Promise(resolve=>setImmediate(resolve));
   }
   assert.equal(stops,rejected?0:1);assert.equal(reads,0);
   assert.equal(headers,1);assert.equal(decodes,1);
   scan.click();
   for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
   assert.equal(scan.disabled,false);assert.equal(starts,1);assert.equal(stops,rejected?0:1);
   assert.equal(transfer.disabled,true);assert.equal(check.disabled,true);assert.equal(networkAttempts,0);
   assert.equal(headers,1,"poisoned retry must not read image bytes");
   assert.equal(decodes,1,"poisoned retry must not decode pixels");
   // The shared batch reader must still inspect the PDF text layer, but
   // refuse an image-only raster fallback before allocating any canvas.
   let textChecks=0,viewportCalls=0,cleanups=0;
   win.FurusatoPdfLayout={boundedTextLayer:items=>{textChecks++;assert.equal(items.length,0);return {status:"EMPTY",items:[],text:""};}};
   const pdfPage={streamTextContent:()=>({getReader:()=>({read:async()=>({done:true}),releaseLock(){}})}),
     getViewport(){viewportCalls++;throw Error("UNEXPECTED_RASTER_ALLOCATION");},cleanup(){cleanups++;}};
   const pdf={getPage:async()=>pdfPage};
   await assert.rejects(win.FurusatoBatchPdf.readPage(pdf,{},1,()=>false),/OCR_WORKER_INIT/);
   assert.equal(textChecks,1);assert.equal(viewportCalls,0);assert.equal(cleanups,1);
   assert.equal(starts,1);assert.equal(networkAttempts,0);
   dom.window.close();
   console.log(rejected?"PUBLIC_OCR_INIT_REJECTION_LOCKOUT_PASS; synthetic only; RELEASE_HOLD":"PUBLIC_OCR_INIT_CALLBACK_LOCKOUT_PASS; synthetic only; RELEASE_HOLD");
   return;
 }
 if(mode==="termination"){
 // A failed worker.terminate() must not prevent the OCR source canvas or
 // the high-contrast intermediate canvas from being released.
 form.reset();
 field("year").value="2026";
 Object.defineProperty(file,"files",{configurable:true,value:[
   syntheticRasterFile("synthetic-worker-exit-error.png","image/png",1024)
 ]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 const originalCreate=doc.createElement.bind(doc);
 const createdCanvases=[];
 const originalWorkerFactory=win.Tesseract.createWorker;
 let failedTerminateCount=0,workerStarts=0;
 doc.createElement=function(tag,options){
   const element=originalCreate(tag,options);
   if(tag==="canvas")createdCanvases.push(element);
   return element;
 };
 win.Tesseract.createWorker=async()=>{
   workerStarts++;
   return {recognize:async()=>({data:{text,confidence:98}}),
    terminate:async()=>{failedTerminateCount++;throw Error("SYNTHETIC_WORKER_TERMINATION_FAILURE");}};
 };
 try{
   scan.click();
   for(let i=0;i<100&&scan.disabled;i++)
     await new Promise(resolve=>setImmediate(resolve));
   assert.equal(scan.disabled,false);
   assert.equal(failedTerminateCount,1);
   assert.match(doc.getElementById("slipReview").textContent,/処理区分：OCR_WORKER_TERMINATE/);
   assert.doesNotMatch(doc.getElementById("slipReview").textContent,/SYNTHETIC_WORKER_TERMINATION_FAILURE/);
   assert.ok(createdCanvases.length>=2);
   for(const canvas of createdCanvases){
     assert.equal(canvas.width,0,"canvas retained after failed worker exit");
     assert.equal(canvas.height,0,"canvas retained after failed worker exit");
   }
   assert.equal(transfer.disabled,true);
   assert.equal(check.disabled,true);
   assert.equal(form.dataset.ocrReviewPending,"true");
   assert.equal(workerStarts,1);
   // A new source and explicit retry must not start a new worker until
   // document reload, even when terminate rejected without a timeout.
   Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-after-failed-exit.png")]});
   file.dispatchEvent(new win.Event("change",{bubbles:true}));
   scan.click();
   for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
   assert.equal(scan.disabled,false);assert.equal(workerStarts,1);
   assert.equal(failedTerminateCount,1);assert.equal(transfer.disabled,true);
   assert.equal(check.disabled,true);
   assert.match(doc.getElementById("slipReview").textContent,/ページを再読み込み/);
 }finally{
   doc.createElement=originalCreate;
   win.Tesseract.createWorker=originalWorkerFactory;
 }

  assert.equal(networkAttempts,0);
  dom.window.close();
  console.log("PUBLIC_OCR_TERMINATE_REJECTION_LOCKOUT_PASS; synthetic only; RELEASE_HOLD");
  return;
 }
 field("year").value="2026";
 field("salaryGross").value="7000000";
 field("socialInsurance").value="1000000";
 function calc(){
   if(field("municipality").value==="")field("municipality").value="standard";
   form.dispatchEvent(new win.Event("submit",{bubbles:true,cancelable:true}));
   return doc.getElementById("result");
 }
 Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-slip.png","image/png",1024)]});
 field("acknowledgedExclusions").checked=true;
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(field("acknowledgedExclusions").checked,false,
   "a new source must revoke a previous deductions review");
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(doc.getElementById("result").hidden,true);
 assert.equal(calc().className,"result hold");
 assert.equal(transfer.disabled,true);
 check.checked=true;
 check.dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(check.checked,false,"pre-approval is forbidden");
 field("acknowledgedExclusions").checked=true;
 scan.click();
 assert.equal(field("acknowledgedExclusions").checked,false,
   "reread must revoke deductions confirmation");
 for(let i=0;i<100 && (scan.disabled||recognized<2);i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(scan.disabled,false);
 assert.equal(recognized,2);
 assert.equal(terminated,1);
 assert.equal(transfer.disabled,false);
 assert.equal(check.disabled,false);
 assert.equal(check.checked,false);
 assert.equal(field("salaryIncomeReference").value,"");
 // Candidate exists, but a manual edit made before transfer must invalidate
 // it without touching the user's newly typed value.
 field("salaryGross").value="7100000";
 field("salaryGross").dispatchEvent(new win.Event("input",{bubbles:true}));
 assert.equal(field("salaryGross").value,"7100000");
 assert.equal(transfer.disabled,true);
 assert.equal(check.disabled,true);
 assert.equal(form.dataset.ocrReviewPending,"true");
 // The user may explicitly re-run OCR, then confirm a fresh candidate.
 scan.click();
 for(let i=0;i<100&&scan.disabled;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(scan.disabled,false);
 assert.equal(transfer.disabled,false);
 const consentReview=doc.getElementById("slipReview");
 const originalCandidate=consentReview.textContent;
 assert.match(originalCandidate,/項目候補を抽出しました/);
 const consentFields=["salaryGross","salaryIncomeReference","deductionsReference","socialInsurance"];
 const beforeUnconsented=Object.fromEntries(consentFields.map(key=>[key,field(key).value]));
 assert.equal(beforeUnconsented.salaryGross,"7100000","preserve prior deliberate manual edit");
 transfer.click();
 transfer.click();
 for(const key of consentFields)
   assert.equal(field(key).value,beforeUnconsented[key],"unconsented transfer must not change "+key);
 assert.equal(form.dataset.ocrYear,undefined);
 assert.equal(check.checked,false);
 assert.ok(consentReview.textContent.startsWith(originalCandidate),"all visible candidate text must survive the reminder");
 assert.equal(consentReview.querySelectorAll("#slipConsentWarning").length,1);
 assert.equal(consentReview.querySelector("#slipConsentWarning").getAttribute("role"),"alert");
 field("acknowledgedExclusions").checked=true;
 check.checked=true;
 transfer.click();
 assert.equal(field("acknowledgedExclusions").checked,false,
   "new OCR amounts require a fresh exclusions review");
 assert.equal(field("salaryGross").value,"7000000");
 assert.equal(field("socialInsurance").value,"1000000");
 assert.equal(field("salaryIncomeReference").value,"5200000");
 assert.equal(field("deductionsReference").value,"1670000");
 assert.equal(form.dataset.ocrYear,"2026");
 assert.equal(form.dataset.ocrOriginalIncome,"5200000");
 assert.equal(form.dataset.ocrReviewPending,"false");
 assert.equal(check.checked,false);
 assert.equal(check.disabled,true);
 assert.equal(transfer.disabled,true);
 assert.equal(file.value,"");
 assert.equal(calc().className,"result hold"); // exclusions not acknowledged
 field("acknowledgedExclusions").checked=true;
 assert.equal(calc().className,"result");
 assert.match(calc().textContent,/109,000円/);
 field("hasMortgage").checked=true;
 field("hasMortgage").dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(field("acknowledgedExclusions").checked,false,
   "a changed mortgage flag must invalidate prior attestation");
 assert.equal(doc.getElementById("result").hidden,true);

 assert.equal(calc().className,"result hold");
 assert.doesNotMatch(calc().textContent,/109,000円/);
 // A tax-year change after field transfer must not silently retain an
 // apparent source verification for a different tax year.
 field("hasMortgage").checked=false;
 field("year").value="2025";
 field("year").dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(form.dataset.ocrYear,undefined);
 assert.equal(transfer.disabled,true);
 assert.equal(field("salaryIncomeReference").value,"");
 assert.equal(calc().className,"result hold");
 // Any later direct edit of an OCR-transferred amount invalidates the
 // source attestation, so the previous amount is not silently reused.
 // (This case is checked on a fresh transfer before resetting below.)
 form.reset();
 assert.equal(form.dataset.ocrYear,undefined);
 assert.equal(form.dataset.ocrReviewPending,undefined);
 assert.equal(field("salaryIncomeReference").value,"");
 // A file swap WHILE the asynchronous OCR task is in flight must not
 // re-enable transfer of the previous source's amounts.
 Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("older-synthetic.png","image/png",1024)]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 holdRecognizer=true;
 let oldCount=recognized;
 scan.click();
 for(let i=0;i<100&&!releaseRecognition;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(recognized,oldCount+1);
 const oldRelease=releaseRecognition;releaseRecognition=null;
 const stoppedBeforeSwap=terminated;
 holdTermination=true;
 Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("newer-synthetic.png","image/png",1024)]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(form.dataset.ocrReviewPending,"true");
 for(let i=0;i<20&&terminated===stoppedBeforeSwap;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(terminated,stoppedBeforeSwap+1,
   "source swap must request immediate worker shutdown without waiting for recognize()");
 assert.equal(scan.disabled,true,
   "overlapping scans remain locked until worker shutdown finishes");
 assert.equal(typeof releaseTermination,"function");
 holdTermination=false;releaseTermination();releaseTermination=null;
 // Never release the abandoned recognition until after the UI unlocks.
 for(let i=0;i<100 && scan.disabled;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(scan.disabled,false,"terminate resolved but recognize still pending");
 assert.equal(transfer.disabled,true);
 holdRecognizer=false;
 oldRelease();
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(recognized,oldCount+1,
   "cancelled old file must not run a second full-page OCR pass");
 assert.equal(transfer.disabled,true);
 assert.equal(field("salaryIncomeReference").value,"");
 assert.equal(doc.getElementById("slipReview").textContent.includes("older-synthetic"),false);
 holdRecognizer=false;
 // A manual monetary edit while the first OCR pass is still pending must
 // invalidate the late answer, even if both recognitions agree afterward.
 holdRecognizer=true;
 releaseRecognition=null;
 const duringManualBefore=recognized;
 scan.click();
 for(let i=0;i<100&&!releaseRecognition;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(recognized,duringManualBefore+1);
 const releasePendingRecognition=releaseRecognition;
 releaseRecognition=null;
 field("salaryGross").value="7150000";
 const stoppedBeforeManual=terminated;
 field("salaryGross").dispatchEvent(new win.Event("input",{bubbles:true}));
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(transfer.disabled,true);
 for(let i=0;i<20&&terminated===stoppedBeforeManual;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(terminated,stoppedBeforeManual+1,
   "manual edit must interrupt stale recognition, not wait for it to return");
 holdRecognizer=false;
 releasePendingRecognition();
 for(let i=0;i<100&&scan.disabled;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(scan.disabled,false);
 assert.equal(recognized,duringManualBefore+1,
   "an edit during the first pass must stop subsequent OCR passes");
 assert.equal(field("salaryGross").value,"7150000");
 assert.equal(transfer.disabled,true);
 // Worker teardown can resolve even if recognize() NEVER settles.
 form.reset();
 field("year").value="2026";
 Object.defineProperty(file,"files",{configurable:true,value:[
  syntheticRasterFile("synthetic-never-settles.png","image/png",1024)
 ]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 const neverFactory=win.Tesseract.createWorker;
 let neverCalls=0,neverStops=0;
 win.Tesseract.createWorker=async()=>({
  recognize:()=>{neverCalls++;return new Promise(()=>{});},
  terminate:async()=>{neverStops++;}
 });
 try{
  scan.click();
  for(let i=0;i<100&&!neverCalls;i++)await new Promise(resolve=>setImmediate(resolve));
  assert.equal(neverCalls,1);
  form.reset();
  for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
  assert.equal(scan.disabled,false,"abandoned recognize must not lock the page");
  assert.equal(neverStops,1);assert.equal(transfer.disabled,true);
 }finally{win.Tesseract.createWorker=neverFactory;}
 // A real worker often rejects recognize() immediately when terminate()
 // is requested. Simulate that to prove no external test-release is needed.
 // Old candidates stay blocked while the worker is interrupted.
 form.reset();
 field("year").value="2026";
 Object.defineProperty(file,"files",{configurable:true,value:[
  syntheticRasterFile("synthetic-immediate-terminate.png","image/png",1024)
 ]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 const factoryBeforeInterrupt=win.Tesseract.createWorker;
 let interruptReject=null,interruptRecognitions=0,interruptStops=0;
 win.Tesseract.createWorker=async()=>({
  recognize:()=>{
   interruptRecognitions++;
   return new Promise((resolve,reject)=>{interruptReject=reject;});
  },
  terminate:async()=>{
   interruptStops++;
   if(interruptReject)interruptReject(Error("SYNTHETIC_WORKER_ABORTED"));
  }
 });
 try{
  scan.click();
  for(let i=0;i<100&&!interruptReject;i++)
   await new Promise(resolve=>setImmediate(resolve));
  assert.equal(interruptRecognitions,1);
  Object.defineProperty(file,"files",{configurable:true,value:[
   syntheticRasterFile("synthetic-after-interrupt.png","image/png",1024)
  ]});
  file.dispatchEvent(new win.Event("change",{bubbles:true}));
  for(let i=0;i<100&&scan.disabled;i++)
   await new Promise(resolve=>setImmediate(resolve));
  assert.equal(scan.disabled,false,
   "interrupted recognize must settle and release busy state");
  assert.equal(interruptStops,1,"stale worker must terminate exactly once");
  assert.equal(interruptRecognitions,1,"interrupted job must skip follow-up OCR");
  assert.equal(transfer.disabled,true);
  assert.equal(form.dataset.ocrReviewPending,"true");
  assert.equal(calc().className,"result hold");
 }finally{
  win.Tesseract.createWorker=factoryBeforeInterrupt;
 }
 // Reset must invalidate any old source data even when no result exists.
 form.reset();
 assert.equal(form.dataset.ocrReviewPending,undefined);
 assert.equal(transfer.disabled,true);
 // A cancelled second file chooser must NOT silently restore the earlier
 // source amounts and permit a new estimate on the old income figures.
 field("year").value="2026";
 Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-replacement.png","image/png",1024)]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 scan.click();
 for(let i=0;i<100&&(scan.disabled||recognized<oldCount+4);i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(scan.disabled,false);
 assert.equal(transfer.disabled,false);
 check.checked=true;
 transfer.click();
 assert.equal(field("salaryGross").value,"7000000");
 Object.defineProperty(file,"files",{configurable:true,value:[]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(field("salaryGross").value,"");
 assert.equal(field("socialInsurance").value,"");
 assert.equal(field("salaryIncomeReference").value,"");
 assert.equal(field("deductionsReference").value,"");
 field("acknowledgedExclusions").checked=true;
 assert.equal(calc().className,"result hold");
 // Safari compatibility: some implementations expose createImageBitmap
 // but reject a JPEG or imageOrientation option. Native <img> decoding is
 // allowed, is local-only, and still goes through the same OCR/quality gates.
 let revoked=0,objectUrls=0,detached=0,failNativeDecode=false;
 const oldBitmap=win.createImageBitmap,oldImage=win.Image;
 const oldMakeUrl=win.URL.createObjectURL,oldRevokeUrl=win.URL.revokeObjectURL;
 win.createImageBitmap=async()=>{throw Error("SYNTHETIC_BITMAP_DECODE_REJECTED");};
 win.URL.createObjectURL=()=>{objectUrls++;return "blob:offline-synthetic-jpeg";};
 win.URL.revokeObjectURL=()=>{revoked++;};
 win.Image=class SyntheticLocalImage{
   constructor(){this.naturalWidth=1200;this.naturalHeight=800;}
   set src(url){
     assert.match(url,/^blob:offline-synthetic-jpeg$/);
     Promise.resolve().then(()=>failNativeDecode?this.onerror():this.onload());
   }
   removeAttribute(name){
     assert.equal(name,"src");
     assert.equal(this.onload,null);
     assert.equal(this.onerror,null);
     detached++;
   }
 };
 try{
   Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-safari.jpg","image/jpeg",1024)]});
   file.dispatchEvent(new win.Event("change",{bubbles:true}));
   const beforeFallback=recognized;
   scan.click();
   for(let i=0;i<100&&(scan.disabled||recognized<beforeFallback+2);i++)
     await new Promise(resolve=>setImmediate(resolve));
   assert.equal(scan.disabled,false);
   assert.equal(recognized,beforeFallback+2);
   assert.equal(transfer.disabled,false);
   assert.equal(objectUrls,1);
   assert.equal(revoked,1);
   assert.equal(detached,1,"native decoded image must be detached");
   assert.equal(networkAttempts,0);
   // Native decode rejection must also detach handlers and revoke the blob
   // URL without dispatching any OCR. Restore a successful source afterwards.
   failNativeDecode=true;
   Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-safari-reject.jpg","image/jpeg",1024)]});
   file.dispatchEvent(new win.Event("change",{bubbles:true}));
   const beforeReject=recognized;
   scan.click();
   for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
   assert.equal(scan.disabled,false);
   assert.equal(recognized,beforeReject);
   assert.equal(transfer.disabled,true);
   assert.equal(detached,2);
   assert.equal(revoked,2);
   failNativeDecode=false;
   Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-safari.jpg","image/jpeg",1024)]});
   file.dispatchEvent(new win.Event("change",{bubbles:true}));
   scan.click();
   for(let i=0;i<100&&(scan.disabled||recognized<beforeReject+2);i++)
     await new Promise(resolve=>setImmediate(resolve));
   assert.equal(recognized,beforeReject+2);
   assert.equal(transfer.disabled,false);
   assert.equal(detached,3);
   assert.equal(revoked,3);
   assert.equal(networkAttempts,0);
 }finally{
   win.createImageBitmap=oldBitmap;
   win.Image=oldImage;
   win.URL.createObjectURL=oldMakeUrl;
   win.URL.revokeObjectURL=oldRevokeUrl;
 }
 // The Safari fallback yielded a manually gated OCR candidate. Transferring
 // it, then editing one amount invalidates the source attestation, but must
 // not lose provenance of the OTHER three old OCR values.
 check.checked=true;
 transfer.click();
 assert.equal(form.dataset.ocrYear,"2026");
 assert.equal(field("socialInsurance").value,"1000000");
 field("salaryGross").value="7150000";
 field("salaryGross").dispatchEvent(new win.Event("input",{bubbles:true}));
 assert.equal(form.dataset.ocrYear,"2026","manual correction retains original reference year");
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(form.dataset.ocrManualReviewRequired,"true");
 assert.equal(field("correctedSourceReviewed").checked,false);
 Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("replacement-after-manual-edit.png","image/png",1024)]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(field("salaryGross").value,"7150000"); // manual edit retained
 assert.equal(field("socialInsurance").value,""); // stale OCR removed
 assert.equal(field("salaryIncomeReference").value,"");
 assert.equal(field("deductionsReference").value,"");
 assert.equal(form.dataset.ocrReviewPending,"true");
 // Completely manual reference fields are unrelated to a cancelled OCR
 // picker; they must never be silently erased by clearReview().
 form.reset();
 field("salaryIncomeReference").value="5100000";
 field("deductionsReference").value="1650000";
 Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("manual-reference-preservation.png","image/png",1024)]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(field("salaryIncomeReference").value,"5100000");
 assert.equal(field("deductionsReference").value,"1650000");
 Object.defineProperty(file,"files",{configurable:true,value:[]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(field("salaryIncomeReference").value,"5100000");
 assert.equal(field("deductionsReference").value,"1650000");
 assert.equal(form.dataset.ocrReviewPending,"true");
 // Cancelling after a selected (but unconfirmed) OCR file must keep HOLD
 // even if the user finishes filling all nominally required manual fields.
 field("year").value="2026";
 field("salaryGross").value="7000000";
 field("socialInsurance").value="1000000";
 field("acknowledgedExclusions").checked=true;
 assert.equal(calc().className,"result hold");
 assert.doesNotMatch(calc().textContent,/109,000円/);
 // A cancelled file selection can leave NO selected file and NO transferred
 // values, but the OCR review hold must survive year changes both ways.
 field("year").value="2025";
 field("year").dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(file.files.length,0);
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(field("salaryGross").value,"7000000");
 assert.equal(field("socialInsurance").value,"1000000");
 field("acknowledgedExclusions").checked=true;
 assert.equal(calc().className,"result hold");
 assert.doesNotMatch(calc().textContent,/寄附上限額の概算/);
 field("year").value="2026";
 field("year").dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(form.dataset.ocrReviewPending,"true");
 field("acknowledgedExclusions").checked=true;
 assert.equal(calc().className,"result hold");
 // An explicit reset, not year toggling, is needed to leave OCR review.
 form.reset();
 field("year").value="2026";
 field("salaryGross").value="7000000";
 field("socialInsurance").value="1000000";
 field("acknowledgedExclusions").checked=true;
 assert.equal(form.dataset.ocrReviewPending,undefined);
 assert.equal(calc().className,"result");
 // After a fresh OCR transfer, manual edits invalidate the source year.
 // Switching the income year *again* must still require source review;
 // otherwise it could be mistaken for a purely manually entered record.
 form.reset();
 field("year").value="2026";
 Object.defineProperty(file,"files",{configurable:true,value:[
   syntheticRasterFile("synthetic-year-after-edit.png","image/png",1024)
 ]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 scan.click();
 for(let i=0;i<100&&scan.disabled;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(scan.disabled,false);
 assert.equal(transfer.disabled,false);
 check.checked=true;
 transfer.click();
 assert.equal(form.dataset.ocrYear,"2026");
 assert.equal(field("socialInsurance").value,"1000000");
 field("salaryGross").value="7150000";
 field("salaryGross").dispatchEvent(new win.Event("input",{bubbles:true}));
 assert.equal(form.dataset.ocrYear,"2026","manual correction retains original reference year");
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(form.dataset.ocrManualReviewRequired,"true");
 assert.equal(field("correctedSourceReviewed").checked,false);
 // At this point fileInput was cleared on transfer; the old guard looked
 // only at dataset.ocrYear and the file chooser and silently un-HOLDed.
 assert.equal(file.value,"");
 field("year").value="2025";
 field("year").dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(field("salaryGross").value,"7150000"); // edited input retained
 assert.equal(field("socialInsurance").value,""); // old OCR source removed
 assert.equal(field("salaryIncomeReference").value,"");
 assert.equal(field("deductionsReference").value,"");
 // Header claims 1200x800, browser bitmap claims 20000x800.
 const beforeCorrupt=recognized;
 const normalBitmap=win.createImageBitmap;
 let closedCorrupt=0;
 win.createImageBitmap=async()=>({width:20000,height:800,
   close(){closedCorrupt++;}});
 Object.defineProperty(file,"files",{configurable:true,value:[
   syntheticRasterFile("synthetic-size-mismatch.png","image/png",1024)
 ]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 scan.click();
 for(let i=0;i<100&&scan.disabled;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(scan.disabled,false);
 assert.equal(transfer.disabled,true);
 assert.equal(check.disabled,true);
 assert.equal(recognized,beforeCorrupt);
 assert.equal(closedCorrupt,1);
 assert.equal(form.dataset.ocrReviewPending,"true");
 win.createImageBitmap=normalBitmap;
 field("socialInsurance").value="1000000";
 field("acknowledgedExclusions").checked=true;
 assert.equal(calc().className,"result hold");
 // Async OCR may complete AFTER a cancelled source selection. Its late
 // result must not clear HOLD or restore an old candidate.
 form.reset();
 field("year").value="2026";
 field("salaryGross").value="7000000";
 field("socialInsurance").value="1000000";
 field("acknowledgedExclusions").checked=true;
 Object.defineProperty(file,"files",{configurable:true,value:[
   syntheticRasterFile("synthetic-cancel-in-flight.png","image/png",1024)
 ]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 holdRecognizer=true;
 releaseRecognition=null;
 const cancelBefore=recognized;
 scan.click();
 for(let i=0;i<100&&!releaseRecognition;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(recognized,cancelBefore+1);
 const finishCancelled=releaseRecognition;
 releaseRecognition=null;
 Object.defineProperty(file,"files",{configurable:true,value:[]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(calc().className,"result hold");
 holdRecognizer=false;
 finishCancelled();
 for(let i=0;i<100&&scan.disabled;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(scan.disabled,false);
 assert.equal(recognized,cancelBefore+1,
   "cancellation must stop after the currently running OCR recognition");
 assert.equal(transfer.disabled,true);
 assert.equal(check.disabled,true);
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(calc().className,"result hold");
 // Recognition failure must never display raw worker errors or permit
 // transfer, even if a previous scan succeeded. Init rejection is tested
 // in a separate document because its worker teardown cannot be verified.
 for(const stage of ["OCR_WORKER_RECOGNIZE"]){
   // Each independent fault fixture restores its own original factory.
   const stageFactory=win.Tesseract.createWorker;
   form.reset();field("year").value="2026";
   Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-worker-stage.png")]});
   file.dispatchEvent(new win.Event("change",{bubbles:true}));
   let stops=0;
   win.Tesseract.createWorker=async()=>{
     return {recognize:async()=>{throw Error("SYNTHETIC_PRIVATE_WORKER_TEXT");},terminate:async()=>{stops++;}};
   };
   try{
     scan.click();
     for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
     assert.equal(scan.disabled,false);
     assert.equal(transfer.disabled,true);assert.equal(check.disabled,true);
     assert.equal(field("salaryGross").value,"");
     assert.match(doc.getElementById("slipReview").textContent,new RegExp("処理区分："+stage));
     assert.doesNotMatch(doc.getElementById("slipReview").textContent,/SYNTHETIC_PRIVATE_WORKER_TEXT/);
     assert.equal(stops,1);
   }finally{win.Tesseract.createWorker=stageFactory;}
 }
 assert.equal(win.Tesseract.createWorker,baselineWorkerFactory,"normal fault tests must restore the original factory");
 // A reread with no file AFTER a completed transfer must invalidate
 // the old source. It must not resurrect an estimate when exclusions are
 // checked again. A reset intentionally restores normal manual input.
 form.reset();
 field("year").value="2026";
 Object.defineProperty(file,"files",{configurable:true,value:[
   syntheticRasterFile("synthetic-before-empty-retry.png","image/png",1024)
 ]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 scan.click();
 for(let i=0;i<100&&scan.disabled;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(scan.disabled,false);
 assert.equal(transfer.disabled,false);
 check.checked=true;
 transfer.click();
 assert.equal(form.dataset.ocrYear,"2026");
 assert.equal(field("salaryGross").value,"7000000");
 Object.defineProperty(file,"files",{configurable:true,value:[]});
 field("acknowledgedExclusions").checked=true;
 assert.equal(calc().className,"result");
 scan.click(); // no file: invalid retry
 assert.equal(scan.disabled,false);
 assert.equal(form.dataset.ocrYear,undefined);
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(field("salaryGross").value,"");
 assert.equal(field("socialInsurance").value,"");
 assert.equal(field("salaryIncomeReference").value,"");
 assert.equal(field("deductionsReference").value,"");
 assert.equal(field("acknowledgedExclusions").checked,false);
 assert.equal(transfer.disabled,true);
 assert.equal(check.disabled,true);
 field("salaryGross").value="7000000";
 field("socialInsurance").value="1000000";
 field("acknowledgedExclusions").checked=true;
 assert.equal(calc().className,"result hold");
 assert.doesNotMatch(calc().textContent,/109,000円/);
 form.reset();
 field("year").value="2026";
 field("salaryGross").value="7000000";
 field("socialInsurance").value="1000000";
 field("acknowledgedExclusions").checked=true;
 assert.equal(form.dataset.ocrReviewPending,undefined);
 assert.equal(calc().className,"result",
   "explicit reset may return to regular manual input");
 // A file picker can issue cancel but no change. Reject old candidates.
 Object.defineProperty(file,"files",{configurable:true,value:[
   syntheticRasterFile("synthetic-cancel-event.png","image/png",1024)
 ]});
 file.dispatchEvent(new win.Event("change",{bubbles:true}));
 scan.click();
 for(let i=0;i<100&&scan.disabled;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(scan.disabled,false);
 assert.equal(transfer.disabled,false);
 assert.equal(check.disabled,false);
 check.checked=true;
 file.dispatchEvent(new win.Event("cancel",{bubbles:true}));
 assert.equal(transfer.disabled,true);
 assert.equal(check.checked,false);
 assert.equal(check.disabled,true);
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(calc().className,"result hold");
 assert.doesNotMatch(doc.getElementById("slipReview").textContent,
   /項目候補を抽出しました/);
 // Without change, the still-selected file can be reread, but consent
 // must be explicitly renewed for the fresh candidate.
 const beforeCancelRetry=recognized;
 scan.click();
 for(let i=0;i<100&&scan.disabled;i++)
   await new Promise(resolve=>setImmediate(resolve));
 assert.equal(scan.disabled,false);
 assert.equal(recognized,beforeCancelRetry+2);
 assert.equal(transfer.disabled,false);
 assert.equal(check.checked,false);
 check.checked=true;
 transfer.click();
 assert.equal(form.dataset.ocrYear,"2026");
 assert.equal(field("salaryGross").value,"7000000");
 Object.defineProperty(file,"files",{configurable:true,value:[]});
 file.dispatchEvent(new win.Event("cancel",{bubbles:true}));
 assert.equal(form.dataset.ocrYear,undefined);
 assert.equal(form.dataset.ocrReviewPending,"true");
 assert.equal(field("salaryGross").value,"");
 assert.equal(field("socialInsurance").value,"");
 assert.equal(transfer.disabled,true);
 // No source and no file: cancel must not break a purely manual entry.
 form.reset();
 field("year").value="2026";
 field("salaryGross").value="7000000";
 field("socialInsurance").value="1000000";
 field("acknowledgedExclusions").checked=true;
 file.dispatchEvent(new win.Event("cancel",{bubbles:true}));
 assert.equal(form.dataset.ocrReviewPending,undefined);
 assert.equal(field("salaryGross").value,"7000000");
 assert.equal(field("acknowledgedExclusions").checked,true);
 assert.equal(calc().className,"result");
 // Force the faint-print route with synthetic OCR only. The two normalized
 // reads agree, but the untouched source disagrees: no transfer or approval.
 // In a second explicit attempt all three agree and confirmation is required.
 const originalQuality=win.FurusatoImageQuality.assessCanvas;
 const originalRectify=win.FurusatoPerspective.tryRectify;
 const originalDeskew=win.FurusatoPerspective.tryDeskew;
 const originalWorker=win.Tesseract.createWorker;
 const originalContext=win.HTMLCanvasElement.prototype.getContext;
 let reads=0,draws=0,rawConflict=true;
 win.FurusatoImageQuality.assessCanvas=()=>({status:"REVIEW",warnings:["IMAGE_FAINT_BRIGHT_PRINT"]});
 win.FurusatoPerspective.tryRectify=()=>({status:"UNCHANGED"});
 win.FurusatoPerspective.tryDeskew=()=>({status:"UNCHANGED"});
 win.HTMLCanvasElement.prototype.getContext=function(...args){
   const ctx=originalContext.apply(this,args);
   ctx.drawImage=()=>{draws++;};
   return ctx;
 };
 win.Tesseract.createWorker=async()=>({
   recognize:async()=>{
     const index=reads++%3;
     return {data:{text:index===0&&rawConflict?text.replace("7,000,000","7,100,000"):text}};
   },
   terminate:async()=>{}
 });
 try{
   form.reset();field("year").value="2026";
   Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-faint.png")]});
   file.dispatchEvent(new win.Event("change",{bubbles:true}));
   scan.click();
   for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
   assert.equal(scan.disabled,false);assert.equal(reads,3);
   // Decode draws once; enhanced contrast draws once. No additional faint
   // normalization redraw, no perspective/deskew, no region plan.
   assert.equal(draws,2);
   assert.equal(transfer.disabled,true);assert.equal(check.disabled,true);
   assert.match(doc.getElementById("slipReview").textContent,/薄い印字の補正前後の読み取り結果が一致しません/);
   assert.equal(field("salaryGross").value,"");
   rawConflict=false;scan.click();
   for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
   assert.equal(scan.disabled,false);assert.equal(reads,6);assert.equal(draws,4);
   assert.equal(transfer.disabled,false);assert.equal(check.disabled,false);assert.equal(check.checked,false);
   transfer.click();assert.equal(field("salaryGross").value,"");
   check.checked=true;transfer.click();assert.equal(field("salaryGross").value,"7000000");
 }finally{
   win.FurusatoImageQuality.assessCanvas=originalQuality;
   win.FurusatoPerspective.tryRectify=originalRectify;
   win.FurusatoPerspective.tryDeskew=originalDeskew;
   win.Tesseract.createWorker=originalWorker;
   win.HTMLCanvasElement.prototype.getContext=originalContext;
 }
 // v7 can reject with a string or Error and throw a duplicate error
 // through its default handler. Verify that only fixed diagnostics reach
 // the user, including exact matching (not private text with a prefix).
 {
   const factory=win.Tesseract.createWorker;
   const failures=[
    ["Error: Error attempting to read image.","OCR_WORKER_RECOGNIZE_IMAGE_READ"],
    [Error("Error attempting to read image."),"OCR_WORKER_RECOGNIZE_IMAGE_READ"],
    [Error("File could not be read! Code=4"),"OCR_WORKER_RECOGNIZE_FILE_READ"],
    [Object.assign(Error("PRIVATE_RUNTIME_SENTINEL"),{name:"RuntimeError"}),"OCR_WORKER_RECOGNIZE_RUNTIME"],
    ["RuntimeError: PRIVATE_RUNTIME_SENTINEL","OCR_WORKER_RECOGNIZE_RUNTIME"],
    ["RuntimeError: memory access out of bounds PRIVATE_SENTINEL","OCR_WORKER_RECOGNIZE_WASM_MEMORY","WASM_BOUNDS"],
    [Error("out of bounds memory access PRIVATE_SENTINEL"),"OCR_WORKER_RECOGNIZE_WASM_MEMORY","WASM_BOUNDS"],
    ["RuntimeError: out of memory PRIVATE_SENTINEL","OCR_WORKER_RECOGNIZE_WASM_MEMORY","WASM_OOM"],
    ["Error: Aborted(OOM) PRIVATE_SENTINEL","OCR_WORKER_RECOGNIZE_WASM_MEMORY","WASM_OOM"],
    ["Error: Cannot enlarge memory arrays PRIVATE_SENTINEL","OCR_WORKER_RECOGNIZE_WASM_MEMORY","WASM_GROWTH_DENIED"],
    ["RuntimeError: unreachable PRIVATE_SENTINEL","OCR_WORKER_RECOGNIZE_WASM_TRAP"],
    ["123456","OCR_WORKER_RECOGNIZE_WASM_EXCEPTION"],
    [123456,"OCR_WORKER_RECOGNIZE_WASM_EXCEPTION"],
    ["TypeError: PRIVATE_SENTINEL","OCR_WORKER_RECOGNIZE_JS_TYPE"],
    ["RangeError: PRIVATE_SENTINEL","OCR_WORKER_RECOGNIZE_JS_RANGE"],
    ["Error attempting to read image. PRIVATE_SENTINEL","OCR_WORKER_RECOGNIZE"]
   ];
   for(const [failure,code,detail] of failures){
     let stops=0;
     win.Tesseract.createWorker=async(_lang,_oem,options)=>{
       assert.equal(typeof options.errorHandler,"function");
       return {recognize:async()=>{options.errorHandler("PRIVATE_DUPLICATE_SENTINEL");throw failure;},terminate:async()=>{stops++;}};
     };
     try{
       form.reset();field("year").value="2026";
       Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-reject-code.png")]});
       file.dispatchEvent(new win.Event("change",{bubbles:true}));
       scan.click();
       for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
       assert.equal(scan.disabled,false);assert.equal(stops,1);
       assert.equal(transfer.disabled,true);assert.equal(check.disabled,true);
       assert.equal(field("salaryGross").value,"");
       const message=doc.getElementById("slipReview").textContent;
       assert.ok(message.includes("処理区分："+code+"）"),"Expected fixed diagnostic "+code+" / "+(detail??"NONE"));
       assert.equal(doc.getElementById("slipReview").dataset.ocrMemoryDetail,detail);
       assert.doesNotMatch(doc.getElementById("slipReview").outerHTML,/PRIVATE_/);
       if(["OCR_WORKER_RECOGNIZE_WASM_MEMORY","OCR_WORKER_RECOGNIZE_WASM_TRAP","OCR_WORKER_RECOGNIZE_WASM_EXCEPTION","OCR_WORKER_RECOGNIZE_RUNTIME"].includes(code)){
         assert.match(message,/ページを再読み込み/);
         assert.doesNotMatch(message,/撮影し直す/);
       }
       assert.doesNotMatch(message,/PRIVATE_|Error attempting|File could not/);
     }finally{win.Tesseract.createWorker=factory;}
   }
 }
 // A normal or enhanced read rejection must fail closed, with a fixed
 // phase code. A subsequent explicit scan clears the old diagnostic.
 {
   const factory=win.Tesseract.createWorker;
   const getContext=win.HTMLCanvasElement.prototype.getContext;
   for(const [rejectAt,phase] of [[1,"ORIGINAL"],[2,"ENHANCED"]]){
     let reads=0,stops=0;
     const enhancements=[];
     win.HTMLCanvasElement.prototype.getContext=function(...args){
       const canvas=this;
       const context=getContext.apply(canvas,args);
       const putImageData=context.putImageData;
       context.putImageData=function(pixels,x,y){
         enhancements.push({canvas,width:canvas.width,height:canvas.height,x,y,bytes:pixels.data.length});
         return putImageData.call(this,pixels,x,y);
       };
       return context;
     };
     win.Tesseract.createWorker=async()=>({
       recognize:async()=>{if(++reads===rejectAt)throw Error("PRIVATE_PHASE_SENTINEL");return {data:{text}};},
       terminate:async()=>{stops++;}
     });
     try{
       form.reset();field("year").value="2026";
       Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-phase.png")]});
       file.dispatchEvent(new win.Event("change",{bubbles:true}));
       scan.click();
       for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
       assert.equal(scan.disabled,false);assert.equal(reads,rejectAt);assert.equal(stops,1);
       if(rejectAt===1){
         assert.deepEqual(enhancements,[],"Do not allocate/write enhanced pixels after original OCR failure");
       }else{
         // The enhancement is now four bounded writes to one canvas.
         // Check complete coverage, no overlap, no resize and unchanged
         // failure semantics rather than assuming one putImageData call.
         assert.equal(new Set(enhancements.map(e=>e.canvas)).size,1);
         assert.deepEqual(enhancements.map(({width,height,x,y,bytes})=>[width,height,x,y,bytes]),[
           [1200,800,0,0,1200*256*4],
           [1200,800,0,256,1200*256*4],
           [1200,800,0,512,1200*256*4],
           [1200,800,0,768,1200*32*4]
         ]);
       }
       assert.equal(transfer.disabled,true);assert.equal(check.disabled,true);
       assert.equal(field("salaryGross").value,"");
       const report=doc.getElementById("slipReview");
       assert.equal(report.dataset.ocrFailurePhase,phase);
       assert.doesNotMatch(report.textContent,/PRIVATE_PHASE_SENTINEL/);
       win.Tesseract.createWorker=factory;
       scan.click();
       for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
       assert.equal(scan.disabled,false);assert.equal(report.dataset.ocrFailurePhase,undefined);
       assert.equal(transfer.disabled,false);assert.equal(check.checked,false);
     }finally{
       win.Tesseract.createWorker=factory;
       win.HTMLCanvasElement.prototype.getContext=getContext;
     }
   }
 }
 // Invalid canvas encoding must stop before recognition. Test null,
 // wrong MIME, corrupt signature and mismatched PNG dimensions.
 {
   const originalEncode=win.HTMLCanvasElement.prototype.toBlob;
   const originalFactory=win.Tesseract.createWorker;
   let calls=0,stops=0;
   win.Tesseract.createWorker=async()=>({
    recognize:async()=>{calls++;return {data:{text}};},
    terminate:async()=>{stops++;}
   });
   try{
    const encoders=[
     cb=>cb(null),
     cb=>cb({type:"image/jpeg",size:33,arrayBuffer:async()=>new win.ArrayBuffer(33)}),
     cb=>cb({type:"image/png",size:33,arrayBuffer:async()=>new win.ArrayBuffer(33)}),
     cb=>{const data=new win.Uint8Array(33);data.set([137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82]);cb({type:"image/png",size:33,arrayBuffer:async()=>data.buffer});}
    ];
    for(const encode of encoders){
     win.HTMLCanvasElement.prototype.toBlob=encode;
     form.reset();field("year").value="2026";
     Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-encode-failure.png")]});
     file.dispatchEvent(new win.Event("change",{bubbles:true}));scan.click();
     for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
     assert.equal(scan.disabled,false);
     assert.equal(calls,0);assert.equal(transfer.disabled,true);assert.equal(check.disabled,true);
     assert.match(doc.getElementById("slipReview").textContent,/OCR_WORKER_RECOGNIZE_ENCODE/);
     assert.equal(doc.getElementById("slipReview").dataset.ocrFailurePhase,"ORIGINAL");
    }
    assert.equal(stops,4);
    // Cancel while the PNG callback is pending; the late bytes must not
    // enter the already stopped worker.
    let deliver;
    win.HTMLCanvasElement.prototype.toBlob=function(cb,mime){originalEncode.call(this,blob=>{deliver=()=>cb(blob);},mime);};
    form.reset();field("year").value="2026";
    Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-encode-cancel.png")]});
    file.dispatchEvent(new win.Event("change",{bubbles:true}));scan.click();
    for(let i=0;i<100&&!deliver;i++)await new Promise(resolve=>setImmediate(resolve));
    assert.equal(typeof deliver,"function");
    // Snapshot the valid header before the cancellation releases canvas.
    const pending=deliver;
    Object.defineProperty(file,"files",{configurable:true,value:[]});
    file.dispatchEvent(new win.Event("change",{bubbles:true}));
    for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setImmediate(resolve));
    assert.equal(scan.disabled,false);assert.equal(stops,5);
    pending();await new Promise(resolve=>setImmediate(resolve));
    assert.equal(calls,0);assert.equal(transfer.disabled,true);assert.equal(check.disabled,true);
   }finally{
    win.HTMLCanvasElement.prototype.toBlob=originalEncode;
    win.Tesseract.createWorker=originalFactory;
   }
 }
 // Accelerate only the production watchdog timers. A recognize promise
 // that never resolves must fail closed, release the worker exactly once,
 // and refuse another worker until a fresh page. A late reply is ignored.
 const originalTimer=win.setTimeout.bind(win),savedFactory=win.Tesseract.createWorker;
 let timedWorkers=0,timedStops=0,lateReply;
 win.setTimeout=(fn,ms,...args)=>originalTimer(fn,ms===45000?5:ms,...args);
 win.Tesseract.createWorker=async()=>{
   timedWorkers++;
   return {recognize:()=>new Promise(resolve=>{lateReply=resolve;}),terminate:async()=>{timedStops++;}};
 };
 try{
   form.reset();field("year").value="2026";
   Object.defineProperty(file,"files",{configurable:true,value:[syntheticRasterFile("synthetic-watchdog.png")]});
   file.dispatchEvent(new win.Event("change",{bubbles:true}));
   scan.click();
   for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setTimeout(resolve,2));
   assert.equal(scan.disabled,false);assert.equal(timedWorkers,1);assert.equal(timedStops,1);
   assert.match(doc.getElementById("slipReview").textContent,/OCR_WORKER_RECOGNIZE_TIMEOUT/);
   assert.equal(transfer.disabled,true);assert.equal(check.disabled,true);
   assert.equal(field("salaryGross").value,"");
   lateReply({data:{text}});
   await new Promise(resolve=>setImmediate(resolve));
   assert.equal(transfer.disabled,true);
   scan.click();
   for(let i=0;i<100&&scan.disabled;i++)await new Promise(resolve=>setTimeout(resolve,2));
   assert.equal(scan.disabled,false);assert.equal(timedWorkers,1);assert.equal(timedStops,1);
   assert.equal(transfer.disabled,true);
   assert.match(doc.getElementById("slipReview").textContent,/ページを再読み込み/);
 }finally{win.setTimeout=originalTimer;win.Tesseract.createWorker=savedFactory;}
 assert.equal(networkAttempts,0);
 dom.window.close();
 console.log("PUBLIC_OCR_MANUAL_TRANSFER_DOM_PASS; synthetic; no network; not accuracy proof");
}
main().then(()=>main("termination")).then(()=>main("init-callback")).then(()=>main("init-rejection")).catch(error=>{console.error(error);process.exitCode=1;});
