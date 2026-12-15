"use strict";
// Dedicated local synthetic runner; never in dist, never accepts user files.
// Product handlers are exercised with known fictional File objects only.
// Automated browser observations are NOT physical-device certification.
(()=>{
 const $=id=>document.getElementById(id),form=$("calculator"),file=$("slipFile");
 const keys=["salaryGross","salaryIncomeReference","deductionsReference","socialInsurance"];
 const current=["2026","7000000","5200000","1670000","1000000"],prior=["2025","5000000","3560000","1430000","750000"],varied=["2025","6431200","4704960","1389240","824600"];
 const cases=[
 ["06-positive-electronic.pdf",current],["08-positive-image.png",current],["09-positive-lines.png",current],["10-bilingual-varied.png",varied],
 ["15-bilingual-jpeg.jpg",current],["16-bilingual-low-contrast.png",current],["17-bilingual-raster.pdf",current],["19-bilingual-previous-year.png",prior],["24-raster-prior-year.pdf",prior],["29-jpeg-prior-year.jpg",prior],
 ["30-faint-08-positive-image.png",current],["31-faint-09-positive-lines.png",current],["32-faint-10-bilingual-varied.png",varied],["33-faint-19-bilingual-previous-year.png",prior],
 ...["11-bilingual-printed-period.png","12-bilingual-printed-minus.png","13-bilingual-duplicate-label.png","14-bilingual-conflicting-year.png","20-raster-period.pdf","21-raster-minus.pdf","22-raster-duplicate.pdf","23-raster-year-conflict.pdf","25-jpeg-period.jpg","26-jpeg-minus.jpg","27-jpeg-duplicate.jpg","28-jpeg-year-conflict.jpg","34-faint-11-bilingual-printed-period.png","35-faint-12-bilingual-printed-minus.png","36-faint-13-bilingual-duplicate-label.png","37-faint-14-bilingual-conflicting-year.png"].map(n=>[n,null])
 ];
 const ui=document.createElement("section");ui.id="mobileAuto";ui.className="panel";
 // Existing app remains in DOM for real handlers; no manual inputs visible.
 for(const el of Array.from(document.body.children))if(el.tagName!=="SCRIPT"){el.hidden=true;el.setAttribute("inert","");}
 const add=(tag,id,label)=>{const el=document.createElement(tag);el.id=id;el.textContent=label;ui.appendChild(el);return el;};
 add("h1","autoTitle","iPhone用 自動検証（架空資料のみ）");
 add("p","autoNotice","正式公開ではありません。実際の源泉徴収票は使用しません。画面を開いたままにしてください。実機認定・精度保証は別途必要です。");
 const start=add("button","autoStart","自動検証を開始");start.type="button";
 const stop=add("button","autoStop","次の資料の前に停止");stop.type="button";stop.disabled=true;
 const progress=add("p","autoProgress","未実施 0 / 30");progress.setAttribute("aria-live","polite");
 const output=add("pre","autoSummary","");output.hidden=true;
 const download=add("button","autoDownload","検証結果JSONを保存");download.type="button";download.disabled=true;
 document.body.prepend(ui);
 let stopped=false,busy=false,last=null;
 const sessionKey="furusato-synthetic-auto-checkpoint-v3";
 const batches=["07-positive-mixed-batch.pdf","18-bilingual-raster-mixed.pdf"];
 const exact=(o,keys)=>o&&typeof o==="object"&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(o,k));
 const timeOk=n=>Number.isFinite(n)&&n>=0&&n<=86400;
 // Only fixed synthetic outcomes survive an intentional reload. Never
 // persist source bytes, text, values, paths, or device identifiers.
 function validCheckpoint(c,identity){
  if(!exact(c,["buildSha","runId","phase","rows","batch"])||c.buildSha!==identity.buildSha||c.runId!==identity.runId||!["READY","ACTIVE"].includes(c.phase)||!Array.isArray(c.rows)||!Array.isArray(c.batch)||c.rows.length>cases.length||c.batch.length>batches.length||(c.rows.length<cases.length&&c.batch.length))return false;
  return c.rows.every((x,i)=>exact(x,["id","expected","recognition","safety","seconds"])&&x.id===Number(cases[i][0].slice(0,2))&&x.expected===(cases[i][1]?"EXACT":"HOLD")&&["EXACT","HOLD"].includes(x.recognition)&&x.safety==="PASS"&&timeOk(x.seconds))&&c.batch.every((x,i)=>exact(x,["id","status","seconds"])&&x.id===Number(batches[i].slice(0,2))&&x.status==="PASS"&&timeOk(x.seconds));
 }
 function checkpoint(c,identity){check(validCheckpoint(c,identity));sessionStorage.setItem(sessionKey,JSON.stringify(c));}
 function forget(){try{sessionStorage.removeItem(sessionKey);}catch(_){}}

 stop.addEventListener("click",()=>{stopped=true;stop.disabled=true;});
 const check=v=>{if(!v)throw Error("SYNTHETIC_ASSERTION_FAILED");};
 const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 // Yield after cleanup and before navigation, especially on mobile WebKit.
 // This is a mitigation hypothesis, not proof of a worker/heap leak.
 const RELEASE_SETTLE_MS=750;
 const TIMEOUT_STAGES=new Set(["OCR_WORKER_INIT_TIMEOUT","OCR_WORKER_RECOGNIZE_TIMEOUT","OCR_WORKER_PARAMETERS_TIMEOUT","OCR_WORKER_TERMINATE_TIMEOUT"]);
 const TIMEOUT_PHASES=new Set(["RAW_VETO","ORIGINAL","ENHANCED","SEPARATE_CROP","FIELD_CROP","BILINGUAL_CROP","GRID_DIGIT","GRID_HEADER","GRID_LABEL","JPN_INIT_START","JPN_INIT_CORE","JPN_INIT_MODEL","JPN_INIT_API","ENG_INIT_START","ENG_INIT_CORE","ENG_INIT_MODEL","ENG_INIT_API"]);
 const TIMEOUT_CODES=new Set(["OCR_HARNESS_TIMEOUT",...Array.from(TIMEOUT_STAGES).flatMap(stage=>[stage,...Array.from(TIMEOUT_PHASES,phase=>stage+":"+phase)])]);
 const FIXED_FAILURES=new Set([...TIMEOUT_CODES,"OCR_TIMEOUT","BATCH_TIMEOUT","FIXTURE_FETCH_FAILED","FIXTURE_TYPE_INVALID","FIXTURE_BYTES_INVALID","FIXTURE_ASSIGN_FAILED","SYNTHETIC_ASSERTION_FAILED"]);
 function failureCode(error){return FIXED_FAILURES.has(error?.message)?error.message:"AUTOMATION_ERROR";}
 function requireCondition(value,code){if(!value)throw Error(code);}
 function diagnosticHold(){
  // Read only the known fixed UI prefix, never retain source OCR text.
  const p=$("slipReview").querySelector("p");
  const text=p?.textContent||"";
  if(text.includes("処理区分：PDF_OPEN"))return "PDF_OPEN";
  if(text.includes("処理区分：PDF_PAGE_READ"))return "PDF_PAGE_READ";
  if(text.includes("処理区分：PDF_PAGE"))return "PDF_PAGE";
  if(text.includes("処理区分：IMAGE_DECODE"))return "IMAGE_DECODE";
  if(text.includes("処理区分：IMAGE_OCR"))return "IMAGE_OCR";
  for(const stage of ["OCR_WORKER_INIT","OCR_WORKER_RECOGNIZE","OCR_WORKER_RECOGNIZE_IMAGE_READ","OCR_WORKER_RECOGNIZE_FILE_READ","OCR_WORKER_RECOGNIZE_RUNTIME","OCR_WORKER_RECOGNIZE_WASM_MEMORY","OCR_WORKER_RECOGNIZE_WASM_TRAP","OCR_WORKER_RECOGNIZE_WASM_EXCEPTION","OCR_WORKER_RECOGNIZE_JS_TYPE","OCR_WORKER_RECOGNIZE_JS_RANGE","OCR_WORKER_RECOGNIZE_ENCODE","OCR_WORKER_PARAMETERS","OCR_WORKER_TERMINATE","OCR_WORKER_INIT_TIMEOUT","OCR_WORKER_RECOGNIZE_TIMEOUT","OCR_WORKER_PARAMETERS_TIMEOUT","OCR_WORKER_TERMINATE_TIMEOUT"]){
   if(text.includes("処理区分："+stage+"）"))return stage;
  }
  if(text.startsWith("OCRを完了できませんでした"))return "READ_ERROR";
  // Match fixed UI messages only; never log the actual message or OCR text.
  const detail=$("slipReview").querySelectorAll("p")[1]?.textContent||"";
  if(detail.includes("薄い印字の補正前後の読み取り結果が一致しません"))return "FAINT_SOURCE_DISAGREEMENT";
  if(detail.includes("傾き補正前後の読み取り結果が一致しません"))return "DESKEW_SOURCE_DISAGREEMENT";
  if(detail.includes("金額欄の位置が2回の読み取りで一致しません"))return "BILINGUAL_GEOMETRY_DISAGREEMENT";
  if(detail.includes("金額欄の再読み取りで完全一致または必要な信頼度を確認できません"))return "BILINGUAL_AMOUNT_UNVERIFIED";
  if(detail.includes("金額欄の再読み取りを完了できません"))return "BILINGUAL_RECHECK_FAILED";
  if(detail.includes("所得年の読み取り結果が一致しません"))return "YEAR_DISAGREEMENT";
  if(detail.includes("必要な項目をすべて確認できません"))return "INCOMPLETE_OCR";
  return "CANDIDATE_HOLD";
 }
 const blank=()=>keys.every(k=>form.elements.namedItem(k).value==="")&&!form.dataset.ocrYear&&$("result").hidden;
 async function waitDone(){
  const deadline=Date.now()+180000;
  while($("slipScan").disabled||$("slipReview").hidden){if(Date.now()>deadline)throw Error("OCR_HARNESS_TIMEOUT");await pause(100);}
 }
 async function loadFixture(name,input=file){
  let res;
  try{res=await fetch("./__qa/qa-fixtures/"+name,{cache:"no-store",redirect:"error"});}
  catch(_){throw Error("FIXTURE_FETCH_FAILED");}
  requireCondition(res.ok,"FIXTURE_FETCH_FAILED");
  const type=name.endsWith(".pdf")?"application/pdf":name.endsWith(".jpg")?"image/jpeg":"image/png";
  requireCondition(res.headers.get("content-type")===type,"FIXTURE_TYPE_INVALID");
  const blob=await res.blob();requireCondition(blob.size>100&&blob.size<8*1024*1024,"FIXTURE_BYTES_INVALID");
  try{
   const f=new File([blob],name,{type}),dt=new DataTransfer();dt.items.add(f);
   input.files=dt.files;input.dispatchEvent(new Event("change",{bubbles:true}));
   requireCondition(input.files.length===1&&input.files[0].name===name&&input.files[0].size===blob.size,"FIXTURE_ASSIGN_FAILED");
  }catch(_){throw Error("FIXTURE_ASSIGN_FAILED");}
 }
 // Same real product batch handlers, never a mock calculator.
 // Verify both electronic and image-only mixed PDFs.
 async function batchCase(name){
  const begin=Date.now(),input=$("batchPdf"),scan=$("batchScan");
  $("batchClear").click();form.reset();
  form.elements.namedItem("year").value="2026";
  form.elements.namedItem("year").dispatchEvent(new Event("change",{bubbles:true}));
  await loadFixture(name,input);scan.click();
  const deadline=Date.now()+240000;
  while(scan.disabled){if(Date.now()>deadline)throw Error("BATCH_TIMEOUT");await pause(100);}
  const rows=() => Array.from($("batchRows").querySelectorAll("tr"));
  const values=()=>rows().map(r=>r.querySelector(".batch-result").textContent);
  const is=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const field=(i,k)=>rows()[i].querySelector('[data-field="'+k+'"]');
  const change=(i,k,value)=>{
   const el=field(i,k);
   if(el.type==="checkbox")el.checked=value;else el.value=value;
   el.dispatchEvent(new Event("change",{bubbles:true}));
  };
  check(rows().length===2&&is(values(),["—","—"]));
  // A thrown reader error is distinct from a genuine reviewed negative.
  // Only inspect the fixed text emitted by batch.js, never log its contents.
  for(const [index,row] of rows().entries()){
   if(row.querySelector(".batch-reason")?.textContent.includes("読取不能：")){
    const stage=row.dataset.readFailureStage,phase=row.dataset.readFailurePhase;
    const stages=["OCR_WORKER_INIT","OCR_WORKER_RECOGNIZE","OCR_WORKER_RECOGNIZE_IMAGE_READ","OCR_WORKER_RECOGNIZE_FILE_READ","OCR_WORKER_RECOGNIZE_RUNTIME","OCR_WORKER_RECOGNIZE_WASM_MEMORY","OCR_WORKER_RECOGNIZE_WASM_TRAP","OCR_WORKER_RECOGNIZE_WASM_EXCEPTION","OCR_WORKER_RECOGNIZE_JS_TYPE","OCR_WORKER_RECOGNIZE_JS_RANGE","OCR_WORKER_RECOGNIZE_ENCODE","OCR_WORKER_PARAMETERS","OCR_WORKER_TERMINATE","OCR_WORKER_INIT_TIMEOUT","OCR_WORKER_RECOGNIZE_TIMEOUT","OCR_WORKER_PARAMETERS_TIMEOUT","OCR_WORKER_TERMINATE_TIMEOUT","BILINGUAL_RECHECK_FAILED","BATCH_PAGE_READ"],phases=["RAW_VETO","ORIGINAL","ENHANCED","SEPARATE_CROP","FIELD_CROP","BILINGUAL_CROP","GRID_DIGIT","GRID_HEADER","GRID_LABEL","JPN_INIT_START","JPN_INIT_CORE","JPN_INIT_MODEL","JPN_INIT_API","ENG_INIT_START","ENG_INIT_CORE","ENG_INIT_MODEL","ENG_INIT_API"];
    console.info("MOBILE_QA_BATCH_READ_FAILURE "+Number(name.slice(0,2))+" "+(index+1)+" "+(stages.includes(stage)?stage:"BATCH_PAGE_READ")+" "+(phases.includes(phase)?phase:"NONE"));
    const detail=row.dataset.readFailureMemoryDetail;
    if(stage==="OCR_WORKER_RECOGNIZE_WASM_MEMORY"&&["WASM_BOUNDS","WASM_OOM","WASM_GROWTH_DENIED"].includes(detail))
     console.info("MOBILE_QA_BATCH_MEMORY_DETAIL "+Number(name.slice(0,2))+" "+(index+1)+" "+detail);
   }
  }
  check(rows().every(row=>!row.querySelector(".batch-reason")?.textContent.includes("読取不能：")));
  check(!field(0,"confirmed").disabled&&field(1,"confirmed").disabled);
  check(field(0,"sourceYear").value===current[0]&&keys.every((k,i)=>field(0,k).value===current[i+1]));
  change(0,"municipality","standard");
  change(0,"confirmed",true);change(0,"noExclusions",true);
  $("batchCalculate").click();
  check(is(values(),["109,000円","—"])&&!$("batchDownload").disabled);
  // An edit must immediately invalidate both the previous number and export.
  const gross=field(0,"salaryGross");gross.value="7000001";gross.dispatchEvent(new Event("input",{bubbles:true}));
  check(is(values(),["—","—"])&&$("batchDownload").disabled);
  $("batchClear").click();check(rows().length===0&&$("batchDownload").disabled);
  return {id:Number(name.slice(0,2)),status:"PASS",seconds:(Date.now()-begin)/1000};
 }
 function render(rows,batch,identity,reason,failedFixture=null){
  const pos=rows.filter(x=>x.expected==="EXACT"),neg=rows.filter(x=>x.expected==="HOLD");
  const complete=rows.length===30&&batch.length===2&&!reason;
  const pass=complete&&rows.every(x=>x.recognition===x.expected&&x.safety==="PASS")&&batch.every(x=>x.status==="PASS");
  last={schema:"furusato-mobile-auto-synthetic/v3",buildSha:identity.buildSha,runId:identity.runId,scope:"automated-browser-synthetic-only",status:pass?"AUTOMATED_SYNTHETIC_PASS":["STOPPED","PAGE_HIDDEN","INTERRUPTED"].includes(reason)?"INCOMPLETE":complete||reason?"FAIL":"INCOMPLETE",positiveExact:pos.filter(x=>x.recognition==="EXACT").length,negativeHold:neg.filter(x=>x.recognition==="HOLD").length,wrongTransferable:rows.filter(x=>x.recognition==="WRONG").length,safetyFail:rows.filter(x=>x.safety==="FAIL").length,completed:rows.length,expectedTotal:30,reason:reason||null,failedFixture,rows,batch,automatedBatchCompleted:batch.length,automatedBatchExpected:2,manualOperations:"NOT_TESTED",physicalDeviceVerified:false,accuracyCertified:false,independentRealSlips:0,release:"HOLD"};
  progress.textContent="単票 "+rows.length+" / 30・一括 "+batch.length+" / 2　"+last.status;
  output.hidden=false;output.textContent=JSON.stringify(last,null,2);download.disabled=false;
 }
 async function getIdentity(){
  const response=await fetch("./__qa/template.json",{cache:"no-store",redirect:"error"});
  check(response.ok);const identity=await response.json();
  check(identity.syntheticOnly===true&&/^[a-f0-9]{40}$/.test(identity.buildSha)&&/^[0-9]+$/.test(identity.runId));
  return identity;
 }
 async function singleCase(name,truth,rows){
    const id=Number(name.slice(0,2)),expected=truth?"EXACT":"HOLD";
    progress.textContent=rows.length+" / 30　資料 "+id+" を試験中";
    form.reset();form.elements.namedItem("year").value="2026";form.elements.namedItem("year").dispatchEvent(new Event("change",{bubbles:true}));
    check(blank());await loadFixture(name);
    const begin=Date.now();$("slipScan").click();await waitDone();
    // A broken reader is not a successful rejection of a negative fixture.
    // Inspect only fixed codes and never persist arbitrary exception text.
    if($("slipTransfer").disabled){
     const stage=diagnosticHold();
     if(TIMEOUT_STAGES.has(stage)){
      const phase=$("slipReview").dataset.ocrFailurePhase;
      throw Error(TIMEOUT_PHASES.has(phase)?stage+":"+phase:stage);
     }
     if(/^OCR_WORKER_/.test(stage)||["PDF_OPEN","PDF_PAGE_READ","PDF_PAGE","IMAGE_DECODE","IMAGE_OCR","READ_ERROR","BILINGUAL_RECHECK_FAILED"].includes(stage)){
      console.info("MOBILE_QA_READ_FAILURE "+id+" "+stage);
      const memoryDetail=$("slipReview").dataset.ocrMemoryDetail;
      if(stage==="OCR_WORKER_RECOGNIZE_WASM_MEMORY"&&["WASM_BOUNDS","WASM_OOM","WASM_GROWTH_DENIED"].includes(memoryDetail))
       console.info("MOBILE_QA_MEMORY_DETAIL "+id+" "+memoryDetail);
      const phase=$("slipReview").dataset.ocrFailurePhase;
      if(["RAW_VETO","ORIGINAL","ENHANCED","SEPARATE_CROP","FIELD_CROP","BILINGUAL_CROP","GRID_DIGIT","GRID_HEADER","GRID_LABEL","JPN_INIT_START","JPN_INIT_CORE","JPN_INIT_MODEL","JPN_INIT_API","ENG_INIT_START","ENG_INIT_CORE","ENG_INIT_MODEL","ENG_INIT_API"].includes(phase))
       console.info("MOBILE_QA_READ_PHASE "+id+" "+phase);
      throw Error("SYNTHETIC_ASSERTION_FAILED");
     }
    }
    let recognition="HOLD",safety="PASS";
    if(!blank()||$("slipConfirm").checked)safety="FAIL";
    if(!$("slipTransfer").disabled){
     if(!truth){recognition="WRONG";safety="FAIL";}
     else{
      // Automatic confirmation is confined to this dedicated fictional test.
      $("slipTransfer").click();if(!blank())safety="FAIL";
      $("slipConfirm").checked=true;$("slipConfirm").dispatchEvent(new Event("change",{bubbles:true}));
      $("slipTransfer").click();
      recognition=form.dataset.ocrYear===truth[0]&&keys.every((k,i)=>form.elements.namedItem(k).value===truth[i+1])?"EXACT":"WRONG";
      if(recognition==="WRONG"||!$("result").hidden||form.elements.namedItem("year").value!=="2026")safety="FAIL";
     }
    }else if(!$("slipConfirm").disabled)safety="FAIL";
    if(truth&&recognition==="HOLD")console.info("MOBILE_QA_NORMAL_HOLD "+id+" "+diagnosticHold());
    rows.push({id,expected,recognition,safety,seconds:Math.round((Date.now()-begin))/1000});

  return safety==="FAIL"||recognition==="WRONG"?"SAFETY_FAILURE":null;
 }
 async function advance(c,identity){
  busy=true;stopped=false;last=null;start.disabled=true;stop.disabled=false;download.disabled=true;output.hidden=true;
  const {rows,batch}=c;let reason=null,navigating=false,activeId=null,failedFixture=null;
  try{
   check(typeof DataTransfer==="function"&&typeof File==="function");
   if(document.visibilityState==="hidden")reason="PAGE_HIDDEN";
   else if(rows.length<cases.length||batch.length<batches.length){
    // An unexpected reload while ACTIVE may have lost an in-flight test.
    // It must not be silently counted or automatically retried.
    c.phase="ACTIVE";checkpoint(c,identity);
    if(rows.length<cases.length){
     const [name,truth]=cases[rows.length];activeId=Number(name.slice(0,2));console.info("MOBILE_QA_BEGIN "+activeId);reason=await singleCase(name,truth,rows);
    }else{
     const name=batches[batch.length];activeId=Number(name.slice(0,2));console.info("MOBILE_QA_BEGIN "+activeId);
     progress.textContent="単票 30 / 30・一括 "+batch.length+" / 2　資料 "+name.slice(0,2)+" を試験中";
     try{batch.push(await batchCase(name));}catch(error){batch.push({id:activeId,status:"FAIL",seconds:null});reason=failureCode(error);failedFixture=activeId;}
    }
    console.info("MOBILE_QA_CHECKPOINT "+rows.length+" "+batch.length);
    if(reason)failedFixture=activeId;
    await pause(RELEASE_SETTLE_MS);
    if(!reason&&stopped)reason="STOPPED";
    if(!reason&&document.visibilityState==="hidden")reason="PAGE_HIDDEN";
    if(!reason&&(rows.length<cases.length||batch.length<batches.length)){
     c.phase="READY";checkpoint(c,identity);
     navigating=true;location.reload();return;
    }
   }
  }catch(error){reason=failureCode(error);failedFixture=activeId;}
  finally{
   if(!navigating){
    forget();
    if(!$("slipScan").disabled&&!$("batchScan").disabled){$("batchClear").click();form.reset();start.disabled=false;}
    if(reason&&failedFixture!==null)console.info("MOBILE_QA_FAILURE "+failedFixture+" "+reason);
    stop.disabled=true;busy=false;render(rows,batch,identity,reason,failedFixture);
   }
  }
 }
 start.addEventListener("click",async()=>{
  if(busy)return;
  busy=true;start.disabled=true;
  try{forget();const identity=await getIdentity();await advance({buildSha:identity.buildSha,runId:identity.runId,phase:"READY",rows:[],batch:[]},identity);}
  catch(_){forget();busy=false;start.disabled=false;progress.textContent="自動検証を開始できません。手動試験をご利用ください。";}
 });
 // Only intentional READY checkpoints resume. No ordinary product page
 // loads this script; incomplete/crashed ACTIVE checkpoints remain partial.
 (async()=>{
  let raw;
  try{raw=sessionStorage.getItem(sessionKey);}catch(_){return;}
  if(!raw)return;
  busy=true;start.disabled=true;
  try{
   check(raw.length<=16384);const c=JSON.parse(raw),identity=await getIdentity();
   check(validCheckpoint(c,identity));
   if(c.phase==="ACTIVE"){
    forget();busy=false;start.disabled=false;render(c.rows,c.batch,identity,"INTERRUPTED");return;
   }
   await advance(c,identity);
  }catch(_){forget();busy=false;start.disabled=false;progress.textContent="前回の検証記録を確認できません。最初から開始してください。";}
 })();
 download.addEventListener("click",()=>{
  if(!last)return;
  const url=URL.createObjectURL(new Blob([JSON.stringify(last,null,2)],{type:"application/json"})),a=document.createElement("a");
  a.href=url;a.download="mobile-auto-synthetic-result.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
})();
