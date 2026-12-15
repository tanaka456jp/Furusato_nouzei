"use strict";

// Compare an unchanged fixed synthetic suite on legacy WPE WebKit.
// Never run with private inputs or reuse a failed run as an acceptance pass.
const assert = require("node:assert/strict");
const {spawnSync} = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const {performance} = require("node:perf_hooks");
const {Script} = require("node:vm");
const {createHash} = require("node:crypto");

const optionNames = ["useBBQJIT", "useOMGJIT", "useWasmIPInt", "useWasmLLInt", "useWasmFastMemory"];

function effectiveOptions(stderr) {
  const options = Object.fromEntries(optionNames.map(name => [name, new Set()]));
  for (const line of stderr.split(/\r?\n/)) {
    if (!line.includes("pw:browser") || !line.includes("][err]")) continue;
    const option = /\b(useBBQJIT|useOMGJIT|useWasmIPInt|useWasmLLInt|useWasmFastMemory)=(true|false)(?=\s|$)/.exec(line);
    if (option) options[option[1]].add(option[2] === "true");
  }
  return Object.fromEntries(optionNames.map(name => {
    const values = [...options[name]];
    return [name, values.length === 1 ? values[0] : null];
  }));
}

function verifiedMode(mode, options) {
  const jits = options.useBBQJIT === true && options.useOMGJIT === true;
  if (["default","memory-reserve","transfer-buffer"].includes(mode)) return jits && options.useWasmIPInt === true;
  if (mode === "without-ipint") return jits && options.useWasmIPInt === false;
  if (mode === "without-omg") return options.useBBQJIT === true && options.useOMGJIT === false && options.useWasmIPInt === true && options.useWasmFastMemory === true;
  if (["fast-memory-control","without-fast-memory","growable-128","fixed-128","capped-128"].includes(mode))
    return jits && options.useWasmIPInt === true && options.useWasmFastMemory === (mode !== "without-fast-memory");
  return options.useBBQJIT === false && options.useOMGJIT === false &&
    (options.useWasmIPInt === true || options.useWasmLLInt === true);
}

function readUnsigned(bytes, offset) {
  let value = 0;
  for (let shift = 0; shift <= 28; shift += 7) {
    assert.ok(offset < bytes.length);
    const byte = bytes[offset++];
    value += (byte & 127) * 2 ** shift;
    if ((byte & 128) === 0) return {value, offset};
  }
  throw Error("Invalid WASM section encoding");
}

function withMemoryReserve(wasm) {
  assert.equal(wasm.subarray(0,8).toString("hex"),"0061736d01000000");
  const patched = Buffer.from(wasm);
  for (let offset = 8; offset < wasm.length;) {
    const id = wasm[offset++];
    const section = readUnsigned(wasm,offset);
    offset = section.offset + section.value;
    assert.ok(offset <= wasm.length);
    if (id !== 5) continue;
    const count = readUnsigned(wasm,section.offset);
    const flags = readUnsigned(wasm,count.offset);
    const minimum = readUnsigned(wasm,flags.offset);
    const maximum = readUnsigned(wasm,minimum.offset);
    assert.deepEqual([count.value,flags.value,minimum.value,maximum.value,maximum.offset],
      [1,1,256,32768,offset],"Expected the pinned LSTM core's nonshared 16 MiB / 2 GiB memory");
    assert.equal(minimum.offset-flags.offset,2);
    // 256 and 1024 pages use the same two LEB128 bytes. The memory
    // declaration changes without modifying code, data, or section sizes.
    patched[flags.offset+1] = 0x08;
    assert.equal(readUnsigned(patched,flags.offset).value,1024);
    assert.ok(WebAssembly.validate(patched));
    return patched;
  }
  throw Error("Pinned LSTM core memory section missing");
}

function encodeUnsigned(value) {
  assert.ok(Number.isSafeInteger(value)&&value>=0&&value<=0xffffffff);
  const bytes=[];
  do {const next=value%128;value=Math.floor(value/128);bytes.push(next|(value?128:0));}while(value);
  return Buffer.from(bytes);
}

