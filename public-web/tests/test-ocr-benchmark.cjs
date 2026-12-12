"use strict";
/* Synthetic cases only. No private slip records in GitHub. */
const assert=require("node:assert/strict");
const {summarize,wilsonLower}=require("../quality/score-private.cjs");
const truth={year:2026,salaryGross:7000000,salaryIncomeReference:5200000,
 deductionsReference:1670000,socialInsurance:1000000};
const correct={eligibleForManualTransfer:true,year:2026,
 candidates:{...truth}};
const wrong={eligibleForManualTransfer:true,year:2026,
 candidates:{...truth,salaryGross:7100000}};
const rows=[
 {format:"digital-pdf",truth,result:correct,
  privateName:"NEVER_PRINT_PRIVATE_NAME"},
 {format:"scan-pdf",truth,result:{eligibleForManualTransfer:false}},
 {format:"photo",truth,result:wrong}
];
const summary=summarize(rows);
assert.equal(summary.qualityScope,"INCOME_YEAR_AND_FOUR_AMOUNTS_ONLY");
assert.deepEqual(summary.evaluatedMonetaryFields,[
 "salaryGross","salaryIncomeReference","deductionsReference","socialInsurance"
]);
// Unrelated identity, employer and address text is explicitly outside the
// statistical numerator and denominator, even when it differs wildly.
const noisy=summarize([{format:"digital-pdf",
 truth:{...truth,personalName:"SYNTHETIC_TRUTH_NAME",
  employer:"SYNTHETIC_TRUTH_EMPLOYER",address:"SYNTHETIC_TRUTH_ADDRESS"},
 result:{...correct,candidates:{...correct.candidates,
  personalName:"SYNTHETIC_BAD_NAME",employer:"SYNTHETIC_BAD_COMPANY",
  address:"SYNTHETIC_BAD_ADDRESS"}}}]);
const clean=summarize([{format:"digital-pdf",truth,result:correct}]);
assert.deepEqual(noisy,clean,"PII OCR differences must not affect tax-field accuracy");
for(const token of ["SYNTHETIC_BAD_NAME","SYNTHETIC_BAD_COMPANY",
 "SYNTHETIC_BAD_ADDRESS","SYNTHETIC_TRUTH_NAME"]){
 assert.equal(JSON.stringify(noisy).includes(token),false);
}
assert.equal(summary.overall.slipCount,3);
assert.equal(summary.overall.fieldCorrect,7);
assert.equal(summary.overall.fieldCount,12);
assert.equal(summary.overall.fullSlipCorrect,1);
assert.equal(summary.overall.unsafeTransferCount,1);
assert.equal(summary.overall.holdCount,1);
assert.equal(summary.overall.accuracyCertified,undefined);
assert.equal(summary.accuracyCertified,false);
assert.equal(summary.sourceValuesIncluded,false);
assert.equal(summary.byFormat["photo"].unsafeTransferCount,1);
assert.equal(summary.byFormat["scan-pdf"].holdCount,1);
assert.equal(summary.byFormat["digital-pdf"].fullSlipCorrect,1);
assert.ok(summary.overall.fieldWilson95Lower<.995);
assert.equal(wilsonLower(0,0),null);
assert.equal(wilsonLower(1000,1000)>.995,true);
assert.equal(JSON.stringify(summary).includes("NEVER_PRINT_PRIVATE_NAME"),false);
assert.equal(JSON.stringify(summary).includes("7000000"),false);
assert.throws(()=>summarize([{format:"photo",truth:{...truth,
 salaryGross:"7000000"},result:correct}]),/BENCHMARK_TRUTH_INVALID/);
assert.throws(()=>summarize([{format:"unknown",truth,
 result:correct}]),/BENCHMARK_SCHEMA_INVALID/);
assert.throws(()=>summarize([]),/BENCHMARK_RECORD_COUNT_INVALID/);

