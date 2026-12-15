"use strict";
/* Real form state, mocked OCR text and geometry; never real sources. */
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path");
const {JSDOM}=require("../../gas/node_modules/jsdom");
const dir=path.join(__dirname,"..","dist");
const html=fs.readFileSync(path.join(dir,"index.html"),"utf8");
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

const doc=new JSDOM(html,{url:"https://local-review.invalid/",runScripts:"outside-only"});
const win=doc.window,dom=win.document;
function evaluate(name){win.eval(fs.readFileSync(path.join(dir,name),"utf8"));}
let external=0,calls=0,closed=0,recheckWrong=false,roiCalls=0,separateMode=false,separateConflict=false,gridMode=false,gridNumericMode=false,gridReadIndex=0,gridParameters=0,gridHeaderMode=false,gridHeaderConflict=false,gridLabelMode=false,gridLabelConflict=false,gridSocialBlank=false;
win.fetch=()=>{external++;throw Error("REMOTE_REQUEST_FORBIDDEN");};
win.createImageBitmap=async()=>({width:1200,height:800,close(){}});
const gridDraws=[],lineDraws=[];let lineParameters=0;
// Track the actual backing canvases used for full-page PNG encoding.
// The test never relies on garbage collection or machine memory counters.
let encodedCanvases=[],checkEarlyRelease=false,earlyReleaseChecks=0;
let stripeWrites=[];
function assertEarlyRelease(){
 if(!checkEarlyRelease)return;
 assert.ok(encodedCanvases.length>=3);
 const [source,enhanced]=encodedCanvases;
 assert.notEqual(source,enhanced);
 assert.ok(source.width>0&&source.height>0,"original must remain available for crops");
 assert.equal(enhanced.width,0,"unused enhanced canvas must be released before crop OCR");
 assert.equal(enhanced.height,0);
 earlyReleaseChecks++;
}
win.HTMLCanvasElement.prototype.getContext=function(){
 const canvas=this;
 return {fillStyle:"white",fillRect(){},drawImage(...args){
  if(gridNumericMode&&args.length===9)gridDraws.push({source:args[0],width:canvas.width,height:canvas.height});
  if(!gridMode&&!separateMode&&args.length===9)lineDraws.push({width:canvas.width,height:canvas.height,args:args.slice(1)});
 },
  getImageData(x,y,w,h){
   if(checkEarlyRelease)assert.ok(w*h<=1000000,"contrast must bound the temporary RGBA copy");
   return {data:new Uint8ClampedArray((w||this.canvas?.width||1200)*(h||this.canvas?.height||800)*4),width:w,height:h};
  },putImageData(pixels,x,y){
   if(checkEarlyRelease)stripeWrites.push([pixels.width,pixels.height,x,y]);
  }};
};
// Fake PNG header only; the recognition engine itself is mocked.
 win.HTMLCanvasElement.prototype.toBlob=function(callback,mime){
   assert.equal(mime,"image/png");
   encodedCanvases.push(this);
   const bytes=new win.Uint8Array(33);
   bytes.set([137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82]);
   const view=new win.DataView(bytes.buffer);
   view.setUint32(16,this.width);view.setUint32(20,this.height);
   callback({type:"image/png",size:bytes.length,arrayBuffer:async()=>bytes.buffer});
 };
const lines=[
 ["salaryGross","支払金額","7,000,000円"],
 ["salaryIncomeReference","給与所得控除後の金額","5,200,000円"],
 ["deductionsReference","所得控除の額の合計額","1,670,000円"],
 ["socialInsurance","社会保険料等の金額","1,000,000円"]
];
const full="令和8年分 給与所得の源泉徴収票\n"+
  lines.map(row=>row[1]+" "+row[2]).join("\n");
const blocks=[{paragraphs:[{lines:lines.map((row,i)=>({
 text:row[1]+" "+row[2],
 bbox:{x0:80,y0:115+160*i,x1:770,y1:155+160*i}
}))}]}];