// Change only the declared memory section, not instructions or data.
// The capped candidate retains the original 16 MiB minimum; the other
// two candidates start at 128 MiB. Capacity is a hypothesis, not a
// measured universal requirement. Allocation failures must stay FAIL.
function withMemoryLimits(wasm,minimumPages,maximumPages) {
  assert.equal(wasm.subarray(0,8).toString("hex"),"0061736d01000000");
  assert.ok((minimumPages===2048&&[2048,32768].includes(maximumPages))||(minimumPages===256&&maximumPages===2048));
  let result=null;
  for(let offset=8;offset<wasm.length;){
    const start=offset,id=wasm[offset++],section=readUnsigned(wasm,offset);
    offset=section.offset+section.value;
    assert.ok(offset<=wasm.length);
    if(id!==5)continue;
    assert.equal(result,null,"Duplicate memory section");
    const count=readUnsigned(wasm,section.offset),flags=readUnsigned(wasm,count.offset),minimum=readUnsigned(wasm,flags.offset),maximum=readUnsigned(wasm,minimum.offset);
    assert.deepEqual([count.value,flags.value,minimum.value,maximum.value,maximum.offset],[1,1,256,32768,offset],"Expected pinned nonshared memory");
    const body=Buffer.concat([Buffer.from([1,1]),encodeUnsigned(minimumPages),encodeUnsigned(maximumPages)]);
    result=Buffer.concat([wasm.subarray(0,start),Buffer.from([5]),encodeUnsigned(body.length),body,wasm.subarray(offset)]);
  }
  assert.ok(result&&WebAssembly.validate(result),"Memory-only candidate must validate");
  return result;
}

function reserveVariant(mode="memory-reserve") {
  const file = path.join(__dirname,"../dist/vendor/tesseract/core/tesseract-core-lstm.wasm.js");
  const source = fs.readFileSync(file,"utf8");
  const embedded = [...source.matchAll(/AGFzbQEAAAA[A-Za-z0-9+/]+={0,2}/g)];
  assert.equal(embedded.length,1,"Expected one embedded WASM module in the pinned loader");
  const wasm = Buffer.from(embedded[0][0],"base64");
  assert.ok(wasm.equals(fs.readFileSync(file.slice(0,-3))),"Expected the same inline and standalone WASM");
  assert.ok(["memory-reserve","growable-128","fixed-128","capped-128"].includes(mode));
  const changed = (mode==="memory-reserve"?withMemoryReserve(wasm):withMemoryLimits(wasm,mode==="capped-128"?256:2048,["fixed-128","capped-128"].includes(mode)?2048:32768)).toString("base64");
  return {file,source,variant:source.replace(embedded[0][0],changed)};
}

// Research-only wrapper for JS-originated Memory.grow calls. A WASM
// memory.grow instruction does not pass through this wrapper.
function installGrowthTrace(Wasm,emit) {
  const proto=Wasm.Memory.prototype,descriptor=Object.getOwnPropertyDescriptor(proto,"grow");
  if(!descriptor||typeof descriptor.value!=="function")throw Error("GROW_TRACE_UNAVAILABLE");
  const native=descriptor.value;
  function report(kind,before,delta,after) {
    try { emit("FURUSATO_GROW_TRACE "+kind+" "+before+" "+delta+" "+after); } catch (_) {}
  }
  function grow(...args) {
    const before=this.buffer.byteLength/65536,delta=args[0];
    // Emscripten passes a nonnegative integer. Preserve native coercion
    // for every other caller and do not record arbitrary argument values.
    if(!Number.isSafeInteger(delta)||delta<0)return Reflect.apply(native,this,args);
    report("BEGIN",before,delta,before);
    try {
      const previous=Reflect.apply(native,this,args);
      report("OK",before,delta,this.buffer.byteLength/65536);
      return previous;
    } catch(error) {
      report("FAIL",before,delta,this.buffer.byteLength/65536);
      throw error;
    }
  }
  Object.defineProperty(proto,"grow",{...descriptor,value:grow});
  report("READY",0,0,0);
  return ()=>Object.defineProperty(proto,"grow",descriptor);
}
function traceVariant() {
  const file=path.join(__dirname,"../dist/vendor/tesseract/core/tesseract-core-lstm.wasm.js");
  const source=fs.readFileSync(file,"utf8");
  const variant=";("+installGrowthTrace.toString()+")(WebAssembly,s=>console.log(s));\n"+source;
  new Script(variant);
  return {file,source,variant};
}

