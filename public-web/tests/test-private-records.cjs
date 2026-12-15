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
// Test-only metadata marks fabricated rows as real to exercise numerical
// thresholds; these rows are never persisted or counted as real evidence.
const {planCoverage,wilsonLower,FIELDS,FORMATS}=require("../quality/score-private.cjs");
const sha="a".repeat(40);
function mockRow(i,format,device,held=false,buildSha=sha){
 const truth={year:2026,...Object.fromEntries(FIELDS.map((k,j)=>[k,(j+1)*1000]))};
 return {format,truth,result:held?{eligibleForManualTransfer:false}:{eligibleForManualTransfer:true,
  year:truth.year,candidates:Object.fromEntries(FIELDS.map(k=>[k,truth[k]]))},
  audit:{caseId:"00000000-0000-4000-8000-"+i.toString(16).padStart(12,"0"),
   sourceFingerprint:i.toString(16).padStart(64,"0"),
   originalFingerprint:(i+100000).toString(16).padStart(64,"0"),
   device,sourceKind:"real",independentTruthVerified:true,secondEntry:{...truth},buildSha}};
}
function testCoverage(){
 let i=0;
 const rows=FORMATS.flatMap(f=>["windows-edge","iphone-safari"].flatMap(d=>
  Array.from({length:765},()=>mockRow(++i,f,d))));
 assert.equal(planCoverage([],sha).additionalExactTotal,4590);
 assert.ok(wilsonLower(764,764)<.995&&wilsonLower(765,765)>=.995);
 assert.equal(planCoverage(rows,sha).additionalExactTotal,0);
 assert.equal(planCoverage(rows.slice(0,-1),sha).additionalExactTotal,1);
 const hold=planCoverage([...rows.slice(0,-1),mockRow(i,"photo","iphone-safari",true)],sha);
 assert.ok(hold.additionalExactTotal>0);
 const needed=hold.additionalExactTotal;
 assert.ok(wilsonLower(764+needed,765+needed)>=.995);
 assert.ok(wilsonLower(763+needed,764+needed)<.995);
 assert.equal(planCoverage(rows,"b".repeat(40)).additionalExactTotal,null);
 const mixed=[...rows.slice(0,-1),mockRow(i,"photo","iphone-safari",false,"b".repeat(40))];
 assert.equal(planCoverage(mixed,sha).additionalExactTotal,null);
 const bad=mockRow(i+1,"photo","other");bad.result.candidates.salaryGross++;
 assert.equal(planCoverage([...rows,bad],sha).additionalExactTotal,null);
 const unverified=mockRow(1,"photo","iphone-safari");unverified.audit.sourceKind="synthetic";
 assert.equal(planCoverage([unverified],sha).additionalExactTotal,null);
 const noOriginal=mockRow(1,"photo","iphone-safari");delete noOriginal.audit.originalFingerprint;
 assert.equal(planCoverage([noOriginal],sha).additionalExactTotal,null);
 assert.throws(()=>planCoverage([rows[0],rows[0]],sha));
 assert.throws(()=>planCoverage([],"invalid"));
 assert.throws(()=>planCoverage(new Array(100001),sha));
 assert.equal(planCoverage(rows,sha).accuracyCertified,false);
 assert.equal(planCoverage(rows,sha).release,"HOLD");
 console.log("PRIVATE_COVERAGE_PLAN_SYNTHETIC_BOUNDARIES_PASS");
}
try{
 testCoverage();
 bad(["init",root],{...env,CI:"true"});
 bad(["init",path.resolve(__dirname,"../..")]);
 assert.equal(good(["init",root]).status,"PRIVATE_STORE_INITIALIZED");
 const emptyPlan=good(["plan",root,sha]);assert.equal(emptyPlan.additionalExactTotal,4590);
 bad(["plan",root,sha],{...env,CI:"true"});
 bad(["plan",root,sha],{...env,GITHUB_ACTIONS:"true"});
 bad(["plan",root,"invalid"]);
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
 const planned=good(["plan",root,sha]);assert.equal(planned.additionalExactTotal,null);
 assert.equal(planned.release,"HOLD");assert.equal(leaks(planned),false);
 assert.ok(planned.rows.some(x=>x.blockers.includes("INDEPENDENT_REAL_EVIDENCE_MISSING")));
 // Synthetic fixture bytes only, even where the metadata exercises the
 // real-record branch. Never retain these as independent real evidence.
 const pinned=fs.mkdtempSync(path.join(os.tmpdir(),"furusato-pin-synthetic-"));
 try{
  good(["init",pinned]);
  const sourcePath=path.join(pinned,"fixture.pdf"),draftPath=path.join(pinned,"draft.json");
  fs.writeFileSync(sourcePath,"%PDF-SYNTHETIC PIN TEST");
  const writePinned=o=>fs.writeFileSync(draftPath,JSON.stringify(o));
  const realBranch={...draft,sourceKind:"real"};
  writePinned(realBranch);
  bad(["add",pinned,"fixture.pdf","draft.json"]);
  bad(["pin",pinned,"invalid"]);
  bad(["pin",pinned,sha],{...env,CI:"true"});
  assert.equal(good(["pin",pinned,sha]).status,"PRIVATE_MEASUREMENT_BUILD_PINNED");
  const pinBefore=fs.readFileSync(path.join(pinned,"measurement-build.json"),"utf8");
  bad(["pin",pinned,sha]);bad(["pin",pinned,"b".repeat(40)]);
  bad(["plan",pinned,"b".repeat(40)]);
  assert.equal(good(["plan",pinned,sha]).additionalExactTotal,4590);
  writePinned({...realBranch,buildSha:"b".repeat(40)});
  bad(["add",pinned,"fixture.pdf","draft.json"]);
  writePinned(draft);bad(["add",pinned,"fixture.pdf","draft.json"]);
  writePinned(realBranch);
  assert.equal(good(["add",pinned,"fixture.pdf","draft.json"]).count,1);
  assert.equal(good(["plan",pinned,sha]).additionalExactTotal,4589);
  assert.equal(good(["score",pinned]).accuracyCertified,false);
  assert.equal(fs.readFileSync(path.join(pinned,"measurement-build.json"),"utf8"),pinBefore);
  assert.equal(leaks(good(["plan",pinned,sha])),false);
  // Missing pin must not permit synthetic appends to existing real store.
  const recordsBefore=fs.readFileSync(path.join(pinned,"records.json"),"utf8");
  fs.unlinkSync(path.join(pinned,"measurement-build.json"));
  fs.writeFileSync(sourcePath,"%PDF-SYNTHETIC SECOND PIN TEST");
  const secondId="00000000-0000-4000-8000-000000000003";
  writePinned({...draft,originalId:secondId});
  bad(["add",pinned,"fixture.pdf","draft.json"]);
  writePinned({...realBranch,originalId:secondId});
  bad(["add",pinned,"fixture.pdf","draft.json"]);
  bad(["pin",pinned,"b".repeat(40)]);
  assert.equal(fs.readFileSync(path.join(pinned,"records.json"),"utf8"),recordsBefore);
  // Recovery is owner-controlled and only at the matching recorded build.
  assert.equal(good(["pin",pinned,sha]).status,"PRIVATE_MEASUREMENT_BUILD_PINNED");
  assert.equal(fs.readFileSync(path.join(pinned,"measurement-build.json"),"utf8"),pinBefore);
  assert.equal(good(["add",pinned,"fixture.pdf","draft.json"]).count,2);
  fs.writeFileSync(path.join(pinned,"measurement-build.json"),'{"schema":"invalid"}');
  bad(["score",pinned]);bad(["plan",pinned,sha]);bad(["add",pinned,"fixture.pdf","draft.json"]);
 }finally{fs.rmSync(pinned,{recursive:true,force:true});}
 bad(["pin",root,sha]); // existing synthetic store cannot become a real store
 console.log("PRIVATE_MEASUREMENT_BUILD_PIN_SYNTHETIC_PASS");
 console.log("PRIVATE_RECORDS_SYNTHETIC_LOCAL_COLLECTION_PASS; no real data; release HOLD");
}finally{fs.rmSync(root,{recursive:true,force:true});}