// An unaudited small set cannot be represented as statistically proven,
// even when the OCR outputs themselves happen to match the fixture.
assert.equal(summary.overall.statisticalTargetMet,false);
assert.equal(summary.overall.independentlyCheckedRealCount,0);
assert.equal(summary.byDevice["iphone-safari"].slipCount,0);
assert.equal(summary.byDevice["android-chrome"].slipCount,0);
assert.deepEqual(summary.requiredDevices,["windows-edge","iphone-safari","android-chrome"]);
for(const transfer of [true,false])assert.throws(()=>summarize([{format:"photo",truth,result:{...correct,eligibleForManualTransfer:transfer,autoApproved:true}}]),/BENCHMARK_RESULT_INVALID/);
assert.throws(()=>summarize([{format:"photo",truth,
 result:{eligibleForManualTransfer:"false"}}]),/BENCHMARK_RESULT_INVALID/);
function auditFor(i,device="windows-edge",sourceKind="real"){
 return {caseId:"00000000-0000-4000-8000-"+i.toString(16).padStart(12,"0"),
  sourceFingerprint:i.toString(16).padStart(64,"0"),
  originalFingerprint:(i+1000000).toString(16).padStart(64,"0"),
  device,sourceKind,independentTruthVerified:true,buildSha:"a".repeat(40),
  secondEntry:{...truth}};
}
const audited={format:"digital-pdf",truth,result:correct,
 audit:auditFor(1)};
assert.throws(()=>summarize([audited,{...audited}]),/BENCHMARK_DUPLICATE_CASE/);
assert.throws(()=>summarize([audited,{...audited,
 audit:{...auditFor(2),sourceFingerprint:audited.audit.sourceFingerprint}}]),
 /BENCHMARK_DUPLICATE_SOURCE/);
assert.throws(()=>summarize([{...audited,
 audit:{...auditFor(3),secondEntry:{...truth,salaryGross:1}}}]),
 /BENCHMARK_TRUTH_DISAGREEMENT/);
assert.equal(summarize([{...audited,
 audit:{...auditFor(4),sourceKind:"synthetic"}}]).overall.statisticalTargetMet,false);
// Hex representations are case-insensitive, not distinct samples.
const hexAudit=auditFor(0xabcdef);
const hexRow={...audited,audit:hexAudit};
assert.throws(()=>summarize([hexRow,{...audited,audit:{...auditFor(2),caseId:hexAudit.caseId.toUpperCase()}}]),/BENCHMARK_DUPLICATE_CASE/);
assert.throws(()=>summarize([hexRow,{...audited,audit:{...auditFor(3),sourceFingerprint:hexAudit.sourceFingerprint.toUpperCase()}}]),/BENCHMARK_DUPLICATE_SOURCE/);
// Model a *hypothetically attested* large sample using synthetic rows.
// It tests only coverage arithmetic, NOT source identity or OCR accuracy.
const large=[];
let seq=100;
for(const format of ["digital-pdf","scan-pdf","photo"])
 for(const device of ["windows-edge","iphone-safari","android-chrome"])
  for(let k=0;k<800;k++)
   large.push({format,truth,result:correct,audit:auditFor(seq++,device)});
const ideal=summarize(large);
assert.equal(ideal.overall.statisticalTargetMet,true);
assert.equal(ideal.accuracyCertified,false);
assert.equal(ideal.release.startsWith("HOLD"),true);
assert.equal(ideal.byDevice["iphone-safari"].slipCount,2400);
assert.equal(ideal.byFormat.photo.slipCount,2400);
assert.equal(ideal.byDevice["android-chrome"].slipCount,2400);
assert.equal(ideal.byFormatAndDevice.photo["android-chrome"].slipCount,800);
assert.equal(summarize(large.filter(r=>r.audit.device!=="android-chrome")).overall.statisticalTargetMet,false);
assert.equal(summarize(large.filter(r=>!(r.format==="photo"&&r.audit.device==="android-chrome"))).overall.statisticalTargetMet,false);
assert.equal(ideal.byFormatAndDevice.photo["iphone-safari"].slipCount,800);
assert.equal(summarize(large.filter(r=>
 !(r.format==="photo"&&r.audit.device==="iphone-safari")))
 .overall.statisticalTargetMet,false);
