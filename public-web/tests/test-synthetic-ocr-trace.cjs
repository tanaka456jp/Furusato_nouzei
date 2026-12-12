"use strict";
const assert=require("node:assert/strict"),vm=require("node:vm");
const {installSyntheticOcrTrace}=require("./synthetic-ocr-trace.cjs");
(async()=>{
 const calls=[],window={};
 const ctx=vm.createContext({window,TextDecoder,Tesseract:{createWorker:async()=>({
  recognize:async image=>{calls.push(image);return {data:{text:"SYNTHETIC"}};},
  reinitialize:async lang=>{if(lang==="bad")throw Error("reject");},
  setParameters:async()=>{}
 })}});
 vm.runInContext("("+installSyntheticOcrTrace.toString()+")()",ctx);
 await vm.runInContext(`(async()=>{
  const w=await Tesseract.createWorker("jpn");
  const b=new Uint8Array(40),p=b.subarray(4,37);
  p.set([137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82]);
  new DataView(p.buffer,p.byteOffset,p.byteLength).setUint32(16,1194);
  new DataView(p.buffer,p.byteOffset,p.byteLength).setUint32(20,1690);
  await w.recognize(p);
  await w.recognize(new Uint8Array(2));
  try{await w.reinitialize("bad")}catch(_){}
  await w.recognize({width:1190,height:1684});
  await w.reinitialize("eng");
  const header="P6\\n2 3\\n255\\n",pnm=new Uint8Array(header.length+18);
  for(let i=0;i<header.length;i++)pnm[i]=header.charCodeAt(i);
  window.__pauseSyntheticEnglish=true;
  const pending=w.recognize(pnm);
  if(!window.__syntheticEnglishStarted)throw Error("cancellation gate not reached");
  window.__releaseSyntheticEnglish();
  await pending;
  await w.recognize(pnm.subarray(0,pnm.length-1));
 })()`,ctx);
 const observed=window.__syntheticOcrTrace.filter(t=>t.kind==="recognize");
 assert.deepEqual(Array.from(observed,t=>[t.width,t.height,t.encoding,t.language]),[
  [1194,1690,"PNG","jpn"],[null,null,"UNKNOWN","jpn"],
  [1190,1684,"CANVAS","jpn"],[2,3,"PNM","eng"],[null,null,"UNKNOWN","eng"]
 ]);
 assert.equal(calls.length,5);
 assert.equal(window.__syntheticOcrTrace.filter(t=>t.kind==="reinitialize").length,1);
 console.log("SYNTHETIC_PHYSICAL_TRACE_BYTE_DIMENSIONS_AND_LANGUAGE_PASS");
})().catch(e=>{console.error(e);process.exitCode=1;});