const tableText="令和8年分 給与所得の源泉徴収票\n支払金額\n給与所得控除後の金額\n所得控除の額の合計額\n源泉徴収税額\n7,000,000円\n5,200,000円\n1,670,000円\n285,800円\n社会保険料等の金額\n生命保険料の控除額\n1,000,000円";
function tableBlocks(){
 const line=(text,x0,y0,x1,y1)=>({text,bbox:{x0,y0,x1,y1}});
 return [{paragraphs:[{lines:[
  line("支払金額",90,200,230,224),
  line("給与所得控除後の金額",320,200,500,224),
  line("所得控除の額の合計額",590,200,770,224),
  line("源泉徴収税額",880,200,1020,224),
  line("7,000,000円",140,240,235,260),
  line("5,200,000円",385,240,480,260),
  line("1,670,000円",655,240,750,260),
  line("285,800円",905,240,995,260),
  line("社会保険料等の金額",100,400,250,424),
  line("生命保険料の控除額",365,400,520,424),
  line("1,000,000円",150,440,245,460)
 ]}]}];
}
win.FurusatoImageQuality={assessCanvas:()=>({status:"REVIEW"})};
evaluate("ocr-perspective.js");
const deskewModel=win.FurusatoPerspective;
let deskewMock=false,faintMock=false,rectifyMock=false,rawOverride=null,rawRead=false;
let rawCanvas=null,correctedCanvas=null,rawLifetimeChecks=0;
let withheldText="285,800円",withheldCrop=null,withheldSecond=null;
win.FurusatoPerspective={tryRectify:input=>{
 rawCanvas=input;correctedCanvas=null;
 if(!rectifyMock)return {status:"UNVERIFIED",canvas:null};
 correctedCanvas=dom.createElement("canvas");correctedCanvas.width=1200;correctedCanvas.height=800;
 return {status:"APPLIED",canvas:correctedCanvas};
 },
 deskewConsistent:deskewModel.deskewConsistent,
 tryDeskew:()=>{if(!deskewMock)return {status:"UNVERIFIED",canvas:null};
 const canvas=dom.createElement("canvas");canvas.width=1200;canvas.height=800;return {status:"APPLIED",canvas};}};