function sendRecognitionPacket(worker, packet) {
  if (packet.action !== "recognize") {
    worker.postMessage(packet);
    return;
  }
  // loadImage already made this array for the packet. Require its complete
  // backing buffer, so no pre-existing source view is detached.
  const image = packet.payload.image;
  if (!(image instanceof Uint8Array) || image.byteOffset !== 0 ||
      image.byteLength === 0 || image.byteLength !== image.buffer.byteLength)
    throw Error("UNEXPECTED_RECOGNITION_PACKET");
  const buffer = image.buffer;
  worker.postMessage(packet,[buffer]);
  if (buffer.byteLength !== 0) throw Error("RECOGNITION_BUFFER_NOT_TRANSFERRED");
}

function transferVariant() {
  const file = path.join(__dirname,"../dist/vendor/tesseract/tesseract.min.js");
  const source = fs.readFileSync(file,"utf8");
  const call = "r.postMessage(n);";
  assert.equal(source.split(call).length,2,"Expected the pinned Tesseract browser send call");
  const variant = source.replace(call,`(${sendRecognitionPacket.toString()})(r,n);`);
  new Script(variant);
  return {file,source,variant};
}

// Derive a research-only manifest from the already verified original.
// Change exactly the LSTM loader entry; never disable the package verifier.
const researchCorePath="dist/vendor/tesseract/core/tesseract-core-lstm.wasm.js";
const digest=bytes=>createHash("sha256").update(bytes).digest("hex");
function researchManifest(original,source,variant) {
  const m=JSON.parse(original);
  assert.equal(m.schema,"furusato-mobile-synthetic-package/v1");
  assert.equal(m.syntheticOnly,true);assert.equal(m.release,"HOLD");
  const matches=m.files.filter(x=>x.path===researchCorePath);
  assert.equal(matches.length,1);
  assert.equal(matches[0].size,Buffer.byteLength(source));
  assert.equal(matches[0].sha256,digest(source));
  assert.notEqual(digest(source),digest(variant));
  m.files=m.files.map(x=>x.path===researchCorePath?{...x,size:Buffer.byteLength(variant),sha256:digest(variant)}:x);
  return JSON.stringify(m,null,2)+"\n";
}
function verifyResearchPackage(env) {
  const child=spawnSync(process.execPath,[path.join(__dirname,"../scripts/verify-mobile-package.cjs"),"--verify-ci"],{env,encoding:"utf8",timeout:30000});
  assert.equal(child.status,0,"Research package verification failed");
  assert.equal(child.error,undefined);
  assert.match(child.stdout,/MOBILE_SYNTHETIC_PACKAGE_INTEGRITY_PASS/);
}
function researchPlan(event, alternate, reverseMobile=false) {
  assert.ok(event === "push" || event === "pull_request");
  assert.ok(!reverseMobile || alternate === "without-fast-memory");
  // First OMG comparison ran disabled first; repeat with the control first.
  if(alternate==="without-omg")return {suite:"test-mobile-auto.cjs",order:event==="push"?["default","without-omg"]:["without-omg","default"]};
  if(alternate==="memory-trace")return {suite:"test-webkit-format-candidates.cjs",order:["without-fast-memory","default"]};
  // First completed mobile trial used fixed/growable/default. Reverse the
  // trusted push order for a second independent comparison; keep all other
  // suite, option, memory, and integrity checks identical.
  if(alternate==="memory-growth-mobile")return {suite:"test-mobile-auto.cjs",order:event==="push"?["default","growable-128","fixed-128"]:["fixed-128","growable-128","default"]};
  // Four-arm 2x2 comparison: initial size and upper limit independently.
  // Repeat the first verified four-arm comparison in exact reverse order.
  if(alternate==="memory-cap-mobile")return {suite:"test-mobile-auto.cjs",order:event==="push"?["growable-128","default","fixed-128","capped-128"]:["capped-128","fixed-128","default","growable-128"]};
  // Run 47713942302: fixed 128/128 and capped 16/128 both passed the
  // complete format suite, while default 16/2048 trapped. Replicate with
  // the capped arm first and fixed arm last to test order sensitivity.
  // The default gate and all negative-recognition assertions remain intact.
  if(alternate==="memory-cap-format")return {suite:"test-webkit-format-candidates.cjs",order:event==="push"?["capped-128","default","fixed-128"]:["fixed-128","default","capped-128"]};
  if(alternate==="memory-growth")return {suite:"test-webkit-format-candidates.cjs",order:event==="push"?["default","growable-128","fixed-128"]:["fixed-128","growable-128","default"]};
  return {suite:alternate==="interpreter" || reverseMobile ? "test-mobile-auto.cjs" : "test-webkit-format-candidates.cjs",
    order:event==="push" && !reverseMobile ? ["default",alternate] : [alternate,"default"]};
}

