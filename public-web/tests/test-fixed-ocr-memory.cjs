"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {patchPair,memorySection}=require("../scripts/fixed-ocr-memory.cjs");
const name="tesseract-core-lstm.wasm";
const root=path.resolve(__dirname,"..");
const original=path.join(root,"node_modules/tesseract.js-core",name);
const served=path.join(root,"dist/vendor/tesseract/core",name);
const upstream=fs.readFileSync(original),loader=fs.readFileSync(original+".js","utf8");
const actual=fs.readFileSync(served),actualLoader=fs.readFileSync(served+".js","utf8");
const expected=patchPair(loader,upstream);
assert.ok(actual.equals(expected.wasm));assert.equal(actualLoader,expected.loader);
const m=memorySection(actual);assert.deepEqual([m.min,m.max],[2048,2048]);
assert.ok(WebAssembly.validate(actual));
assert.throws(()=>patchPair(actualLoader,actual));
assert.throws(()=>patchPair(loader,actual));
assert.throws(()=>patchPair(loader+loader,upstream));
// Independently instantiate a minimal module with the same fixed declaration,
// export its memory and check growth is impossible. The full OCR module is
// separately exercised by the real-browser acceptance suite.
const header=Buffer.from("0061736d01000000","hex");
const memory=actual.subarray(m.start,m.end);
const exportMemory=Buffer.from([7,5,1,1,109,2,0]);
const instance=new WebAssembly.Instance(new WebAssembly.Module(Buffer.concat([header,memory,exportMemory])));
assert.equal(instance.exports.m.buffer.byteLength,128*1024*1024);
assert.throws(()=>instance.exports.m.grow(1),RangeError);
const runtime=fs.readFileSync(path.join(root,"src/ocr.js"),"utf8");
assert.match(runtime,/corePath:new URL\("\.\/vendor\/tesseract\/core\/tesseract-core-lstm\.wasm\.js"/);
console.log("PUBLIC_OCR_FIXED_128_MIB_BUILD_AND_GROWTH_REJECTION_PASS");