win.Tesseract={OEM:{LSTM_ONLY:1},createWorker:async()=>{
 roiCalls=0;rawRead=false;encodedCanvases=[];
 if(rectifyMock){
  assert.equal(rawCanvas.width,0);assert.equal(rawCanvas.height,0);
  assert.ok(correctedCanvas.width>0&&correctedCanvas.height>0);
  rawLifetimeChecks++;
 }else if(deskewMock||faintMock){
  assert.ok(rawCanvas.width>0&&rawCanvas.height>0,"raw veto source must survive worker initialization");
 }
 return {setParameters:async params=>{
  if(!gridMode){
   assert.equal(separateMode,false,"separate-cell mode must not change parameters");
   assert.equal(params.tessedit_pageseg_mode,"7");
   assert.equal(params.tessedit_char_whitelist,"");
   lineParameters++;return;
  }
  assert.equal(params.tessedit_pageseg_mode,gridHeaderMode&&gridParameters===2?"13":"7");
  assert.equal(params.tessedit_char_whitelist,gridHeaderMode&&gridParameters>=2?"":"0123456789,.-");
  gridParameters++;
 },recognize:async(_image,options,output)=>{
  assert.ok(_image instanceof win.Uint8Array);
  assert.equal(_image[0],137);
  calls++;
  if((deskewMock||faintMock)&&!rawRead){
   assert.equal(encodedCanvases.at(-1),rawCanvas);
   assert.ok(rawCanvas.width>0&&rawCanvas.height>0,"raw veto must encode original pixels");
   rawRead=true;return {data:{text:rawOverride??full,confidence:95}};
  }
  if((deskewMock||faintMock)&&rawRead&&output?.blocks){
   assert.equal(rawCanvas.width,0);assert.equal(rawCanvas.height,0);
   assert.notEqual(encodedCanvases.at(-1),rawCanvas);
   assert.ok(encodedCanvases.at(-1).width>0&&encodedCanvases.at(-1).height>0);
   rawLifetimeChecks++;
  }
  if(gridMode){
   if(gridLabelMode&&gridReadIndex>=13){
    const idx=gridReadIndex++-13;
    const headings=["支払金額","給与所得控除後の金額(調整控除後)","所得控除の額の合計額","社会保険料等の金額"];
    return {data:{text:gridLabelConflict&&idx===3?"社会保険料等の金客":headings[idx],confidence:95}};
   }
   if(gridHeaderMode&&gridReadIndex>=10){
    const idx=gridReadIndex++;
    return {data:{text:idx===10?"給与所得の源泉徴収票":gridHeaderConflict&&idx===12?"令和|7|年分":"令和|8|年分",confidence:95}};
   }
   if(gridNumericMode&&gridReadIndex++>=2){
    const idx=(gridReadIndex-3)%4;
    return {data:{text:gridSocialBlank&&idx===3?"":lines[idx][2].replace("円",""),confidence:95}};
   }
   return {data:{text:"令和8年分 給与所得の源泉徴収票",confidence:90}};
  }
  if(separateMode){
   if(output?.blocks){
    const geometry=tableBlocks();
    if(separateConflict&&roiCalls===1)geometry[0].paragraphs[0].lines[4].text="7,100,000円";
    geometry[0].paragraphs[0].lines[7].text=roiCalls===1&&withheldSecond!==null?withheldSecond:withheldText;
    roiCalls++;
    return {data:{text:tableText,blocks:geometry,confidence:95}};
   }
   const idx=roiCalls-2;roiCalls++;
   if(idx===0)assertEarlyRelease();
   const value=idx===4?(withheldCrop??withheldText):lines[idx]?.[2];
   return {data:{text:recheckWrong&&idx===2?"1,970,000円":value,confidence:94}};
  }
  if(output?.blocks)return {data:{text:full,confidence:95,get blocks(){
   if(checkEarlyRelease)assert.equal(roiCalls,0,"original geometry must be processed before enhanced recognition");
   return blocks;
  }}};
  // Immediately following global full OCR is the enhanced whole-page read.
  if(roiCalls===0){
   roiCalls++;
   return {data:{text:full,confidence:96}};
  }
  const idx=roiCalls-1;
  roiCalls++;
  if(idx===0)assertEarlyRelease();
  let value=lines[idx]?.[1]+" "+lines[idx]?.[2];
  if(recheckWrong&&idx===2)value="所得控除の額の合計額 1,970,000円";
  return {data:{text:value,confidence:94}};
 },terminate:async()=>{closed++;}};
}};
for(const name of ["engine.js","app.js","ocr-review.js","pdf-gcodes.js","ocr-regions.js","ocr-image-header.js","ocr.js"])
 evaluate(name);