// Isolate one of the original four arms in a separate CI container.
// No recognition retry, no skipping cases within an arm, and no production
// asset change. The combined research path remains available.
function isolatedPlan(event,alternate,reverseMobile,arm){
  const plan=researchPlan(event,alternate,reverseMobile);
  if(arm===undefined||arm==="combined")return plan;
  assert.equal(event,"push");
  assert.equal(alternate,"memory-cap-mobile");
  assert.equal(reverseMobile,false);
  assert.ok(plan.order.includes(arm),"Unknown isolated memory arm");
  return {...plan,order:[arm]};
}
function compare(event, env, alternate, reverseMobile=false) {
  assert.equal(process.platform, "linux");
  const {suite,order}=isolatedPlan(event,alternate,reverseMobile,env.FURUSATO_WEBKIT_ISOLATED_ARM);
  const target=path.join(__dirname,suite);
  const trace=alternate==="memory-trace"?traceVariant():null;
  const assets=alternate==="memory-cap-format"?Object.fromEntries(["fixed-128","capped-128"].map(mode=>[mode,reserveVariant(mode)])):
    alternate==="memory-cap-mobile"?Object.fromEntries(["growable-128","fixed-128","capped-128"].map(mode=>[mode,reserveVariant(mode)])):
    ["memory-growth","memory-growth-mobile"].includes(alternate)?Object.fromEntries(["growable-128","fixed-128"].map(mode=>[mode,reserveVariant(mode)])):
    alternate==="memory-reserve"?{[alternate]:reserveVariant()}:
    alternate==="transfer-buffer"?{[alternate]:transferVariant()}:{};
  const mobileGrowth=["memory-growth-mobile","memory-cap-mobile","memory-cap-format"].includes(alternate);
  const verifyMobileCore=mobileGrowth||alternate==="without-omg";
  const manifestPath=path.join(__dirname,"../MOBILE_QA_MANIFEST.json");
  if(verifyMobileCore)verifyResearchPackage(env);
  const originalManifest=mobileGrowth?fs.readFileSync(manifestPath,"utf8"):null;
  let passed = true;
  for (const mode of order) {
    const start = performance.now();
    console.log(JSON.stringify({schema:"web-legacy-wasm-begin/v1",mode,suite,order,buildSha:env.GITHUB_SHA,release:"HOLD"}));
    const childEnv = {...env, DEBUG:"pw:browser", DEBUG_COLORS:"0", JSC_dumpOptions:"2",
      FURUSATO_BROWSER_CHANNEL:"webkit", FURUSATO_WEBKIT_FRESH_BROWSER:"0",
      FURUSATO_WEBKIT_MOBILE_MEMORY_RESEARCH:"1", FURUSATO_WEBKIT_CASE_MEMORY_RESEARCH:"1"};
    for (const name of optionNames) delete childEnv["JSC_" + name];
    if (mode === "interpreter") {
      childEnv.JSC_useBBQJIT = "false";
      childEnv.JSC_useOMGJIT = "false";
    }
    if (mode === "without-ipint") childEnv.JSC_useWasmIPInt = "false";
    if (mode === "without-omg") childEnv.JSC_useOMGJIT = "false";
    if (mode === "without-fast-memory") childEnv.JSC_useWasmFastMemory = "false";
    delete childEnv.FURUSATO_WEBKIT_GROW_TRACE;
    if(trace)childEnv.FURUSATO_WEBKIT_GROW_TRACE="1";
    let child;
    const asset=trace||assets[mode];
    const replaceAsset = !!asset;
    delete childEnv.FURUSATO_WEBKIT_EXPECTED_CORE_SHA256;
    if(verifyMobileCore){
      const bytes=asset?Buffer.from(asset.variant):fs.readFileSync(path.join(__dirname,"../dist/vendor/tesseract/core/tesseract-core-lstm.wasm.js"));
      childEnv.FURUSATO_WEBKIT_EXPECTED_CORE_SHA256=createHash("sha256").update(bytes).digest("hex");
    }
    const revisedManifest=mobileGrowth&&asset?researchManifest(originalManifest,asset.source,asset.variant):null;
    try {
      if (replaceAsset) fs.writeFileSync(asset.file,asset.variant);
      if(revisedManifest!==null)fs.writeFileSync(manifestPath,revisedManifest);
      if(verifyMobileCore)verifyResearchPackage(childEnv);
      child = spawnSync(process.execPath, [target], {
        env:childEnv, encoding:"utf8", timeout:720000, maxBuffer:16*1024*1024, killSignal:"SIGKILL"
      });
    } finally {
      if (replaceAsset) fs.writeFileSync(asset.file,asset.source);
      if(revisedManifest!==null)fs.writeFileSync(manifestPath,originalManifest);
      if(verifyMobileCore)verifyResearchPackage(env);
    }
    const stderr = child.stderr ?? "";
    const options = effectiveOptions(stderr);
    const optionVerified = verifiedMode(mode==="default"&&["without-fast-memory","memory-growth","memory-growth-mobile","memory-cap-mobile","memory-cap-format","memory-trace","without-omg"].includes(alternate)?"fast-memory-control":mode,options);
    process.stdout.write(child.stdout ?? "");
    // Keep the pinned test's failure output. Suppress unrelated browser debug
    // lines (process paths, arguments, and the rest of the option dump).
    process.stderr.write(stderr.split(/\r?\n/).filter(line => !line.includes("pw:browser")).join("\n"));
    const suitePassed = child.status === 0 && !child.error && !child.signal;
    const traceObserved=!trace||/FURUSATO_GROW_TRACE READY 0 0 0/.test(child.stdout??"");
    const servedCoreVerified=!verifyMobileCore||(child.stdout??"").split(/\r?\n/).includes("WEB_MOBILE_RESEARCH_CORE_SHA256 "+childEnv.FURUSATO_WEBKIT_EXPECTED_CORE_SHA256);
    passed = passed && optionVerified && suitePassed && traceObserved && servedCoreVerified;
    console.log(JSON.stringify({schema:"web-legacy-wasm-trial/v1",mode,suite,order,options,optionVerified,traceObserved:trace?traceObserved:null,
      servedCoreVerified:verifyMobileCore?servedCoreVerified:null,
      initialMemoryMiB:["growable-128","fixed-128"].includes(mode)?128:mode==="memory-reserve"?64:16,
      maximumMemoryMiB:["fixed-128","capped-128"].includes(mode)?128:2048,
      imageTransport:mode==="transfer-buffer"?"transfer":"clone",
      status:suitePassed?"PASS":"FAIL",exitCode:child.status,
      processError:child.error?.code ?? null,signal:child.signal,wallMs:Math.round(performance.now()-start),
      buildSha:env.GITHUB_SHA,release:"HOLD"}));
  }
  return passed ? 0 : 1;
}

