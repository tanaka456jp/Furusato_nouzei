"use strict";

// Compare an unchanged fixed synthetic suite on legacy WPE WebKit.
// Never run with private inputs or reuse a failed run as an acceptance pass.
const assert = require("node:assert/strict");
const {spawnSync} = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const {performance} = require("node:perf_hooks");

const optionNames = ["useBBQJIT", "useOMGJIT", "useWasmIPInt", "useWasmLLInt"];

function effectiveOptions(stderr) {
  const options = Object.fromEntries(optionNames.map(name => [name, new Set()]));
  for (const line of stderr.split(/\r?\n/)) {
    if (!line.includes("pw:browser") || !line.includes("][err]")) continue;
    const option = /\b(useBBQJIT|useOMGJIT|useWasmIPInt|useWasmLLInt)=(true|false)(?=\s|$)/.exec(line);
    if (option) options[option[1]].add(option[2] === "true");
  }
  return Object.fromEntries(optionNames.map(name => {
    const values = [...options[name]];
    return [name, values.length === 1 ? values[0] : null];
  }));
}

function verifiedMode(mode, options) {
  const jits = options.useBBQJIT === true && options.useOMGJIT === true;
  if (mode === "default" || mode === "memory-reserve") return jits && options.useWasmIPInt === true;
  if (mode === "without-ipint") return jits && options.useWasmIPInt === false;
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

function reserveVariant() {
  const file = path.join(__dirname,"../dist/vendor/tesseract/core/tesseract-core-lstm.wasm.js");
  const source = fs.readFileSync(file,"utf8");
  const embedded = [...source.matchAll(/AGFzbQEAAAA[A-Za-z0-9+/]+={0,2}/g)];
  assert.equal(embedded.length,1,"Expected one embedded WASM module in the pinned loader");
  const wasm = Buffer.from(embedded[0][0],"base64");
  assert.ok(wasm.equals(fs.readFileSync(file.slice(0,-3))),"Expected the same inline and standalone WASM");
  const changed = withMemoryReserve(wasm).toString("base64");
  return {file,source,variant:source.replace(embedded[0][0],changed)};
}

function compare(event, env, alternate) {
  assert.ok(event === "push" || event === "pull_request");
  assert.equal(process.platform, "linux");
  const target = path.join(__dirname, alternate==="interpreter" ? "test-mobile-auto.cjs" : "test-webkit-format-candidates.cjs");
  const order = event === "push" ? ["default", alternate] : [alternate, "default"];
  const reserve = alternate==="memory-reserve" ? reserveVariant() : null;
  let passed = true;
  for (const mode of order) {
    const start = performance.now();
    console.log(JSON.stringify({schema:"web-legacy-wasm-begin/v1",mode,buildSha:env.GITHUB_SHA,release:"HOLD"}));
    const childEnv = {...env, DEBUG:"pw:browser", DEBUG_COLORS:"0", JSC_dumpOptions:"2",
      FURUSATO_BROWSER_CHANNEL:"webkit", FURUSATO_WEBKIT_FRESH_BROWSER:"0",
      FURUSATO_WEBKIT_MOBILE_MEMORY_RESEARCH:"1", FURUSATO_WEBKIT_CASE_MEMORY_RESEARCH:"1"};
    for (const name of optionNames) delete childEnv["JSC_" + name];
    if (mode === "interpreter") {
      childEnv.JSC_useBBQJIT = "false";
      childEnv.JSC_useOMGJIT = "false";
    }
    if (mode === "without-ipint") childEnv.JSC_useWasmIPInt = "false";
    let child;
    if (mode==="memory-reserve") fs.writeFileSync(reserve.file,reserve.variant);
    try {
      child = spawnSync(process.execPath, [target], {
        env:childEnv, encoding:"utf8", timeout:720000, maxBuffer:16*1024*1024, killSignal:"SIGKILL"
      });
    } finally {
      if (mode==="memory-reserve") fs.writeFileSync(reserve.file,reserve.source);
    }
    const stderr = child.stderr ?? "";
    const options = effectiveOptions(stderr);
    const optionVerified = verifiedMode(mode, options);
    process.stdout.write(child.stdout ?? "");
    // Keep the pinned test's failure output. Suppress unrelated browser debug
    // lines (process paths, arguments, and the rest of the option dump).
    process.stderr.write(stderr.split(/\r?\n/).filter(line => !line.includes("pw:browser")).join("\n"));
    const suitePassed = child.status === 0 && !child.error && !child.signal;
    passed = passed && optionVerified && suitePassed;
    console.log(JSON.stringify({schema:"web-legacy-wasm-trial/v1",mode,options,optionVerified,
      initialMemoryMiB:mode==="memory-reserve"?64:16,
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
    {useBBQJIT:false,useOMGJIT:false,useWasmIPInt:true,useWasmLLInt:null});
  assert.equal(effectiveOptions([...rows,rows[0].replace("=false","=true")].join("\n")).useBBQJIT,null);
  assert.equal(effectiveOptions("").useOMGJIT,null);
  assert.equal(verifiedMode("default",{useBBQJIT:true,useOMGJIT:true,useWasmIPInt:true}),true);
  assert.equal(verifiedMode("without-ipint",{useBBQJIT:true,useOMGJIT:true,useWasmIPInt:false}),true);
  assert.equal(verifiedMode("without-ipint",{useBBQJIT:true,useOMGJIT:false,useWasmIPInt:false}),false);
  assert.equal(verifiedMode("without-ipint",{useBBQJIT:true,useOMGJIT:true,useWasmIPInt:null}),false);
  const memoryOnly=Buffer.from("0061736d01000000050701018002808002","hex");
  assert.equal(withMemoryReserve(memoryOnly).toString("hex"),"0061736d01000000050701018008808002");
  assert.throws(()=>withMemoryReserve(memoryOnly.subarray(0,-1)));
  console.log("LEGACY_WEBKIT_WASM_EFFECTIVE_OPTIONS_SELF_TEST_PASS");
} else if (process.argv[2] === "--verify-reserve") {
  const {source,variant} = reserveVariant();
  assert.equal(source.length,variant.length);
  assert.notEqual(source,variant);
  console.log("LEGACY_WEBKIT_WASM_PINNED_MEMORY_RESERVE_BYTES_PASS");
} else {
  const mode = process.argv[2];
  assert.ok(mode===undefined||mode==="--without-ipint"||mode==="--memory-reserve");
  assert.equal(process.argv.length,mode===undefined?2:3);
  process.exitCode = compare(process.env.GITHUB_EVENT_NAME, process.env, mode?.slice(2)??"interpreter");
}