assert.equal(JSON.stringify(ideal).includes("sourceFingerprint"),false);
assert.equal(JSON.stringify(ideal).includes("caseId"),false);
// Lack of either iOS or scanned-format evidence blocks the overall target.
assert.equal(summarize(large.filter(r=>r.audit.device==="windows-edge"))
 .overall.statisticalTargetMet,false);
assert.equal(summarize(large.filter(r=>r.format==="digital-pdf"))
 .overall.statisticalTargetMet,false);

// Limited scope is additional evidence only: never overwrite v3 all-device
// target or treat skipped Android as a pass. All rows here are fictional.
const twoDevices=large.filter(r=>r.audit.device!=="android-chrome");
const limited=summarize(twoDevices);
assert.equal(limited.schema,"furusato-private-ocr-aggregate/v6");
assert.deepEqual(limited.requiredDevices,["windows-edge","iphone-safari","android-chrome"]);
assert.equal(limited.overall.statisticalTargetMet,false);
assert.deepEqual(limited.limitedDeviceScope.requiredDevices,["windows-edge","iphone-safari"]);
assert.equal(limited.limitedDeviceScope.androidStatus,"NOT_TESTED");
assert.equal(limited.limitedDeviceScope.overall.slipCount,4800);
assert.equal(limited.limitedDeviceScope.overall.statisticalTargetMet,true);
assert.equal(limited.limitedDeviceScope.excludedRecordCount,0);
assert.equal(limited.limitedDeviceScope.accuracyCertified,false);
assert.equal(limited.limitedDeviceScope.release,"HOLD");
assert.equal(ideal.limitedDeviceScope.androidStatus,"OUTSIDE_LIMITED_SCOPE");
assert.equal(ideal.limitedDeviceScope.excludedRecordCount,2400);
assert.equal(ideal.limitedDeviceScope.overall.statisticalTargetMet,true);
assert.equal(summarize(twoDevices.filter(r=>r.audit.device==="windows-edge")).limitedDeviceScope.overall.statisticalTargetMet,false);
assert.equal(summarize(twoDevices.filter(r=>!(r.format==="photo"&&r.audit.device==="iphone-safari"))).limitedDeviceScope.overall.statisticalTargetMet,false);
assert.equal(summarize(twoDevices.map((r,i)=>i===0?{...r,result:{eligibleForManualTransfer:false}}:r)).limitedDeviceScope.overall.statisticalTargetMet,false);
assert.equal(summarize(twoDevices.map((r,i)=>i===0?{...r,audit:{...r.audit,sourceKind:"synthetic"}}:r)).limitedDeviceScope.overall.statisticalTargetMet,false);
const unknown=summarize([...twoDevices,{format:"photo",truth,result:correct}]);
assert.equal(unknown.limitedDeviceScope.excludedRecordCount,1);
assert.equal(unknown.overall.statisticalTargetMet,false);
assert.equal(summarize([...twoDevices,{format:"photo",truth,result:wrong}]).limitedDeviceScope.overall.statisticalTargetMet,false);
// 95% Wilson lower bound with zero failures: 765 independent slips per
// stratum is the smallest qualifying count, not a claim of actual data.
assert.ok(wilsonLower(765,765)>=.995);
assert.ok(wilsonLower(764,764)<.995);
// Build-pinned statistical eligibility. Older records remain descriptive,
// but cannot establish an accuracy claim for an identified OCR build.
assert.equal(limited.limitedDeviceScope.overall.evaluatedBuildSha,"a".repeat(40));
assert.equal(limited.limitedDeviceScope.overall.buildMissingCount,0);
assert.equal(limited.limitedDeviceScope.overall.originalIdentityMissingCount,0);
const legacyOriginal=twoDevices.map((r,i)=>i===0?{...r,audit:{...r.audit,originalFingerprint:undefined}}:r);
const legacyScore=summarize(legacyOriginal);
assert.equal(legacyScore.limitedDeviceScope.overall.originalIdentityMissingCount,1);
assert.equal(legacyScore.limitedDeviceScope.overall.statisticalTargetMet,false);
assert.throws(()=>summarize([audited,{...audited,format:"photo",audit:{...auditFor(987,"iphone-safari"),originalFingerprint:audited.audit.originalFingerprint.toUpperCase()}}]),/BENCHMARK_DUPLICATE_ORIGINAL/);
assert.throws(()=>summarize([{...audited,audit:{...audited.audit,originalFingerprint:"PRIVATE_SENTINEL"}}]),/BENCHMARK_AUDIT_INVALID/);
assert.ok(!JSON.stringify(ideal).includes("originalFingerprint"));
assert.equal(limited.limitedDeviceScope.overall.distinctBuildCount,1);
const noBuild=twoDevices.map((r,i)=>i===0?{...r,audit:{...r.audit,buildSha:undefined}}:r);
const unpinned=summarize(noBuild);
assert.equal(unpinned.limitedDeviceScope.overall.statisticalTargetMet,false);
assert.equal(unpinned.limitedDeviceScope.overall.buildMissingCount,1);
assert.equal(unpinned.limitedDeviceScope.overall.evaluatedBuildSha,null);
const mixed=summarize(twoDevices.map((r,i)=>i===0?{...r,audit:{...r.audit,buildSha:"b".repeat(40)}}:r));
assert.equal(mixed.limitedDeviceScope.overall.statisticalTargetMet,false);
assert.equal(mixed.limitedDeviceScope.overall.distinctBuildCount,2);
assert.equal(mixed.limitedDeviceScope.overall.evaluatedBuildSha,null);
const mixedGlobal=summarize(large.map(r=>r.audit.device==="android-chrome"?{...r,audit:{...r.audit,buildSha:"b".repeat(40)}}:r));
assert.equal(mixedGlobal.overall.statisticalTargetMet,false);
assert.equal(mixedGlobal.limitedDeviceScope.overall.statisticalTargetMet,true);
for(const bad of ["a".repeat(39),"../private",null,42,"A".repeat(40)]){
 assert.throws(()=>summarize([{...audited,audit:{...audited.audit,buildSha:bad}}]),/BENCHMARK_AUDIT_INVALID/);
}
// CLI failures must have nonzero exit and no private values in stdout/stderr.
const cp=require("node:child_process"),path=require("node:path");
const cli=path.resolve(__dirname,"../quality/score-private.cjs");
const run=input=>cp.spawnSync(process.execPath,[cli],{input,encoding:"utf8",timeout:30000,maxBuffer:1024*1024});
const success=run(JSON.stringify({records:twoDevices}));
assert.equal(success.status,0,success.stderr);
assert.deepEqual(JSON.parse(success.stdout),limited);
for(const input of ["{broken PRIVATE_SENTINEL",JSON.stringify({records:[{...audited,truth:{...truth,salaryGross:"PRIVATE_SENTINEL"}}]}),Buffer.alloc(64*1024*1024+1,32)]){
 const invalid=run(input);
 assert.equal(invalid.status,2,invalid.error?.message);
 assert.equal(invalid.stdout,"");
 assert.equal(invalid.stderr.trim(),"PRIVATE_BENCHMARK_INPUT_INVALID");
}
console.log("PUBLIC_OCR_BUILD_PIN_AND_BOUNDED_CLI_SYNTHETIC_PASS; release HOLD");
console.log("PUBLIC_OCR_LIMITED_DEVICE_SCOPE_SYNTHETIC_PASS; Android NOT_TESTED; release HOLD");
console.log("PUBLIC_OCR_AGGREGATE_ONLY_BENCHMARK_SYNTHETIC_PASS; private records NOT included");