if (process.argv[2] === "--self-test") {
  const rows = [
    "2026-12-04T09:00:00.000Z pw:browser [pid=123][err]    useBBQJIT=false (default: true)",
    "2026-12-04T09:00:00.000Z pw:browser [pid=123][err]    useOMGJIT=false (default: true)",
    "2026-12-04T09:00:00.000Z pw:browser [pid=123][err]    useWasmIPInt=true",
    "useWasmLLInt=true"
  ];
  assert.deepEqual(effectiveOptions(rows.join("\n")),
    {useBBQJIT:false,useOMGJIT:false,useWasmIPInt:true,useWasmLLInt:null,useWasmFastMemory:null});
  assert.equal(effectiveOptions([...rows,rows[0].replace("=false","=true")].join("\n")).useBBQJIT,null);
  assert.equal(effectiveOptions("").useOMGJIT,null);
  assert.deepEqual(researchPlan("push","without-fast-memory",true),{suite:"test-mobile-auto.cjs",order:["without-fast-memory","default"]});
  assert.deepEqual(researchPlan("push","without-fast-memory"),{suite:"test-webkit-format-candidates.cjs",order:["default","without-fast-memory"]});
  assert.deepEqual(researchPlan("pull_request","without-fast-memory"),{suite:"test-webkit-format-candidates.cjs",order:["without-fast-memory","default"]});
  assert.throws(()=>researchPlan("push","memory-reserve",true));
  const fastLine="pw:browser [pid=123][err] useWasmFastMemory=false (default: true)";
  assert.equal(effectiveOptions(fastLine).useWasmFastMemory,false);
  assert.equal(effectiveOptions(fastLine+"\n"+fastLine.replace("=false","=true")).useWasmFastMemory,null);
  const base={useBBQJIT:true,useOMGJIT:true,useWasmIPInt:true};
  assert.equal(verifiedMode("fast-memory-control",{...base,useWasmFastMemory:true}),true);
  assert.equal(verifiedMode("fast-memory-control",{...base,useWasmFastMemory:null}),false);
  assert.equal(verifiedMode("without-fast-memory",{...base,useWasmFastMemory:false}),true);
  assert.equal(verifiedMode("without-fast-memory",{...base,useWasmFastMemory:true}),false);
  assert.equal(verifiedMode("without-fast-memory",{...base,useWasmFastMemory:false,useBBQJIT:false}),false);
  assert.equal(verifiedMode("default",{useBBQJIT:true,useOMGJIT:true,useWasmIPInt:true}),true);
  assert.equal(verifiedMode("without-ipint",{useBBQJIT:true,useOMGJIT:true,useWasmIPInt:false}),true);
  assert.equal(verifiedMode("without-ipint",{useBBQJIT:true,useOMGJIT:false,useWasmIPInt:false}),false);
  assert.equal(verifiedMode("without-ipint",{useBBQJIT:true,useOMGJIT:true,useWasmIPInt:null}),false);
  const memoryOnly=Buffer.from("0061736d01000000050701018002808002","hex");
  assert.equal(withMemoryReserve(memoryOnly).toString("hex"),"0061736d01000000050701018008808002");
  assert.throws(()=>withMemoryReserve(memoryOnly.subarray(0,-1)));
  // Export the memory to test its actual growth behavior in the host.
  const exported=Buffer.concat([memoryOnly,Buffer.from("070501016d0200","hex")]);
  for(const max of [2048,32768]){
    const variant=withMemoryLimits(exported,2048,max);
    assert.ok(variant.subarray(-7).equals(exported.subarray(-7)));
    const memory=new WebAssembly.Instance(new WebAssembly.Module(variant)).exports.m;
    assert.equal(memory.buffer.byteLength,128*1024*1024);
    if(max===2048)assert.throws(()=>memory.grow(1),RangeError);
    else {assert.equal(memory.grow(1),2048);assert.equal(memory.buffer.byteLength,128*1024*1024+65536);}
  }
  assert.throws(()=>withMemoryLimits(memoryOnly.subarray(0,-1),2048,2048));
  const capped=withMemoryLimits(exported,256,2048);
  assert.ok(capped.subarray(-7).equals(exported.subarray(-7)));
  const cappedMemory=new WebAssembly.Instance(new WebAssembly.Module(capped)).exports.m;
  assert.equal(cappedMemory.buffer.byteLength,16*1024*1024);
  assert.equal(cappedMemory.grow(1792),256);
  assert.equal(cappedMemory.buffer.byteLength,128*1024*1024);
  assert.throws(()=>cappedMemory.grow(1),RangeError);
  assert.throws(()=>withMemoryLimits(memoryOnly,256,32768));
  assert.throws(()=>withMemoryLimits(memoryOnly,256,1024));
  assert.deepEqual(researchPlan("push","memory-cap-mobile"),{suite:"test-mobile-auto.cjs",order:["growable-128","default","fixed-128","capped-128"]});
  assert.deepEqual(researchPlan("pull_request","memory-cap-mobile"),{suite:"test-mobile-auto.cjs",order:["capped-128","fixed-128","default","growable-128"]});
  assert.equal(new Set(researchPlan("push","memory-cap-mobile").order).size,4);
  for(const arm of ["default","fixed-128","capped-128","growable-128"]){
    assert.deepEqual(isolatedPlan("push","memory-cap-mobile",false,arm),{suite:"test-mobile-auto.cjs",order:[arm]});
  }
  assert.deepEqual(isolatedPlan("push","memory-cap-mobile",false,"combined"),researchPlan("push","memory-cap-mobile"));
  assert.throws(()=>isolatedPlan("push","memory-cap-mobile",false,"unknown"));
  assert.throws(()=>isolatedPlan("pull_request","memory-cap-mobile",false,"default"));
  assert.throws(()=>isolatedPlan("push","memory-cap-format",false,"fixed-128"));
  assert.throws(()=>isolatedPlan("push","memory-cap-mobile",true,"default"));
  assert.deepEqual(researchPlan("push","memory-cap-mobile").order,[...researchPlan("pull_request","memory-cap-mobile").order].reverse());
  assert.equal(verifiedMode("capped-128",{...base,useWasmFastMemory:true}),true);
  assert.equal(verifiedMode("capped-128",{...base,useWasmFastMemory:false}),false);
  assert.deepEqual(researchPlan("push","memory-cap-format"),{suite:"test-webkit-format-candidates.cjs",order:["capped-128","default","fixed-128"]});
  assert.deepEqual(researchPlan("pull_request","memory-cap-format").order,["fixed-128","default","capped-128"]);
  assert.equal(new Set(researchPlan("push","memory-cap-format").order).size,3);
  assert.deepEqual(researchPlan("push","memory-cap-format").order,[...researchPlan("pull_request","memory-cap-format").order].reverse());
  assert.deepEqual(researchPlan("push","memory-growth").order,["default","growable-128","fixed-128"]);
  assert.deepEqual(researchPlan("pull_request","memory-growth").order,["fixed-128","growable-128","default"]);
  assert.deepEqual(researchPlan("push","memory-growth-mobile"),{suite:"test-mobile-auto.cjs",order:["default","growable-128","fixed-128"]});
  assert.deepEqual(researchPlan("pull_request","memory-growth-mobile"),{suite:"test-mobile-auto.cjs",order:["fixed-128","growable-128","default"]});
  assert.deepEqual(researchPlan("push","memory-growth-mobile").order,[...researchPlan("pull_request","memory-growth-mobile").order].reverse());
  assert.equal(verifiedMode("fixed-128",{...base,useWasmFastMemory:true}),true);
  assert.equal(verifiedMode("fixed-128",{...base,useWasmFastMemory:false}),false);
  const noOmg={...base,useOMGJIT:false,useWasmFastMemory:true};
  assert.equal(verifiedMode("without-omg",noOmg),true);
  for(const key of ["useBBQJIT","useOMGJIT","useWasmIPInt","useWasmFastMemory"]){
    assert.equal(verifiedMode("without-omg",{...noOmg,[key]:!noOmg[key]}),false);
    assert.equal(verifiedMode("without-omg",{...noOmg,[key]:null}),false);
  }
  assert.deepEqual(researchPlan("push","without-omg"),{suite:"test-mobile-auto.cjs",order:["default","without-omg"]});
  assert.deepEqual(researchPlan("pull_request","without-omg").order,["without-omg","default"]);
  assert.deepEqual(researchPlan("push","without-omg").order,[...researchPlan("pull_request","without-omg").order].reverse());
  const originalGrow=WebAssembly.Memory.prototype.grow,traceRows=[];
  const restore=installGrowthTrace(WebAssembly,row=>traceRows.push(row));
  try {
    const mem=new WebAssembly.Memory({initial:1,maximum:2});
    assert.equal(mem.grow(1),1);
    assert.throws(()=>mem.grow(1),RangeError);
    assert.equal(mem.grow("0"),2);
    assert.deepEqual(traceRows,["FURUSATO_GROW_TRACE READY 0 0 0","FURUSATO_GROW_TRACE BEGIN 1 1 1","FURUSATO_GROW_TRACE OK 1 1 2","FURUSATO_GROW_TRACE BEGIN 2 1 2","FURUSATO_GROW_TRACE FAIL 2 1 2"]);
  }finally{restore();}
  assert.equal(WebAssembly.Memory.prototype.grow,originalGrow);
  assert.deepEqual(researchPlan("push","memory-trace").order,["without-fast-memory","default"]);
  const syntheticSource="synthetic-original",syntheticVariant="synthetic-changed";
  const manifest={schema:"furusato-mobile-synthetic-package/v1",syntheticOnly:true,release:"HOLD",buildSha:"a".repeat(40),runId:"1",files:[{path:researchCorePath,size:Buffer.byteLength(syntheticSource),sha256:digest(syntheticSource)},{path:"qa-fixtures/fixed.png",size:1,sha256:"b".repeat(64)}]};
  const snapshot=JSON.stringify(manifest);
  const changed=JSON.parse(researchManifest(snapshot,syntheticSource,syntheticVariant));
  assert.deepEqual(changed,{...manifest,files:[{path:researchCorePath,size:Buffer.byteLength(syntheticVariant),sha256:digest(syntheticVariant)},manifest.files[1]]});
  assert.equal(JSON.stringify(manifest),snapshot);
  assert.throws(()=>researchManifest(snapshot,"wrong",syntheticVariant));
  assert.throws(()=>researchManifest(snapshot,syntheticSource,syntheticSource));
  assert.throws(()=>researchManifest(JSON.stringify({...manifest,files:[]}),syntheticSource,syntheticVariant));
  assert.throws(()=>researchManifest(JSON.stringify({...manifest,files:[...manifest.files,manifest.files[0]]}),syntheticSource,syntheticVariant));
  assert.throws(()=>researchManifest(JSON.stringify({...manifest,syntheticOnly:false}),syntheticSource,syntheticVariant));
  let received;
  const worker={postMessage:(packet,transfer)=>{received=structuredClone(packet,{transfer});}};
  const originalImage=Uint8Array.of(138,9,0,255);
  const payload={image:new Uint8Array(originalImage)};
  sendRecognitionPacket(worker,{action:"recognize",payload});
  assert.equal(payload.image.byteLength,0);
  assert.deepEqual(received.payload.image,originalImage);
  sendRecognitionPacket(worker,{action:"initialize",payload:{model:"jpn"}});
  assert.deepEqual(received,{action:"initialize",payload:{model:"jpn"}});
  assert.throws(()=>sendRecognitionPacket(worker,{action:"recognize",payload:{image:originalImage.subarray(1)}}),
    /UNEXPECTED_RECOGNITION_PACKET/);
  console.log("LEGACY_WEBKIT_WASM_EFFECTIVE_OPTIONS_SELF_TEST_PASS");
} else if (process.argv[2] === "--verify-reserve") {
  const {source,variant} = reserveVariant();
  assert.equal(source.length,variant.length);
  assert.notEqual(source,variant);
  console.log("LEGACY_WEBKIT_WASM_PINNED_MEMORY_RESERVE_BYTES_PASS");
} else if (process.argv[2] === "--verify-transfer") {
  const {source,variant} = transferVariant();
  assert.notEqual(source,variant);
  console.log("LEGACY_WEBKIT_PINNED_RECOGNITION_BUFFER_BYTES_PASS");
} else {
  const mode = process.argv[2];
  assert.ok(mode===undefined||["--without-ipint","--memory-reserve","--transfer-buffer","--without-fast-memory","--without-fast-memory-mobile-reverse","--memory-growth","--memory-growth-mobile","--memory-cap-mobile","--memory-cap-format","--memory-trace","--without-omg"].includes(mode));
  assert.equal(process.argv.length,mode===undefined?2:3);
  const reverseMobile=mode==="--without-fast-memory-mobile-reverse";
  process.exitCode = compare(process.env.GITHUB_EVENT_NAME,process.env,reverseMobile?"without-fast-memory":mode?.slice(2)??"interpreter",reverseMobile);
}
