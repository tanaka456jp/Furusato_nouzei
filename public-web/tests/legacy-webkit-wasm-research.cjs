"use strict";

// Compare an unchanged fixed synthetic suite on legacy WPE WebKit.
// Never run with private inputs or reuse a failed run as an acceptance pass.
const assert = require("node:assert/strict");
const {spawnSync} = require("node:child_process");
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
  if (mode === "default") return jits && options.useWasmIPInt === true;
  if (mode === "without-ipint") return jits && options.useWasmIPInt === false;
  return options.useBBQJIT === false && options.useOMGJIT === false &&
    (options.useWasmIPInt === true || options.useWasmLLInt === true);
}

function compare(event, env, withoutIpint) {
  assert.ok(event === "push" || event === "pull_request");
  assert.equal(process.platform, "linux");
  const alternate = withoutIpint ? "without-ipint" : "interpreter";
  const target = path.join(__dirname, withoutIpint ? "test-webkit-format-candidates.cjs" : "test-mobile-auto.cjs");
  const order = event === "push" ? ["default", alternate] : [alternate, "default"];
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
    const child = spawnSync(process.execPath, [target], {
      env:childEnv, encoding:"utf8", timeout:720000, maxBuffer:16*1024*1024, killSignal:"SIGKILL"
    });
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
  console.log("LEGACY_WEBKIT_WASM_EFFECTIVE_OPTIONS_SELF_TEST_PASS");
} else {
  const withoutIpint = process.argv[2]==="--without-ipint";
  assert.equal(process.argv.length, withoutIpint ? 3 : 2);
  process.exitCode = compare(process.env.GITHUB_EVENT_NAME, process.env, withoutIpint);
}