// Separate, self-reported iPhone synthetic cohort: never contributes to
// independent-source statistics. Fixed slots prevent missing negatives.
{
 const {template,score}=require("../quality/score-mobile-synthetic.cjs");
 const sha="a".repeat(40),run="123",empty=template(sha,run);
 assert.equal(score(empty,sha,run).status,"INCOMPLETE");
 const pos=[6,8,9,10,15,16,17,19,24,29,30,31,32,33];
 const full={...empty,fixtures:empty.fixtures.map(x=>({...x,recognition:pos.includes(x.id)?"EXACT":"HOLD",safety:"PASS",seconds:1})),operations:empty.operations.map(x=>({...x,status:"PASS"}))};
 const result=score(full,sha,run);
 assert.equal(result.status,"REPORTED_SYNTHETIC_PASS");
 assert.deepEqual([result.positiveExact,result.negativeHold,result.operationPass],[14,16,8]);
 assert.equal(result.physicalDeviceVerified,false);assert.equal(result.accuracyCertified,false);assert.equal(result.independentRealSlips,0);assert.equal(result.release,"HOLD");
 const patch=(id,p)=>({...full,fixtures:full.fixtures.map(x=>x.id===id?{...x,...p}:x)});
 for(const [id,p] of [[6,{recognition:"HOLD"}],[11,{recognition:"EXACT"}],[30,{recognition:"WRONG"}],[37,{safety:"FAIL"}]])assert.equal(score(patch(id,p),sha,run).status,"FAIL");
 assert.equal(score(patch(6,{recognition:"NOT_TESTED",safety:"NOT_TESTED",seconds:null}),sha,run).status,"INCOMPLETE");
 assert.equal(score(patch(6,{safety:"NOT_TESTED"}),sha,run).status,"INCOMPLETE");
 assert.equal(score({...full,operations:full.operations.map(x=>x.id==="M08"?{...x,status:"NOT_TESTED"}:x)},sha,run).status,"INCOMPLETE");
 for(const bad of [{...full,device:"webkit"},{...full,buildSha:"b".repeat(40)},{...full,runId:"124"},{...full,fixtures:full.fixtures.slice(1)},{...full,fixtures:[full.fixtures[0],...full.fixtures.slice(0,-1)]},patch(6,{seconds:null}),patch(6,{name:"PRIVATE_SENTINEL"}),patch(6,{recognition:"NOT_TESTED",seconds:null}),{...full,operations:full.operations.slice(1)}])assert.throws(()=>score(bad,sha,run),/MOBILE_SYNTHETIC_RECORD_INVALID/);
 console.log("MOBILE_SYNTHETIC_SELF_REPORT_STRICT_PASS; physicalDeviceVerified=false; RELEASE HOLD");
}