const form=dom.getElementById("calculator");
const input=dom.getElementById("slipFile");
const scan=dom.getElementById("slipScan");
const transfer=dom.getElementById("slipTransfer");
function file(name){
 Object.defineProperty(input,"files",{configurable:true,
  value:[syntheticRasterFile(name,"image/png",4096)]});
 input.dispatchEvent(new win.Event("change",{bubbles:true}));
}
async function run(){
 scan.click();
 for(let i=0;i<250&&scan.disabled;i++)
  await new Promise(resolve=>setImmediate(resolve));
 assert.equal(scan.disabled,false);
}
async function main(){
 // Image quality and ambiguous framing must veto even an OCR mock that
 // would otherwise return a fully matching slip.
 const assess=win.FurusatoImageQuality.assessCanvas,rectify=win.FurusatoPerspective.tryRectify;
 for(const [reason,expected] of [["IMAGE_TOO_DARK",/暗すぎます/],["IMAGE_BLANK_OR_LOW_CONTRAST",/コントラスト不足/],["IMAGE_ALPHA_UNSUPPORTED",/透過部分/]]){
  win.FurusatoImageQuality.assessCanvas=()=>({status:"HOLD",reasons:[reason]});
  file("quality-block.png");await run();assert.equal(calls,0);assert.equal(transfer.disabled,true);
  assert.match(dom.getElementById("slipReview").textContent,expected);
  assert.equal(form.elements.namedItem("salaryGross").value,"");assert.equal(dom.getElementById("result").hidden,true);
 }
 win.FurusatoImageQuality.assessCanvas=assess;
 win.FurusatoPerspective.tryRectify=()=>({status:"AMBIGUOUS_PAGE",canvas:null,autoApproved:false});
 file("multiple-regions.png");await run();assert.equal(calls,0);
 assert.equal(transfer.disabled,true);assert.equal(dom.getElementById("slipConfirm").disabled,true);
 assert.match(dom.getElementById("slipReview").textContent,/複数の大きな明るい領域/);
 assert.equal(dom.getElementById("result").hidden,true);
 win.FurusatoPerspective.tryRectify=rectify;
 checkEarlyRelease=true;
 file("first.png");
 await run();
 assert.equal(earlyReleaseChecks,1);
 assert.deepEqual(stripeWrites,[[1200,256,0,0],[1200,256,0,256],[1200,256,0,512],[1200,32,0,768]],"every original row is transformed once without resizing");
 checkEarlyRelease=false;
 assert.equal(calls,6,"two whole-page and four region rereads");
 assert.equal(lineParameters,1);
 assert.equal(lineDraws.length,4);
 for(const draw of lineDraws){
  const [, ,w,h,x,y,dw,dh]=draw.args;
  assert.equal(x,20);assert.equal(y,20);
  assert.equal(dw,w);assert.equal(dh,h);
  assert.equal(draw.width,w+40);assert.equal(draw.height,h+40);
 }
 assert.equal(closed,1);
 assert.equal(transfer.disabled,false,"corroborated is still manually gated");
 assert.equal(form.elements.namedItem("salaryGross").value,"");
 transfer.click();
 assert.equal(form.elements.namedItem("salaryGross").value,"");
 file("second.png");
 recheckWrong=true;
 const before=calls;
 await run();
 assert.equal(calls-before,6);
 assert.equal(lineParameters,2);
 assert.equal(transfer.disabled,true,"mismatched field reread must disable transfer");
 assert.match(dom.getElementById("slipReview").textContent,/HOLD|保留|停止/);
 assert.equal(dom.getElementById("slipReview").textContent.includes("1,970,000"),false);
 // The separate rectification canvas needs no untouched-source OCR.
 // Release only its superseded source before worker startup.
 recheckWrong=false;rectifyMock=true;
 file("rectified-source-lifetime.png");const rectifiedBefore=calls,lifetimeBefore=rawLifetimeChecks;await run();
 assert.equal(calls-rectifiedBefore,6);assert.equal(rawLifetimeChecks-lifetimeBefore,1);
 assert.equal(transfer.disabled,false);assert.equal(correctedCanvas.width,0);
 assert.equal(form.elements.namedItem("salaryGross").value,"");
 assert.equal(dom.getElementById("slipConfirm").checked,false);
 rectifyMock=false;
 // A deskew candidate must agree with observed untouched-source evidence.
 deskewMock=true;
 for(const [raw,accepted] of [[full,true],[full.replace("7,000,000","7,100,000"),false],[full.replace("令和8年","令和7年"),false]]){
  rawOverride=raw;file("deskew.png");const start=calls;await run();
  assert.equal(calls-start,7);assert.equal(transfer.disabled,!accepted);
  assert.equal(form.elements.namedItem("salaryGross").value,"");
  assert.equal(dom.getElementById("slipConfirm").checked,false);
  assert.equal(dom.getElementById("result").hidden,true);
  if(!accepted)assert.equal(dom.getElementById("slipReview").textContent.includes("7,100,000"),false);
 }
 assert.equal(rawLifetimeChecks-lifetimeBefore,4);
 deskewMock=false;rawOverride=null;
 // Faint normalization requires an untouched read too. Even when both
 // normalized passes and all four region reads agree, raw contradictions veto.
 faintMock=true;
 win.FurusatoImageQuality.assessCanvas=()=>({status:"REVIEW",warnings:["IMAGE_FAINT_BRIGHT_PRINT"]});
 win.FurusatoImageQuality.faintGray=()=>128;
 for(const [raw,accepted] of [
  [full,true],
  [full.replace("7,000,000","7,100,000"),false],
  [full.replace("令和8年","令和7年"),false],
  [full+"\n令和7年分",false],
  [full+"\n支払金額 7,000,000円",false],
  [full.replace("1,670,000","1.670.000"),false],
  [full+"\n退職所得の源泉徴収票",false]
 ]){
  rawOverride=raw;file("faint-veto.png");const start=calls,stopped=closed;await run();
  assert.equal(calls-start,7);assert.equal(closed-stopped,1);
  assert.equal(transfer.disabled,!accepted);
  assert.equal(dom.getElementById("slipConfirm").disabled,!accepted);
  assert.equal(dom.getElementById("slipConfirm").checked,false);
  assert.equal(form.elements.namedItem("salaryGross").value,"");
  assert.equal(dom.getElementById("result").hidden,true);
  if(!accepted)assert.equal(dom.getElementById("slipReview").textContent.includes("7,100,000"),false);
 }
 assert.ok(rawLifetimeChecks-lifetimeBefore>4);
 faintMock=false;rawOverride=null;
 win.FurusatoImageQuality.assessCanvas=assess;
 delete win.FurusatoImageQuality.faintGray;
 separateMode=true;recheckWrong=false;
 checkEarlyRelease=true;
 file("separate.png");
 const sepBefore=calls;
 await run();
 assert.equal(earlyReleaseChecks,2);
 checkEarlyRelease=false;
 assert.equal(calls-sepBefore,7);
 assert.match(dom.getElementById("slipReview").textContent,/源泉徴収税額（画像・原票年）：285,800円/);
 assert.equal(transfer.disabled,false);
 assert.equal(form.elements.namedItem("salaryGross").value,"");
 assert.equal(dom.getElementById("slipConfirm").checked,false);
 transfer.click();
 assert.equal(form.elements.namedItem("salaryGross").value,"");
 separateConflict=true;
 file("separate-disagree.png");
 const badBefore=calls;
 await run();
 assert.equal(calls-badBefore,2);
 assert.equal(transfer.disabled,true);
 assert.equal(dom.getElementById("slipReview").textContent.includes("7,100,000"),false);
 separateConflict=false;recheckWrong=true;
 file("separate-crop-disagree.png");
 const cropBefore=calls;
 await run();
 assert.equal(calls-cropBefore,6);
 assert.equal(transfer.disabled,true);
 assert.equal(dom.getElementById("slipReview").textContent.includes("1,970,000"),false);
 recheckWrong=false;
 // Optional tax mismatch must not invalidate the four corroborated fields.
 for(const [original,second,crop,want,reads] of [
  ["0",null,null,"0",7],["123,400円",null,"123,401円",null,7],
  ["123,400円","123,401円",null,null,6],["",null,null,null,6]
 ]){
  withheldText=original;withheldSecond=second;withheldCrop=crop;
  file("synthetic-withheld.png");const before=calls;await run();
  assert.equal(calls-before,reads);
  assert.equal(transfer.disabled,false);
  const report=dom.getElementById("slipReview").textContent;
  assert.equal(report.includes("源泉徴収税額（画像・原票年）"),want!==null);
  assert.equal(dom.getElementById("slipConfirm").checked,false);
  if(want!==null){
   dom.getElementById("slipConfirm").checked=true;
   dom.getElementById("slipConfirm").dispatchEvent(new win.Event("change",{bubbles:true}));
   transfer.click();
   assert.equal(form.dataset.ocrSourceWithheld,want);
   assert.equal(form.elements.namedItem("settlementWithheld").value,"");
   assert.equal(form.elements.namedItem("settlementReviewed").checked,false);
   assert.match(dom.getElementById("settlementSourceHint").textContent,/原票（2026年分）の源泉徴収税額候補/);
  }
  // A source change must clear the former candidate, even if the next
  // optional amount is absent or rejected.
  else assert.equal(form.dataset.ocrSourceWithheld,undefined);
 }
 withheldText="285,800円";withheldSecond=null;withheldCrop=null;
 // Mock only the positive geometry diagnosis. A matching ruled table
 // without verified monetary values must never be promoted to transfer.
 gridMode=true;separateMode=false;
 let probes=0;
 const originalPlan=win.FurusatoOcrRegions.planGridCanvas;
 win.FurusatoOcrRegions.planGridCanvas=()=>{probes++;return {status:"LAYOUT_ONLY",layoutLocated:true,eligibleForManualTransfer:false,rectangles:[]};};
 file("grid-only.png");
 const gridBefore=calls;
 await run();
 assert.equal(calls-gridBefore,2);
 assert.equal(probes,1);
 assert.equal(transfer.disabled,true);
 assert.equal(dom.getElementById("slipConfirm").disabled,true);
 assert.equal(form.elements.namedItem("salaryGross").value,"");
 assert.match(dom.getElementById("slipReview").textContent,/罫線配置は一致しましたが/);
 assert.equal(dom.getElementById("result").hidden,true);
 // All four digit-only results agree across both crops, but the
 // underlying full-page read remains incomplete: NO positive transfer.
 gridNumericMode=true;gridReadIndex=0;
 win.FurusatoOcrRegions.planGridCanvas=()=>({status:"LAYOUT_ONLY",layoutLocated:true,
  eligibleForManualTransfer:false,gridSpan:1080,rectangles:lines.map(([key],i)=>({key,left:80+i*120,top:120,width:100,height:28}))});
 file("grid-digits-only.png");
 const numericBefore=calls;
 await run();
 assert.equal(calls-numericBefore,10);
 assert.equal(gridParameters,1);
 assert.equal(gridDraws.length,8);
 for(let i=0;i<7;i++){
  assert.equal(gridDraws[i].width,340);
  assert.equal(gridDraws[i].height,124);
 }
 assert.equal(gridDraws[7].width,240);
 assert.equal(gridDraws[7].height,96);
 assert.equal(gridDraws[7].source,gridDraws[3].source);
 assert.notEqual(gridDraws[4].source,gridDraws[0].source);
 assert.equal(transfer.disabled,true);
 assert.equal(dom.getElementById("slipConfirm").disabled,true);
 assert.equal(form.elements.namedItem("salaryGross").value,"");
 assert.match(dom.getElementById("slipReview").textContent,/4欄中4欄で2回の認識結果が一致/);
 assert.equal(dom.getElementById("slipReview").textContent.includes("7,000,000"),false);
 assert.equal(dom.getElementById("result").hidden,true);
 gridHeaderMode=true;
 const numericPlan=win.FurusatoOcrRegions.planGridCanvas;
 win.FurusatoOcrRegions.planGridCanvas=()=>({...numericPlan(),headerRectangles:[
  {key:"title",left:180,top:30,width:200,height:30,scale:3},
  {key:"year",left:80,top:30,width:90,height:30,scale:5},
  {key:"yearCheck",left:80,top:30,width:90,height:30,scale:3}
 ]});
 for(const conflict of [false,true]){
  gridHeaderConflict=conflict;gridReadIndex=0;gridParameters=1;
  file("grid-header-"+conflict+".png");
  const before=calls;
  await run();
  assert.equal(calls-before,13);
  assert.equal(gridParameters,4);
  assert.equal(transfer.disabled,true);
  assert.equal(dom.getElementById("slipConfirm").disabled,true);
  assert.equal(form.elements.namedItem("salaryGross").value,"");
  assert.equal(dom.getElementById("result").hidden,true);
  assert.match(dom.getElementById("slipReview").textContent,conflict?/年分の不一致/:/表題・所得年の部分読取：一致/);
 }
 // Positive grid route requires ALL FOUR exact labels, even with
 // matching header and digit crops. No transfer without the fresh checkbox.
 gridLabelMode=true;gridHeaderConflict=false;
 const headerPlan=win.FurusatoOcrRegions.planGridCanvas;
 win.FurusatoOcrRegions.planGridCanvas=()=>({...headerPlan(),labelRectangles:lines.map(([key],i)=>({key,left:80+i*120,top:90,width:100,height:20,scale:2}))});
 for(const conflict of [true,false]){
  gridLabelConflict=conflict;gridReadIndex=0;gridParameters=1;
  file("grid-label-"+conflict+".png");const before=calls;await run();
  assert.equal(calls-before,17);
  assert.equal(transfer.disabled,conflict);
  assert.equal(form.elements.namedItem("salaryGross").value,"");
  assert.equal(dom.getElementById("slipConfirm").checked,false);
  assert.equal(dom.getElementById("result").hidden,true);
  if(conflict){assert.equal(dom.getElementById("slipReview").textContent.includes("7,000,000"),false);}
  else{
   transfer.click();
   assert.equal(form.elements.namedItem("salaryGross").value,"");
   dom.getElementById("slipConfirm").checked=true;
   dom.getElementById("slipConfirm").dispatchEvent(new win.Event("change",{bubbles:true}));
   transfer.click();
   assert.equal(form.elements.namedItem("salaryGross").value,"7000000");
   assert.equal(form.elements.namedItem("acknowledgedExclusions").checked,false);
   assert.equal(dom.getElementById("result").hidden,true);
  }
 }
 // Two absent social reads preserve the other amounts but require TWO actions.
 gridSocialBlank=true;gridLabelConflict=false;gridReadIndex=0;gridParameters=1;
 file("grid-social-blank.png");await run();
 assert.equal(transfer.disabled,true);
 assert.equal(dom.getElementById("slipConfirm").disabled,true);
 assert.match(dom.getElementById("slipReview").textContent,/未取得（0円未確定）/);
 assert.match(dom.getElementById("slipReview").textContent,/7,000,000/);
 const blankButton=dom.getElementById("slipConfirmSocialZero");assert.ok(blankButton);
 blankButton.click();
 assert.equal(dom.getElementById("slipConfirm").checked,false);
 assert.equal(transfer.disabled,false);
 transfer.click();
 assert.equal(form.dataset.ocrReviewPending,"true");
 dom.getElementById("slipConfirm").checked=true;
 dom.getElementById("slipConfirm").dispatchEvent(new win.Event("change",{bubbles:true}));
 transfer.click();
 assert.equal(form.elements.namedItem("socialInsurance").value,"0");
 assert.equal(form.elements.namedItem("acknowledgedExclusions").checked,false);
 assert.equal(dom.getElementById("result").hidden,true);
 win.FurusatoOcrRegions.planGridCanvas=originalPlan;
 // Isolate bilingual dispatch: Japanese whole pages stay PNG,
 // English crops use bounded P6; a failed crop cannot be reused.
 const regionApi=win.FurusatoOcrRegions;
 const plan={status:"READY",fields:lines.map(([key],i)=>({key,raw:"123",left:80+i*120,top:120,width:100,height:28}))};
 regionApi.planSeparate=()=>({status:"HOLD"});
 regionApi.planBilingual=()=>plan;
 regionApi.agreeBilingual=()=>true;
 let failEnglish=false,failSwitch=false,invalidCrop=false,englishReads=0,japaneseReads=0,stops=[],languages=[],switches=[],assessCalls=0;
 regionApi.assessBilingual=(_a,_b,first,second)=>{
  assessCalls++;
  assert.equal(first.length,4);assert.equal(second.length,4);
  return {eligibleForManualTransfer:false};
 };
 win.Tesseract.createWorker=async lang=>{
  languages.push(lang);
  let current=lang;
  return {setParameters:async()=>{},terminate:async()=>{stops.push(lang);},
   reinitialize:async(next,oem)=>{
    switches.push(next);assert.equal(next,"eng");assert.equal(oem,win.Tesseract.OEM.LSTM_ONLY);
    if(failSwitch)throw Error("PRIVATE_SWITCH_SENTINEL");
    current=next;
   },
   recognize:async bytes=>{
    if(current==="jpn"){
     japaneseReads++;assert.equal(bytes[0],137);
     return {data:{text:"令和8年分 給与所得の源泉徴収票",blocks:[]}};
    }
    const read=englishReads++;
    const w=read%8<4?140:240,h=read%8<4?68:96;
    const header=Buffer.from("P6\n"+w+" "+h+"\n255\n");
    assert.deepEqual(Buffer.from(bytes.slice(0,header.length)),header);
    assert.equal(bytes.length,header.length+w*h*3);
    assert.equal(bytes[header.length],255);
    if(failEnglish)throw Error("PRIVATE_CROP_SENTINEL");
    return {data:{text:invalidCrop?"123.0":"123",confidence:95}};
   }};
 };
 file("bilingual-pnm.png");await run();
 assert.deepEqual(languages,["jpn"]);assert.deepEqual(switches,["eng"]);assert.deepEqual(stops,["jpn"]);
 assert.equal(japaneseReads,2);assert.equal(englishReads,8);assert.equal(assessCalls,1);
 assert.equal(transfer.disabled,true);
 failEnglish=true;file("bilingual-pnm-reject.png");await run();
 assert.equal(englishReads,9);assert.equal(assessCalls,1);
 assert.deepEqual(languages,["jpn","jpn"]);assert.deepEqual(switches,["eng","eng"]);assert.deepEqual(stops,["jpn","jpn"]);
 assert.equal(transfer.disabled,true);
 assert.equal(dom.getElementById("slipReview").dataset.ocrFailurePhase,"BILINGUAL_CROP");
 assert.equal(dom.getElementById("slipReview").textContent.includes("PRIVATE_CROP_SENTINEL"),false);
 failEnglish=false;failSwitch=true;
 file("bilingual-switch-reject.png");await run();
 assert.equal(englishReads,9);assert.equal(japaneseReads,6);assert.equal(assessCalls,1);
 assert.deepEqual(languages,["jpn","jpn","jpn"]);
 assert.deepEqual(switches,["eng","eng","eng"]);assert.deepEqual(stops,["jpn","jpn","jpn"]);
 assert.equal(transfer.disabled,true);assert.equal(dom.getElementById("slipConfirm").disabled,true);
 assert.equal(form.elements.namedItem("salaryGross").value,"");
 assert.equal(dom.getElementById("slipReview").dataset.ocrFailurePhase,"ENG_INIT_START");
 assert.match(dom.getElementById("slipReview").textContent,/OCR_WORKER_INIT/);
 assert.equal(dom.getElementById("slipReview").textContent.includes("PRIVATE_SWITCH_SENTINEL"),false);
 // Completed malformed first crop is a content veto. No later crop may
 // execute; all positive paths still require eight successful reads.
 failSwitch=false;invalidCrop=true;
 const beforeVeto=englishReads;
 // The mock checks crop geometry by counter modulo eight; start a new
 // synthetic scan at the first crop, without altering product state.
 englishReads=0;
 file("bilingual-content-veto.png");await run();
 assert.equal(beforeVeto,9);assert.equal(englishReads,1);
 assert.equal(assessCalls,1);assert.equal(transfer.disabled,true);
 assert.equal(dom.getElementById("slipConfirm").disabled,true);
 assert.equal(dom.getElementById("slipReview").dataset.ocrFailurePhase,undefined);
 assert.equal(stops.length,4);
 assert.equal(form.elements.namedItem("salaryGross").value,"");
 console.log("PUBLIC_BILINGUAL_COMPLETED_CROP_EARLY_VETO_PASS");
 assert.equal(external,0);
 doc.window.close();
 console.log("PUBLIC_OCR_FIELD_REREAD_DOM_VETO_PASS; synthetic only; RELEASE_HOLD");
}
main().catch(e=>{console.error(e);process.exitCode=1;});