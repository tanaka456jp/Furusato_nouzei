"use strict";
// Manual QA only: fixed synthetic assets, no arbitrary file picker or text input.
// Uses actual product handlers; does not claim the user's actions passed.
(()=>{
 const $=id=>document.getElementById(id),product=$("qaProduct"),form=$("calculator");
 const inputs=[$("slipFile"),$("batchPdf")],allowedChange=new WeakSet();
 const textControl='input:not([type=checkbox]):not([type=radio]):not([type=file]):not([type=button]):not([type=submit]):not([type=reset]),textarea';
 const lock=()=>{for(const el of product.querySelectorAll(textControl)){el.readOnly=true;el.setAttribute("autocomplete","off");}for(const el of inputs){el.hidden=true;el.inert=true;el.tabIndex=-1;}};
 lock();
 new MutationObserver(lock).observe(product,{childList:true,subtree:true});
 for(const ev of ["dragenter","dragover","drop","paste","beforeinput"]){
  document.addEventListener(ev,e=>{if(ev!=="beforeinput"||e.target.matches?.(textControl)){e.preventDefault();e.stopImmediatePropagation();}},true);
 }
 document.addEventListener("click",e=>{
  if(inputs.includes(e.target)||inputs.some(i=>e.target.closest?.("label")?.contains(i))){e.preventDefault();e.stopImmediatePropagation();}
 },true);
 document.addEventListener("change",e=>{
  if(inputs.includes(e.target)&&!allowedChange.has(e.target)){
   e.stopImmediatePropagation();e.target.value="";
   allowedChange.add(e.target);try{e.target.dispatchEvent(new Event("change",{bubbles:true}));}finally{allowedChange.delete(e.target);}
  }
 },true);
 const ui=document.createElement("section");ui.id="manualQa";ui.className="panel";
 function add(tag,id,label){const el=document.createElement(tag);el.id=id;el.textContent=label;ui.appendChild(el);return el;}
 add("h1","manualTitle","手動検証 M01～M08（架空資料専用）");
 add("p","manualNotice","正式公開ではありません。実原票・実際の金額・個人情報は使用しないでください。固定架空資料だけを選択できます。自由入力の代わりに固定金額変更ボタンを使用します。");
 const status=add("p","manualStatus","準備中");status.setAttribute("role","status");
 const single=add("select","manualSingle",""),batch=add("select","manualBatch","");
 single.setAttribute("aria-label","単票の架空資料");batch.setAttribute("aria-label","一括の架空資料");
 function button(id,label,action){const b=add("button",id,label);b.type="button";b.disabled=true;b.addEventListener("click",action);return b;}
 let generation=[0,0],fixtureMap=new Map(),ready=false;
 function change(input){allowedChange.add(input);try{input.dispatchEvent(new Event("change",{bubbles:true}));}finally{allowedChange.delete(input);}}
 function clear(index){generation[index]++;const input=inputs[index];input.value="";change(input);if(index===1)$("batchClear").click();}
 async function select(index){
  if(!ready)return;
  const key=index?batch.value:single.value,entry=fixtureMap.get(key);
  if(!entry)return;
  // Invalidate the previous product source immediately, before asynchronous
  // fetch/hash verification. Even selecting the same fixture must not expose
  // the old candidate while the next file is being prepared.
  clear(index);
  const token=generation[index];
  status.textContent="架空資料 "+key.slice(0,2)+" 準備中。";
  try{
   const res=await fetch("./"+entry.path,{cache:"no-store",redirect:"error"});
   if(!res.ok)throw Error();
   const type=key.endsWith(".pdf")?"application/pdf":key.endsWith(".jpg")?"image/jpeg":"image/png";
   if(res.headers.get("content-type")!==type)throw Error();
   const bytes=await res.arrayBuffer();
   if(bytes.byteLength!==entry.size||bytes.byteLength>8*1024*1024)throw Error();
   const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
   if(hash!==entry.sha256)throw Error();
   if(token!==generation[index])return;
   const dt=new DataTransfer();dt.items.add(new File([bytes],key,{type}));
   const input=inputs[index];input.files=dt.files;change(input);
   status.textContent="架空資料 "+key.slice(0,2)+" 選択済み。下の製品画面で読取を実行してください。";
  }catch(_){if(token===generation[index]){clear(index);status.textContent="HOLD：架空資料の準備に失敗しました。";}}
 }
 const controls=[
  button("manualLoadSingle","単票を選択",()=>select(0)),
  button("manualClearSingle","単票選択を消去",()=>{clear(0);form.reset();status.textContent="単票消去";}),
  button("manualLoadBatch","一括PDFを選択",()=>select(1)),
  button("manualClearBatch","一括選択を消去",()=>{clear(1);status.textContent="一括消去";}),
  button("manualExample","架空給与700万円・社保100万円を入力",()=>{form.reset();for(const [key,value] of Object.entries({salaryGross:"7000000",socialInsurance:"1000000"})){const el=form.elements.namedItem(key);el.value=value;el.dispatchEvent(new Event("input",{bubbles:true}));}}),
  button("manualChangeGross","架空給与を7000001円へ変更",()=>{const el=form.elements.namedItem("salaryGross");el.value="7000001";el.dispatchEvent(new Event("input",{bubbles:true}));})
 ];
 add("p","manualGuide","M01: 06/08/17を読取。M02: 03を10回。M03: 08読取中に06へ差替え／消去。M04: 19の年分と見込額確認、給与変更。M05: 04/07/18の一括・取消し。M06: 戻る／進む、タブ復帰。M07: 縦横回転・拡大。M08: CSV・印刷。未実施は合格としません。");
 document.body.prepend(ui);
 const review=$("slipReview"),diag=document.createElement("p");
 diag.id="manualOcrDiagnostic";diag.hidden=true;diag.setAttribute("role","status");review.after(diag);
 const phases=new Set(["JPN_INIT_START","JPN_INIT_CORE","JPN_INIT_MODEL","JPN_INIT_API","ENG_INIT_START","ENG_INIT_CORE","ENG_INIT_MODEL","ENG_INIT_API","RAW_VETO","ORIGINAL","ENHANCED","SEPARATE_CROP","FIELD_CROP","BILINGUAL_CROP","GRID_DIGIT","GRID_HEADER","GRID_LABEL"]);
 const stages=new Set(["OCR_WORKER_INIT","OCR_WORKER_INIT_TIMEOUT","OCR_WORKER_RECOGNIZE","OCR_WORKER_RECOGNIZE_IMAGE_READ","OCR_WORKER_RECOGNIZE_FILE_READ","OCR_WORKER_RECOGNIZE_RUNTIME","OCR_WORKER_RECOGNIZE_WASM_MEMORY","OCR_WORKER_RECOGNIZE_WASM_TRAP","OCR_WORKER_RECOGNIZE_WASM_EXCEPTION","OCR_WORKER_RECOGNIZE_JS_TYPE","OCR_WORKER_RECOGNIZE_JS_RANGE","OCR_WORKER_RECOGNIZE_ENCODE","OCR_WORKER_RECOGNIZE_TIMEOUT","OCR_WORKER_PARAMETERS","OCR_WORKER_PARAMETERS_TIMEOUT","OCR_WORKER_TERMINATE","OCR_WORKER_TERMINATE_TIMEOUT"]);
 function showDiagnostic(){
  const stage=(review.querySelector("p")?.textContent||"").match(/処理区分：([A-Z_]+)）/)?.[1],phase=review.dataset.ocrFailurePhase;
  const parts=[stages.has(stage)?stage:null,phases.has(phase)?phase:null].filter(Boolean);
  diag.textContent=parts.length?"検証用診断： "+parts.join(" / "):"";diag.hidden=review.hidden||!parts.length;
 }
 new MutationObserver(showDiagnostic).observe(review,{childList:true,subtree:true,attributes:true,attributeFilter:["hidden","data-ocr-failure-phase"]});
 async function init(){
  try{
   const r=await fetch("./__qa/manual-fixtures.json",{cache:"no-store",redirect:"error"});if(!r.ok)throw Error();
   const entries=await r.json();if(!Array.isArray(entries)||entries.length!==37)throw Error();
   for(const [i,e] of entries.entries()){
    if(!/^__qa\/qa-fixtures\/[0-9]{2}-[A-Za-z0-9_.-]+\.(pdf|png|jpg)$/.test(e.path)||!Number.isSafeInteger(e.size)||e.size<100||e.size>8*1024*1024||! /^[a-f0-9]{64}$/.test(e.sha256))throw Error();
    const name=e.path.split("/").pop(),id=Number(name.slice(0,2));if(id!==i+1||fixtureMap.has(name))throw Error();fixtureMap.set(name,e);
    for(const target of [single,batch]){if(target===batch&&![4,7,18].includes(id))continue;if(target===single&&[7,18].includes(id))continue;const o=document.createElement("option");o.value=name;o.textContent=name;target.appendChild(o);}
   }
   ready=true;controls.forEach(b=>b.disabled=false);
   lock();product.hidden=false;product.removeAttribute("inert");product.removeAttribute("aria-hidden");
   status.textContent="準備完了（架空資料のみ）";
  }catch(_){status.textContent="HOLD：検証環境を準備できません。";}
 }
 window.addEventListener("pagehide",()=>{generation=generation.map(n=>n+1);});
 init();
})();
