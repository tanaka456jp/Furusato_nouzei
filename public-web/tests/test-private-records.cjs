"use strict";
// Synthetic byte fixtures only. The owner CLI must refuse CI; the isolated
// subprocess below removes CI flags ONLY to exercise synthetic operations.
const fs=require("node:fs"),os=require("node:os"),path=require("node:path"),cp=require("node:child_process"),assert=require("node:assert/strict");
const cli=path.resolve(__dirname,"../quality/private-records.cjs");
const root=fs.mkdtempSync(path.join(os.tmpdir(),"furusato-synthetic-"));
const env={...process.env};delete env.CI;delete env.GITHUB_ACTIONS;
const run=(args,override=env)=>cp.spawnSync(process.execPath,[cli,...args],{env:override,encoding:"utf8",timeout:15000});
function good(args){const x=run(args);assert.equal(x.status,0,x.stderr);return JSON.parse(x.stdout);}
function bad(args,override){const x=run(args,override);assert.equal(x.status,2,x.error?.message);assert.equal(x.stdout,"");assert.equal(x.stderr.trim(),"PRIVATE_RECORD_OPERATION_FAILED");}
try{
 bad(["init",root],{...env,CI:"true"});
 bad(["init",path.resolve(__dirname,"../..")]);
 assert.equal(good(["init",root]).status,"PRIVATE_STORE_INITIALIZED");
 bad(["init",root]);
 const truth={year:2026,salaryGross:7000000,salaryIncomeReference:5200000,deductionsReference:1670000,socialInsurance:1000000};
 const candidates={...truth};delete candidates.year;
 const originalId="00000000-0000-4000-8000-000000000001";
 const draft={format:"digital-pdf",device:"windows-edge",sourceKind:"synthetic",buildSha:"a".repeat(40),originalId,truth,secondEntry:{...truth},result:{eligibleForManualTransfer:true,year:2026,candidates}};
 const write=o=>fs.writeFileSync(path.join(root,"draft.json"),JSON.stringify(o));
 write(draft);
 fs.writeFileSync(path.join(root,"fixture.pdf"),"%PDF-SYNTHETIC TEST BYTES ONLY");
 fs.copyFileSync(path.join(root,"fixture.pdf"),path.join(root,"duplicate.pdf"));
 assert.equal(good(["add",root,"fixture.pdf","draft.json"]).count,1);
 bad(["add",root,"duplicate.pdf","draft.json"]);
 const after=fs.readFileSync(path.join(root,"records.json"),"utf8");
 fs.writeFileSync(path.join(root,"fixture2.pdf"),"%PDF-SECOND SYNTHETIC");
 write({...draft,secondEntry:{...truth,salaryGross:1}});
 bad(["add",root,"fixture2.pdf","draft.json"]);
 write({...draft,privateName:"SYNTHETIC_SENTINEL"});
 bad(["add",root,"fixture2.pdf","draft.json"]);
 write(draft);
 bad(["add",root,"../outside.pdf","draft.json"]);
 assert.equal(fs.readFileSync(path.join(root,"records.json"),"utf8"),after);
 // Different bytes, same original, even across devices/format: reject.
 fs.writeFileSync(path.join(root,"rescan.png"),"SYNTHETIC DIFFERENT SCAN BYTES");
 write({...draft,format:"photo",device:"iphone-safari",originalId:originalId.toUpperCase()});
 bad(["add",root,"rescan.png","draft.json"]);
 write({...draft,originalId:"not-a-random-uuid"});
 bad(["add",root,"fixture2.pdf","draft.json"]);
 assert.equal(fs.readFileSync(path.join(root,"records.json"),"utf8"),after);
 write({...draft,originalId:"00000000-0000-4000-8000-000000000002",result:{eligibleForManualTransfer:false}});
 assert.equal(good(["add",root,"fixture2.pdf","draft.json"]).count,2);
 const result=good(["score",root]);
 assert.equal(result.overall.slipCount,2);assert.equal(result.overall.fullSlipCorrect,1);assert.equal(result.overall.holdCount,1);
 assert.equal(result.overall.statisticalTargetMet,false);
 assert.equal(result.accuracyCertified,false);
 // Check exact forbidden keys recursively, separately from secret values.
 const forbiddenKeys=["sourceFingerprint","originalFingerprint","originalId","caseId"];
 const forbiddenValues=["7000000","SYNTHETIC_SENTINEL","fixture.pdf",originalId,"00000000-0000-4000-8000-000000000002"];
 const hasForbiddenKey=value=>value!==null&&typeof value==="object"&&Object.entries(value).some(([key,child])=>forbiddenKeys.includes(key)||hasForbiddenKey(child));
 const leaks=value=>hasForbiddenKey(value)||forbiddenValues.some(token=>JSON.stringify(value).includes(token));
 assert.equal(leaks({overall:{originalIdentityMissingCount:0}}),false);
 for(const key of forbiddenKeys)assert.equal(leaks({nested:[{[key]:"synthetic"}]}),true);
 for(const token of forbiddenValues)assert.equal(leaks({nested:[token]}),true);
 assert.equal(leaks(result),false,"aggregate must not disclose private keys or synthetic secret values");
 console.log("PRIVATE_RECORDS_SYNTHETIC_LOCAL_COLLECTION_PASS; no real data; release HOLD");
}finally{fs.rmSync(root,{recursive:true,force:true});}