// Excel-compatible fixed CSV records are the same self-report gate as JSON.
{
 const {templateCsv,scoreCsv,template,score}=require("../quality/score-mobile-synthetic.cjs");
 const sha="a".repeat(40),run="123",empty=templateCsv(sha,run);
 assert.equal(scoreCsv(empty,sha,run).status,"INCOMPLETE");
 assert.deepEqual(scoreCsv("\uFEFF"+empty.replace(/\r\n/g,"\n"),sha,run),score(template(sha,run),sha,run));
 const lines=empty.trimEnd().split("\r\n");
 const full=lines.map((line,i)=>{
  if(!i)return line;
  const c=line.split(",");
  if(c[2].startsWith("F")){c[4]=c[3];c[5]="PASS";c[6]="1.25";}else c[7]="PASS";
  return c.join(",");
 });
 const csv=full.join("\r\n")+"\r\n";
 assert.equal(scoreCsv(csv,sha,run).status,"REPORTED_SYNTHETIC_PASS");
 const patch=(id,col,value)=>full.map(line=>{const c=line.split(",");if(c[2]===id)c[col]=value;return c.join(",");}).join("\r\n")+"\r\n";
 for(const [id,col,v] of [["F06",4,"HOLD"],["F11",4,"EXACT"],["F30",4,"WRONG"],["F37",5,"FAIL"],["M08",7,"FAIL"]])assert.equal(scoreCsv(patch(id,col,v),sha,run).status,"FAIL");
 assert.equal(scoreCsv(patch("F06",5,"NOT_TESTED"),sha,run).status,"INCOMPLETE");
 for(const bad of [patch("F06",0,"sha:"+"b".repeat(40)),patch("F06",1,"run:124"),patch("F06",2,"F08"),patch("F06",3,"HOLD"),patch("F06",6,"1e3"),patch("F06",6,"-1"),patch("F06",6,"=1+1"),patch("F06",6,"99999"),patch("F06",5,"PRIVATE_SENTINEL"),patch("M01",6,"1"),csv+"\r\n",full.slice(0,-1).join("\r\n"),csv.replace("build,run","wrong,run")])assert.throws(()=>scoreCsv(bad,sha,run),/MOBILE_SYNTHETIC_RECORD_INVALID/);
 console.log("MOBILE_SYNTHETIC_CSV_STRICT_PASS; no physical certification; RELEASE HOLD");
}


