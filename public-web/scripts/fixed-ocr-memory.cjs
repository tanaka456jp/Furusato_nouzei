"use strict";
// Deterministic, fail-closed transform of the pinned upstream LSTM memory
// declaration only. 4096 * 65536 bytes = 256 MiB candidate. No browser flags or retry.
const assert=require("node:assert/strict");
function read(bytes,offset){
 let value=0;
 for(let shift=0;shift<=28;shift+=7){
  assert.ok(offset<bytes.length,"Truncated WASM integer");
  const b=bytes[offset++];value+=(b&127)*2**shift;
  if(!(b&128)){assert.ok(value<=0xffffffff);return {value,offset};}
 }
 throw Error("Invalid WASM integer");
}
function encode(value){
 const out=[];
 do{const b=value%128;value=Math.floor(value/128);out.push(b|(value?128:0));}while(value);
 return Buffer.from(out);
}
function memorySection(wasm){
 assert.ok(Buffer.isBuffer(wasm));
 assert.equal(wasm.subarray(0,8).toString("hex"),"0061736d01000000");
 let found=null;
 for(let at=8;at<wasm.length;){
  const start=at,id=wasm[at++],length=read(wasm,at),end=length.offset+length.value;
  assert.ok(end<=wasm.length);
  if(id===5){
   assert.equal(found,null,"Duplicate memory declaration");
   const count=read(wasm,length.offset),flags=read(wasm,count.offset);
   const min=read(wasm,flags.offset),max=read(wasm,min.offset);
   assert.deepEqual([count.value,flags.value,max.offset],[1,1,end],"Expected one nonshared bounded memory");
   found={start,end,min:min.value,max:max.value};
  }
  at=end;
 }
 assert.ok(found,"WASM memory declaration missing");
 return found;
}
function patchPair(loader,wasm){
 const matches=[...loader.matchAll(/AGFzbQEAAAA[A-Za-z0-9+/]+={0,2}/g)];
 assert.equal(matches.length,1,"Expected one embedded WASM");
 assert.ok(Buffer.from(matches[0][0],"base64").equals(wasm),"Upstream inline and standalone mismatch");
 const m=memorySection(wasm);
 assert.deepEqual([m.min,m.max],[256,32768],"Unexpected upstream memory declaration");
 assert.ok(WebAssembly.validate(wasm),"Invalid upstream WASM");
 const body=Buffer.concat([Buffer.from([1,1]),encode(4096),encode(4096)]);
 const changed=Buffer.concat([wasm.subarray(0,m.start),Buffer.from([5]),encode(body.length),body,wasm.subarray(m.end)]);
 const n=memorySection(changed);
 assert.deepEqual([n.min,n.max],[4096,4096]);
 assert.ok(wasm.subarray(0,m.start).equals(changed.subarray(0,n.start)));
 assert.ok(wasm.subarray(m.end).equals(changed.subarray(n.end)));
 assert.ok(WebAssembly.validate(changed),"Invalid fixed WASM");
 return {wasm:changed,loader:loader.replace(matches[0][0],changed.toString("base64"))};
}
module.exports={patchPair,memorySection};
