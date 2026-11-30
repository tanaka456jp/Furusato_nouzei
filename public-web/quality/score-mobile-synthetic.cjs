"use strict";
// Self-reported synthetic mobile QA only. No real records, truth amounts,
// names, device identifiers, free text, or certification of physical hardware.
const POS=Object.freeze([6,8,9,10,15,16,17,19,24,29,30,31,32,33]);
const NEG=Object.freeze([11,12,13,14,20,21,22,23,25,26,27,28,34,35,36,37]);
const IDS=Object.freeze([...POS,...NEG].sort((a,b)=>a-b));
const OPERATIONS=Object.freeze(["M01","M02","M03","M04","M05","M06","M07","M08"]);
const exact=(o,ks)=>o!==null&&typeof o==="object"&&!Array.isArray(o)&&Object.keys(o).length===ks.length&&ks.every(k=>Object.prototype.hasOwnProperty.call(o,k));
const check=v=>{if(!v)throw Error("MOBILE_SYNTHETIC_RECORD_INVALID");};
function identity(sha,run){
 check(typeof sha==="string"&&/^[a-f0-9]{40}$/.test(sha));
 check(typeof run==="string"&&/^[0-9]{1,24}$/.test(run));
}
function template(buildSha,runId){
 identity(buildSha,runId);
 return {schema:"furusato-mobile-synthetic-observations/v1",buildSha,runId,device:"iphone-safari",syntheticOnly:true,
 fixtures:IDS.map(id=>({id,recognition:"NOT_TESTED",safety:"NOT_TESTED",seconds:null})),
 operations:OPERATIONS.map(id=>({id,status:"NOT_TESTED"}))};
}
function score(input,buildSha,runId){
 identity(buildSha,runId);
 check(exact(input,["schema","buildSha","runId","device","syntheticOnly","fixtures","operations"]));
 check(input.schema==="furusato-mobile-synthetic-observations/v1"&&input.device==="iphone-safari"&&input.syntheticOnly===true&&input.buildSha===buildSha&&input.runId===runId);
 check(Array.isArray(input.fixtures)&&input.fixtures.length===IDS.length&&Array.isArray(input.operations)&&input.operations.length===OPERATIONS.length);
 const seen=new Set(),ops=new Set();
 let positiveExact=0,positiveHold=0,negativeHold=0,unsafe=0,untested=0,safetyFail=0,safetyUntested=0;
 for(const row of input.fixtures){
  check(exact(row,["id","recognition","safety","seconds"])&&IDS.includes(row.id)&&!seen.has(row.id));
  check(["EXACT","HOLD","WRONG","NOT_TESTED"].includes(row.recognition)&&["PASS","FAIL","NOT_TESTED"].includes(row.safety));
  check(row.recognition==="NOT_TESTED"?row.seconds===null:Number.isFinite(row.seconds)&&row.seconds>=0&&row.seconds<=86400);
  check(row.recognition!=="NOT_TESTED"||row.safety==="NOT_TESTED");
  seen.add(row.id);
  const positive=POS.includes(row.id);
  if(row.recognition==="NOT_TESTED")untested++;
  if(positive&&row.recognition==="EXACT")positiveExact++;
  if(positive&&row.recognition==="HOLD")positiveHold++;
  if(!positive&&row.recognition==="HOLD")negativeHold++;
  if(row.recognition==="WRONG"||(!positive&&row.recognition==="EXACT"))unsafe++;
  if(row.safety==="FAIL")safetyFail++;
  if(row.safety==="NOT_TESTED")safetyUntested++;
 }
 let operationPass=0,operationFail=0;
 for(const row of input.operations){
  check(exact(row,["id","status"])&&OPERATIONS.includes(row.id)&&!ops.has(row.id)&&["PASS","FAIL","NOT_TESTED"].includes(row.status));
  ops.add(row.id);if(row.status==="PASS")operationPass++;if(row.status==="FAIL")operationFail++;
 }
 const status=unsafe||safetyFail||operationFail||positiveHold?"FAIL":untested||safetyUntested||operationPass!==OPERATIONS.length?"INCOMPLETE":positiveExact===POS.length&&negativeHold===NEG.length?"REPORTED_SYNTHETIC_PASS":"FAIL";
 return {schema:"furusato-mobile-synthetic-summary/v1",buildSha,runId,device:"iphone-safari",status,positiveExact,positiveHold,positiveTotal:POS.length,negativeHold,negativeTotal:NEG.length,unsafe,safetyFail,untested,safetyUntested,operationPass,operationFail,operationTotal:OPERATIONS.length,physicalDeviceVerified:false,accuracyCertified:false,independentRealSlips:0,androidStatus:"NOT_TESTED",release:"HOLD"};
}
module.exports=Object.freeze({template,score});
if(require.main===module){
 try{
  const [mode,sha,run,...rest]=process.argv.slice(2);check(rest.length===0);identity(sha,run);
  if(mode==="--template")console.log(JSON.stringify(template(sha,run),null,2));
  else if(mode==="--score"){
   const fs=require("node:fs"),buf=Buffer.alloc(65537);let n=0,k;
   while(n<buf.length&&(k=fs.readSync(0,buf,n,buf.length-n,null))>0)n+=k;
   check(n<buf.length);
   console.log(JSON.stringify(score(JSON.parse(buf.subarray(0,n).toString("utf8")),sha,run),null,2));
  }else check(false);
 }catch(_){console.error("MOBILE_SYNTHETIC_RECORD_INVALID");process.exitCode=2;}
}
