"use strict";
// Owner-only offline collection aid; never run on real slips in CI.
// No network access, no OCR, no source copy, no individual values on stdout.
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");
const {summarize,FIELDS,planCoverage}=require("./score-private.cjs");
const checkout=fs.realpathSync(path.resolve(__dirname,"../.."));
const MAX=64*1024*1024;
const fail=()=>{throw Error("PRIVATE_RECORD_INVALID");};
function inside(root,p){
 const rel=path.relative(root,p);return rel===""||(!rel.startsWith(".."+path.sep)&&rel!==".."&&!path.isAbsolute(rel));
}
function rootOf(arg){
 if(!path.isAbsolute(arg||""))fail();
 const p=fs.realpathSync(arg);
 if(inside(checkout,p)||inside(p,checkout)||!fs.lstatSync(arg).isDirectory()||fs.lstatSync(arg).isSymbolicLink())fail();
 return p;
}
function file(root,name,max){
 if(typeof name!=="string"||!name||path.isAbsolute(name))fail();
 const raw=path.resolve(root,name);
 if(!inside(root,raw)||!inside(root,fs.realpathSync(raw)))fail();
 const st=fs.lstatSync(raw);
 if(!st.isFile()||st.isSymbolicLink()||st.size>max)fail();
 return raw;
}
function read(root,name,max=MAX){return fs.readFileSync(file(root,name,max));}
function exact(obj,keys){
 if(!obj||typeof obj!=="object"||Array.isArray(obj)||Object.keys(obj).length!==keys.length||!keys.every(k=>Object.hasOwn(obj,k)))fail();
}
function amounts(obj){
 exact(obj,["year",...FIELDS]);
 if(![2025,2026].includes(obj.year)||FIELDS.some(k=>!Number.isSafeInteger(obj[k])||obj[k]<0||obj[k]>1000000000000))fail();
 return {year:obj.year,...Object.fromEntries(FIELDS.map(k=>[k,obj[k]]))};
}
function load(root){
 const key=read(root,"benchmark.key",32);if(key.length!==32)fail();
 const data=JSON.parse(read(root,"records.json").toString("utf8"));exact(data,["records"]);
 if(!Array.isArray(data.records))fail();
 return {key,records:data.records};
}
// A store-local immutable measurement target. This is an owner-declared
// pin, not an attestation that a browser actually ran that build.
function validSha(sha){return typeof sha==="string"&&/^[0-9a-f]{40}$/.test(sha);}
function readPin(root){
 const name="measurement-build.json",raw=path.join(root,name);
 // lstat distinguishes a missing pin from a dangling symlink.
 try{fs.lstatSync(raw)}catch(e){if(e.code==="ENOENT")return null;throw e;}
 const pin=JSON.parse(read(root,name,4096).toString("utf8"));
 exact(pin,["schema","buildSha","release"]);
 if(pin.schema!=="furusato-private-measurement-build/v1"||!validSha(pin.buildSha)||pin.release!=="HOLD")fail();
 return pin;
}
function validatePinnedRecords(records,buildSha){
 if(records.length)summarize(records);
 if(records.some(row=>row.audit?.sourceKind!=="real"||row.audit?.buildSha!==buildSha))fail();
}
function pinBuild(root,buildSha){
 if(!validSha(buildSha)||readPin(root)!==null)fail();
 const {records}=load(root);validatePinnedRecords(records,buildSha);
 const pin={schema:"furusato-private-measurement-build/v1",buildSha,release:"HOLD"};
 fs.writeFileSync(path.join(root,"measurement-build.json"),JSON.stringify(pin),{flag:"wx",mode:0o600});
 return {status:"PRIVATE_MEASUREMENT_BUILD_PINNED",...pin};
}
function add(root,source,recordFile){
 const {key,records}=load(root);
 const sourcePath=file(root,source,8*1024*1024);
 if(!/\.(pdf|png|jpe?g)$/i.test(sourcePath)||fs.statSync(sourcePath).size===0)fail();
 const draft=JSON.parse(read(root,recordFile,65536).toString("utf8"));
 exact(draft,["format","device","sourceKind","buildSha","originalId","truth","secondEntry","result"]);
 // Registry-assigned UUID v4, reused for each derivative of the same original.
 if(typeof draft.originalId!=="string"||!(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(draft.originalId)))fail();
 if(!["digital-pdf","scan-pdf","photo"].includes(draft.format)||
 !["windows-edge","iphone-safari","android-chrome","other"].includes(draft.device)||
 !["real","synthetic"].includes(draft.sourceKind)||
 typeof draft.buildSha!=="string"||!(/^[0-9a-f]{40}$/.test(draft.buildSha)))fail();
 const pin=readPin(root);
 if(pin){validatePinnedRecords(records,pin.buildSha);if(draft.sourceKind!=="real"||draft.buildSha!==pin.buildSha)fail();}
 else if(draft.sourceKind==="real"||records.some(row=>row.audit?.sourceKind==="real"))fail();
 if((draft.format==="photo")===/\.pdf$/i.test(sourcePath))fail();
 const truth=amounts(draft.truth),secondEntry=amounts(draft.secondEntry);
 if(JSON.stringify(truth)!==JSON.stringify(secondEntry))fail();
 let result;
 if(draft.result?.eligibleForManualTransfer===false){
  exact(draft.result,["eligibleForManualTransfer"]);
  result={eligibleForManualTransfer:false};
 }else{
  exact(draft.result,["eligibleForManualTransfer","year","candidates"]);
  if(draft.result.eligibleForManualTransfer!==true)fail();
  const values=amounts({year:draft.result.year,...draft.result.candidates});
  exact(draft.result.candidates,FIELDS);
  result={eligibleForManualTransfer:true,year:values.year,candidates:Object.fromEntries(FIELDS.map(k=>[k,values[k]]))};
 }
 const sourceFingerprint=crypto.createHmac("sha256",key).update(fs.readFileSync(sourcePath)).digest("hex");
 const originalFingerprint=crypto.createHmac("sha256",key).update("furusato-original/v1\0").update(draft.originalId.toLowerCase()).digest("hex");
 const row={format:draft.format,truth,result,audit:{caseId:crypto.randomUUID(),sourceFingerprint,originalFingerprint,device:draft.device,sourceKind:draft.sourceKind,independentTruthVerified:true,secondEntry,buildSha:draft.buildSha}};
 // Validate the entire dataset, including prior records and duplicate HMAC.
 const next=[...records,row],summary=summarize(next);
 const data=JSON.stringify({records:next});
 if(Buffer.byteLength(data)>MAX)fail();
 // Lock is acquired by the caller; use exclusive temporary file + rename.
 const temp=path.join(root,"records.pending.json");
 fs.writeFileSync(temp,data,{flag:"wx",mode:0o600});
 try{fs.renameSync(temp,path.join(root,"records.json"));}catch(e){fs.unlinkSync(temp);throw e;}
 return {status:"PRIVATE_RECORD_ADDED",count:summary.overall.slipCount,release:"HOLD"};
}
function main(args){
 if(process.env.CI||process.env.GITHUB_ACTIONS)fail();
 const [cmd,dir,source,draft]=args;
 const root=rootOf(dir);
 if(cmd==="score"&&args.length===2){
  const {records}=load(root),pin=readPin(root);
  if(pin)validatePinnedRecords(records,pin.buildSha);
  return summarize(records);
 }
 if(cmd==="plan"&&args.length===3){
  const {records}=load(root),pin=readPin(root);
  if(pin){if(source!==pin.buildSha)fail();validatePinnedRecords(records,pin.buildSha);}
  return planCoverage(records,source);
 }
 const lock=path.join(root,"benchmark.lock");
 const fd=fs.openSync(lock,"wx",0o600);
 try{
  if(cmd==="init"&&args.length===2){
   if(["benchmark.key","records.json","records.pending.json","measurement-build.json"].some(n=>fs.existsSync(path.join(root,n))))fail();
   fs.writeFileSync(path.join(root,"benchmark.key"),crypto.randomBytes(32),{flag:"wx",mode:0o600});
   fs.writeFileSync(path.join(root,"records.json"),'{"records":[]}',{flag:"wx",mode:0o600});
   return {status:"PRIVATE_STORE_INITIALIZED",release:"HOLD"};
  }
  if(cmd==="pin"&&args.length===3)return pinBuild(root,source);
  if(cmd==="add"&&args.length===4)return add(root,source,draft);
  fail();
 }finally{fs.closeSync(fd);fs.unlinkSync(lock);}
}
if(require.main===module){
 try{console.log(JSON.stringify(main(process.argv.slice(2))));}
 catch(_){console.error("PRIVATE_RECORD_OPERATION_FAILED");process.exitCode=2;}
}
