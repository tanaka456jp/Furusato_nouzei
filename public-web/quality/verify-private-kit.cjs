"use strict";
// Exact public-code-only toolkit inventory. Never package a private store.
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto"),assert=require("node:assert/strict");
const root=path.resolve(__dirname,"../.."),name="PRIVATE_TOOLKIT_MANIFEST.json";
const allowed=[
 "public-web/quality/private-records.cjs","public-web/quality/score-private.cjs",
 "public-web/quality/verify-private-kit.cjs","public-web/tests/test-private-records.cjs",
 "public-web/docs/PRIVATE_BENCHMARK.md"
].sort();
function scan(dir=""){
 const out=[];
 for(const e of fs.readdirSync(path.join(root,dir),{withFileTypes:true})){
  const rel=dir?dir+"/"+e.name:e.name;
  if(e.isDirectory()){
   assert.ok(allowed.some(p=>p.startsWith(rel+"/")),"UNEXPECTED_DIRECTORY");
   out.push(...scan(rel));
  }else{
   assert.ok(e.isFile(),"NOT_REGULAR_FILE");
   out.push(rel);
  }
 }
 return out.sort();
}
function snapshot(withManifest){
 assert.deepEqual(scan(),[...allowed,...(withManifest?[name]:[])].sort());
 return allowed.map(rel=>{
  const b=fs.readFileSync(path.join(root,rel));
  return {path:rel,size:b.length,sha256:crypto.createHash("sha256").update(b).digest("hex")};
 });
}
function validate(m,files){
 assert.deepEqual(Object.keys(m).sort(),["files","release","runId","schema","toolingSha"]);
 assert.equal(m.schema,"furusato-private-toolkit/v1");assert.equal(m.release,"HOLD");
 assert.ok(typeof m.toolingSha==="string"&&/^[0-9a-f]{40}$/.test(m.toolingSha));
 assert.ok(typeof m.runId==="string"&&/^[0-9]+$/.test(m.runId));
 assert.deepEqual(m.files,files);
}
try{
 const args=process.argv.slice(2);
 if(args.length===3&&args[0]==="--create"){
  const files=snapshot(false),m={schema:"furusato-private-toolkit/v1",toolingSha:args[1],runId:args[2],release:"HOLD",files};
  validate(m,files);
  for(const bad of [{...m,files:files.slice(1)},{...m,release:"PASS"},{...m,files:files.map((x,i)=>i?x:{...x,sha256:"0".repeat(64)})}])assert.throws(()=>validate(bad,files));
  fs.writeFileSync(path.join(root,name),JSON.stringify(m,null,2)+"\n",{flag:"wx"});
 }else if(args.length===1&&args[0]==="--verify"){
  const files=snapshot(true),m=JSON.parse(fs.readFileSync(path.join(root,name),"utf8"));
  validate(m,files);
  console.log(JSON.stringify({status:"PRIVATE_TOOLKIT_INTEGRITY_PASS",toolingSha:m.toolingSha,runId:m.runId,files:files.length,release:"HOLD"}));
 }else throw Error("ARGUMENTS_INVALID");
}catch(_){console.error("PRIVATE_TOOLKIT_INTEGRITY_FAILED");process.exitCode=2;}
