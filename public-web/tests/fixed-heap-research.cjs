"use strict";
// Disposable CI research only. Development candidate is fixed 256 MiB; no deployment.
// Change only the memory section in BOTH embedded and standalone WASM,
// update only those two manifest entries, restore even on failure.
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {createHash}=require("node:crypto"),{spawnSync}=require("node:child_process");
const {memorySection}=require("../scripts/fixed-ocr-memory.cjs");
const digest=b=>createHash("sha256").update(b).digest("hex");
const root=path.resolve(__dirname,"..");
const binaryRel="dist/vendor/tesseract/core/tesseract-core-lstm.wasm";
const loaderRel=binaryRel+".js";
function variant(loader,wasm,targetPages){
 assert.ok([2048,4096].includes(targetPages));
 const m=memorySection(wasm);
 assert.ok([2048,4096].includes(m.min)&&m.min===m.max);
 assert.notEqual(m.min,targetPages);
 assert.ok(WebAssembly.validate(wasm));
 const matches=[...loader.matchAll(/AGFzbQEAAAA[A-Za-z0-9+/]+={0,2}/g)];
 assert.equal(matches.length,1);
 assert.ok(Buffer.from(matches[0][0],"base64").equals(wasm));
 // One bounded non-shared memory; both supported limits use two-byte LEB128.
 const high=targetPages/128;
 const section=Buffer.from([5,6,1,1,128,high,128,high]);
 const changed=Buffer.concat([wasm.subarray(0,m.start),section,wasm.subarray(m.end)]);
 const n=memorySection(changed);
 assert.deepEqual([n.min,n.max],[targetPages,targetPages]);
 assert.ok(WebAssembly.validate(changed));
 assert.ok(wasm.subarray(0,m.start).equals(changed.subarray(0,n.start)));
 assert.ok(wasm.subarray(m.end).equals(changed.subarray(n.end)));
 return {wasm:changed,loader:loader.replace(matches[0][0],changed.toString("base64"))};
}
function manifestFor(original,changes){
 const m=JSON.parse(original);
 assert.equal(m.schema,"furusato-mobile-synthetic-package/v1");
 assert.equal(m.syntheticOnly,true);assert.equal(m.release,"HOLD");
 for(const [rel,old,next] of changes){
  const hits=m.files.filter(x=>x.path===rel);
  assert.equal(hits.length,1);
  assert.equal(hits[0].size,old.length);assert.equal(hits[0].sha256,digest(old));
  hits[0].size=next.length;hits[0].sha256=digest(next);
 }
 return JSON.stringify(m,null,2)+"\n";
}
function selfTest(){
 const wasm=Buffer.from("0061736d010000000506010180108010","hex");
 const loader="const b='"+wasm.toString("base64")+"';";
 const out=variant(loader,wasm,4096);
 const reversed=variant(out.loader,out.wasm,2048);
 assert.ok(reversed.wasm.equals(wasm));assert.equal(reversed.loader,loader);
 assert.throws(()=>variant(loader,wasm,8192));
 assert.deepEqual([memorySection(out.wasm).min,memorySection(out.wasm).max],[4096,4096]);
 assert.throws(()=>variant(out.loader,out.wasm,4096));
 assert.throws(()=>variant(loader+" "+loader,wasm,4096));
 assert.throws(()=>variant(loader,out.wasm,2048));
 const m={schema:"furusato-mobile-synthetic-package/v1",syntheticOnly:true,release:"HOLD",files:[
  {path:binaryRel,size:wasm.length,sha256:digest(wasm)},
  {path:"other",size:1,sha256:"x"}]};
 const updated=JSON.parse(manifestFor(JSON.stringify(m),[[binaryRel,wasm,out.wasm]]));
 assert.equal(updated.files[0].sha256,digest(out.wasm));
 assert.deepEqual(updated.files[1],m.files[1]);
 assert.throws(()=>manifestFor(JSON.stringify(m),[[binaryRel,out.wasm,wasm]]));
 console.log("FIXED_HEAP_RESEARCH_SELF_TEST_PASS");
}
function verify(){
 const p=spawnSync(process.execPath,[path.join(root,"scripts/verify-mobile-package.cjs"),"--verify-ci"],{stdio:"inherit"});
 assert.ifError(p.error);assert.equal(p.status,0);
}
const suites=Object.freeze({format:"test-webkit-format-candidates.cjs",mobile:"test-mobile-auto.cjs",remote:"test-remote-mobile-qa.cjs"});
function resolveSuite(name){
 assert.ok(Object.hasOwn(suites,name),"Invalid fixed heap research suite");
 return suites[name];
}
// Verify the actual JSC options in Playwright's browser stderr, not just
// requested environment values. No raw process paths/options are logged.
function fastMemoryEvidence(stderr){
 const names=["useWasmFastMemory","useWasmIPInt","useBBQJIT","useOMGJIT"];
 const values=Object.fromEntries(names.map(n=>[n,new Set()]));
 for(const line of stderr.split(/\r?\n/)){
  if(!line.includes("pw:browser")||!line.includes("][err]"))continue;
  const match=/\b(useWasmFastMemory|useWasmIPInt|useBBQJIT|useOMGJIT)=(true|false)(?=\s|$)/.exec(line);
  if(match)values[match[1]].add(match[2]==="true");
 }
 return Object.fromEntries(names.map(n=>[n,values[n].size===1?[...values[n]][0]:null]));
}
function verifiedFastMemory(options,mode){
 return ["on","off"].includes(mode)&&options.useWasmFastMemory===(mode==="on")&&
  options.useWasmIPInt===true&&options.useBBQJIT===true&&options.useOMGJIT===true;
}
function run(){
 assert.equal(process.platform,"linux");assert.equal(process.env.GITHUB_ACTIONS,"true");
 assert.equal(process.env.GITHUB_REPOSITORY,"tanaka456jp/Furusato_nouzei");
 assert.equal(process.env.GITHUB_EVENT_NAME,"pull_request");
 const arm=process.env.FORMAT_HEAP_ARM;
 assert.ok(["fixed-128","fixed-256"].includes(arm));
 const suite=process.env.FORMAT_HEAP_SUITE;
 const target=resolveSuite(suite);
 const fast=process.env.FORMAT_HEAP_FAST_MEMORY||"baseline";
 assert.ok(["baseline","on","off"].includes(fast));
 if(fast!=="baseline")assert.equal(arm,"fixed-256");
 verify();
 const b=path.join(root,binaryRel),l=path.join(root,loaderRel),m=path.join(root,"MOBILE_QA_MANIFEST.json");
 const wb=fs.readFileSync(b),lb=fs.readFileSync(l),mb=fs.readFileSync(m);
 const source=memorySection(wb);
 assert.deepEqual([source.min,source.max],[4096,4096]);
 const candidate=variant(lb.toString("utf8"),wb,2048);
 const next=arm==="fixed-128"?[[binaryRel,wb,candidate.wasm],[loaderRel,lb,Buffer.from(candidate.loader)]]:[];
 try{
  if(next.length){
   const manifest=manifestFor(mb.toString("utf8"),next);
   for(const [rel,,value] of next)fs.writeFileSync(path.join(root,rel),value);
   fs.writeFileSync(m,manifest);
  }
  verify();
  const hash=digest(fs.readFileSync(l));
  console.log(JSON.stringify({schema:"web-fixed-heap-research/v1",arm,suite,initialMiB:arm==="fixed-256"?256:128,maximumMiB:arm==="fixed-256"?256:128,buildSha:process.env.GITHUB_SHA,loaderSha256:hash,release:"HOLD"}));
  const env={...process.env,FURUSATO_BROWSER_CHANNEL:"webkit",FURUSATO_WEBKIT_FRESH_BROWSER:"0",FURUSATO_WEBKIT_CASE_MEMORY_RESEARCH:"1",FURUSATO_WEBKIT_MOBILE_MEMORY_RESEARCH:"1",FURUSATO_WEBKIT_EXPECTED_CORE_SHA256:hash};
  for(const n of ["useWasmFastMemory","useWasmIPInt","useWasmLLInt","useBBQJIT","useOMGJIT"])delete env["JSC_"+n];
  if(fast!=="baseline"){
   env.DEBUG="pw:browser";env.DEBUG_COLORS="0";env.JSC_dumpOptions="2";
   env.JSC_useWasmFastMemory=fast==="on"?"true":"false";
  }
  const p=spawnSync(process.execPath,[path.join(__dirname,target)],{
   stdio:fast==="baseline"?"inherit":["ignore","pipe","pipe"],
   encoding:"utf8",maxBuffer:32*1024*1024,timeout:1200000,killSignal:"SIGKILL",env});
  if(fast!=="baseline"){
   process.stdout.write(p.stdout??"");
   const stderr=p.stderr??"",options=fastMemoryEvidence(stderr),verified=verifiedFastMemory(options,fast);
   process.stderr.write(stderr.split(/\r?\n/).filter(line=>!line.includes("pw:browser")).join("\n"));
   console.log(JSON.stringify({schema:"web-fixed-heap-fast-memory-research/v1",arm,suite,fast,options,verified,exitCode:p.status,loaderSha256:hash,buildSha:process.env.GITHUB_SHA,release:"HOLD"}));
   assert.equal(verified,true,"JSC fast-memory research setting not verified");
  }
  assert.ifError(p.error);assert.equal(p.status,0,"Fixed heap research arm failed");
 }finally{
  if(next.length){fs.writeFileSync(b,wb);fs.writeFileSync(l,lb);fs.writeFileSync(m,mb);}
  verify();
 }
}
selfTest();
assert.equal(resolveSuite("format"),"test-webkit-format-candidates.cjs");
assert.equal(resolveSuite("mobile"),"test-mobile-auto.cjs");
assert.equal(resolveSuite("remote"),"test-remote-mobile-qa.cjs");
for(const bad of [undefined,"constructor","__proto__","../test.js",""])assert.throws(()=>resolveSuite(bad));
const optionLines=["useWasmFastMemory=false","useWasmIPInt=true","useBBQJIT=true","useOMGJIT=true"].map(v=>"pw:browser [pid=123][err] "+v+" (default: true)");
assert.equal(verifiedFastMemory(fastMemoryEvidence(optionLines.join("\n")),"off"),true);
assert.equal(verifiedFastMemory(fastMemoryEvidence(optionLines.join("\n")),"on"),false);
assert.equal(verifiedFastMemory(fastMemoryEvidence([...optionLines,"pw:browser [pid=456][err] useWasmFastMemory=true"].join("\n")),"off"),false);
assert.equal(verifiedFastMemory(fastMemoryEvidence(optionLines.slice(1).join("\n")),"off"),false);
assert.equal(verifiedFastMemory(fastMemoryEvidence(optionLines.map(s=>s.replace("pw:browser ","")).join("\n")),"off"),false);
console.log("FIXED_HEAP_FAST_MEMORY_OPTIONS_SELF_TEST_PASS");
if(process.argv[2]!=="--self-test")run();
