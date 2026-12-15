"use strict";
// Offline validator for the owner-reported PC2 v3 synthetic receipt.
// No device identity authentication or release certification.
const fs=require("node:fs"),assert=require("node:assert/strict");
const BUILD="e6df3a0d8afc01aedb81ccdd571b9d80ccf616c1",RUN="49214749330";
const plan=[6,8,17,...Array(10).fill(3)];
function exactKeys(o,keys){return o&&typeof o==="object"&&!Array.isArray(o)&&Object.keys(o).sort().join("|")===keys.slice().sort().join("|");}
function verify(r){
 const keys=["schema","mode","step","adapterApiChecked","pairedIPhoneVerified","staticAssetsVerified","buildSha","runId","status","usbDetected","safariAutomationConnected","m01Read","m02Repeated","rows","manualOperations","runtimeNetworkVerified","release"];
 assert.ok(exactKeys(r,keys));
 assert.equal(r.schema,"furusato-pc2-iphone-qa/v3");assert.equal(r.buildSha,BUILD);assert.equal(r.runId,RUN);assert.equal(r.release,"HOLD");
 assert.ok(["--once","--arm"].includes(r.mode));assert.equal(r.step,"COMPLETE");assert.equal(r.status,"SYNTHETIC_M01_M02_AUTOMATION_PASS");
 for(const k of ["adapterApiChecked","pairedIPhoneVerified","usbDetected","safariAutomationConnected"])assert.equal(r[k],true);
 assert.equal(r.staticAssetsVerified,86);assert.equal(r.m01Read,"PASS");assert.equal(r.m02Repeated,"PASS");assert.equal(r.manualOperations,"NOT_TESTED");assert.equal(r.runtimeNetworkVerified,false);
 assert.ok(Array.isArray(r.rows));assert.equal(r.rows.length,plan.length);
 r.rows.forEach((x,i)=>{
  assert.ok(exactKeys(x,["fixture","attempt","result","stage","phase","seconds","beforeConsent","afterConsent"]));
  assert.equal(x.fixture,plan[i]);assert.equal(x.attempt,i+1);assert.equal(x.result,"PASS");assert.equal(x.stage,null);assert.equal(x.phase,null);
  assert.ok(typeof x.seconds==="number"&&Number.isFinite(x.seconds)&&x.seconds>=0&&x.seconds<=600);
  assert.equal(x.beforeConsent,i<3?"PASS":"NOT_TESTED");assert.equal(x.afterConsent,i<3?"PASS":"NOT_TESTED");
 });
 return {status:"REPORTED_M01_M02_PASS",m01:3,m02:10,beforeConsent:3,afterConsent:3,physicalDeviceIndependentlyAuthenticated:false,runtimeNetworkVerified:false,release:"HOLD"};
}
function test(){
 const r={schema:"furusato-pc2-iphone-qa/v3",mode:"--arm",step:"COMPLETE",adapterApiChecked:true,pairedIPhoneVerified:true,staticAssetsVerified:86,buildSha:BUILD,runId:RUN,status:"SYNTHETIC_M01_M02_AUTOMATION_PASS",usbDetected:true,safariAutomationConnected:true,m01Read:"PASS",m02Repeated:"PASS",rows:plan.map((fixture,i)=>({fixture,attempt:i+1,result:"PASS",stage:null,phase:null,seconds:1.2,beforeConsent:i<3?"PASS":"NOT_TESTED",afterConsent:i<3?"PASS":"NOT_TESTED"})),manualOperations:"NOT_TESTED",runtimeNetworkVerified:false,release:"HOLD"};
 assert.equal(verify(r).m02,10);
 const mutations=[x=>x.rows.pop(),x=>x.rows[1].attempt=1,x=>x.rows[0].beforeConsent="FAIL",x=>x.rows[4].stage="OCR_WORKER_INIT",x=>x.buildSha="wrong",x=>x.pairedIPhoneVerified=1,x=>x.release="PASS",x=>x.runtimeNetworkVerified=true,x=>x.private="not allowed",x=>x.rows[0].seconds=NaN,x=>x.status="HOLD"];
 for(const mutate of mutations){const q=structuredClone(r);mutate(q);assert.throws(()=>verify(q));}
 console.log("PC2_RECEIPT_CONTRACT_PASS 12/12");
}
module.exports={verify};
if(require.main===module){
 try{if(process.argv[2]==="--self-test")test();else{assert.equal(process.argv.length,3);const b=fs.readFileSync(process.argv[2]);assert.ok(b.length<=65536);console.log(JSON.stringify(verify(JSON.parse(b.toString("utf8")))));}}
 catch(_){console.error("PC2_RECEIPT_HOLD_OR_INVALID");process.exitCode=1;}
}