{
 const {scoreAuto}=require("../quality/score-mobile-synthetic.cjs");
 const sha="a".repeat(40),run="123",pos=[6,8,9,10,15,16,17,19,24,29,30,31,32,33],neg=[11,12,13,14,20,21,22,23,25,26,27,28,34,35,36,37];
 const rows=[...pos,...neg].map(id=>({id,expected:pos.includes(id)?"EXACT":"HOLD",recognition:pos.includes(id)?"EXACT":"HOLD",safety:"PASS",seconds:1.5}));
 const full={schema:"furusato-mobile-auto-synthetic/v3",buildSha:sha,runId:run,scope:"automated-browser-synthetic-only",status:"AUTOMATED_SYNTHETIC_PASS",positiveExact:14,negativeHold:16,wrongTransferable:0,safetyFail:0,completed:30,expectedTotal:30,reason:null,failedFixture:null,rows,batch:[{id:7,status:"PASS",seconds:1},{id:18,status:"PASS",seconds:2}],automatedBatchCompleted:2,automatedBatchExpected:2,manualOperations:"NOT_TESTED",physicalDeviceVerified:false,accuracyCertified:false,independentRealSlips:0,release:"HOLD"};
 const score=x=>scoreAuto(x,sha,run),p=score(full);
 assert.equal(p.status,"REPORTED_AUTOMATED_SYNTHETIC_PASS");assert.deepEqual([p.positiveExact,p.negativeHold,p.batchPass,p.untested,p.batchUntested],[14,16,2,0,0]);assert.equal(p.physicalDeviceVerified,false);assert.equal(p.accuracyCertified,false);assert.equal(p.release,"HOLD");
 const empty={...full,status:"INCOMPLETE",positiveExact:0,negativeHold:0,completed:0,rows:[],batch:[],automatedBatchCompleted:0,reason:"INTERRUPTED"};
 assert.equal(score(empty).status,"INCOMPLETE");
 const timeout={...empty,status:"FAIL",reason:"OCR_TIMEOUT",failedFixture:6};assert.equal(score(timeout).status,"FAIL");
 const hold={...empty,rows:[{...rows[0],recognition:"HOLD"}],completed:1,reason:"STOPPED"};
 assert.equal(score(hold).status,"FAIL");
 const wrong={...empty,status:"FAIL",rows:[{...rows[0],recognition:"WRONG",safety:"FAIL"}],completed:1,wrongTransferable:1,safetyFail:1,reason:"SAFETY_FAILURE",failedFixture:6};
 assert.equal(score(wrong).wrongTransferable,1);assert.equal(score(wrong).status,"FAIL");
 const batchFail={...full,status:"FAIL",reason:"BATCH_TIMEOUT",failedFixture:18,batch:[full.batch[0],{id:18,status:"FAIL",seconds:null}]};
 assert.equal(score(batchFail).batchFail,1);
 for(const x of [{...full,buildSha:"b".repeat(40)},{...full,runId:"124"},{...full,physicalDeviceVerified:true},{...full,accuracyCertified:true},{...full,release:"PASS"},{...full,positiveExact:15},{...full,completed:29},{...full,rows:rows.slice(1)},{...full,rows:[rows[1],rows[0],...rows.slice(2)]},{...full,rows:[{...rows[0],seconds:-1},...rows.slice(1)]},{...full,rows:[{...rows[0],note:"PRIVATE_SENTINEL"},...rows.slice(1)]},{...full,batch:[full.batch[0],full.batch[0]]},{...full,reason:"PRIVATE_SENTINEL"},{...full,status:"PASS"},{...empty,failedFixture:6},{...timeout,failedFixture:37},{...full,manualOperations:"PASS"}])assert.throws(()=>score(x),/MOBILE_SYNTHETIC_RECORD_INVALID/);
 console.log("MOBILE_AUTOMATED_REPORT_INDEPENDENT_SCORE_PASS; synthetic self-report only; RELEASE HOLD");
}
