"use strict";
/*
 * Offline aggregate-only quality scoring. Run with private truth records
 * ONLY on the owner's machine. Never upload real source documents, names,
 * truth values or OCR outputs to GitHub/CI/Artifacts.
 */
const FIELDS=Object.freeze([
 "salaryGross","salaryIncomeReference","deductionsReference","socialInsurance"
]);
const FORMATS=Object.freeze(["digital-pdf","scan-pdf","photo"]);
const REQUIRED_DEVICES=Object.freeze(["windows-edge","iphone-safari","android-chrome"]);
const DEVICES=Object.freeze([...REQUIRED_DEVICES,"other"]);
// Owner's current physical acceptance scope; NOT a replacement for the
// all-device statistical target. No claim about untested Android.
const SCOPED_DEVICES=Object.freeze(["windows-edge","iphone-safari"]);
const CASE_ID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const MAX_RECORDS=100000;
// Only these values and the income year count towards field accuracy.
// Personal identifiers, employer, address and other unrelated OCR text
// are never scored, persisted or required for the statistical target.
const QUALITY_SCOPE="INCOME_YEAR_AND_FOUR_AMOUNTS_ONLY";
function wilsonLower(success,total){
 if(total===0)return null;
 const z=1.959963984540054,p=success/total,v=z*z;
 return Math.max(0,(p+v/(2*total)-z*Math.sqrt(
  (p*(1-p)+v/(4*total))/total))/(1+v/total));
}
function category(){
 return {slips:0,fieldCount:0,fieldCorrect:0,yearCorrect:0,
  wholeSlipCorrect:0,unsafeTransfer:0,held:0,auditedReal:0,
  buildMissing:0,builds:new Set(),originalMissing:0};
}
function summarize(records){
 if(!Array.isArray(records)||records.length===0||
    records.length>MAX_RECORDS)throw Error("BENCHMARK_RECORD_COUNT_INVALID");
 const scoped=category(),scopedGroups=Object.fromEntries(FORMATS.map(f=>[f,category()]));
 const overall=category(),groups=Object.fromEntries(
  FORMATS.map(f=>[f,category()])),
  devices=Object.fromEntries(DEVICES.map(d=>[d,category()])),
  strata=Object.fromEntries(FORMATS.map(f=>[f,Object.fromEntries(
    DEVICES.map(d=>[d,category()]))])),
  seenCases=new Set(),seenFingerprints=new Set(),seenOriginals=new Set();
 for(const item of records){
  if(!item||!FORMATS.includes(item.format)||!item.truth||
     typeof item.truth!=="object"||Array.isArray(item.truth)||
     !item.result||typeof item.result!=="object"||
     ![2025,2026].includes(item.truth.year))
    throw Error("BENCHMARK_SCHEMA_INVALID");
  for(const key of FIELDS){
   const value=item.truth[key];
   if(!Number.isSafeInteger(value)||value<0||value>1000000000000)
    throw Error("BENCHMARK_TRUTH_INVALID");
  }
  const result=item.result;
  // Missing or malformed OCR output must never be counted as a legitimate
  // deliberate HOLD: otherwise a broken integration can inflate safety.
  if(typeof result.eligibleForManualTransfer!=="boolean"||
     (result.autoApproved!==undefined&&result.autoApproved!==false)||
     (result.eligibleForManualTransfer&&
       (![2025,2026].includes(result.year)||
        !result.candidates||typeof result.candidates!=="object"||
        FIELDS.some(k=>!Number.isSafeInteger(result.candidates[k])))))
    throw Error("BENCHMARK_RESULT_INVALID");
  const audit=item.audit;
  let auditedReal=false;
  if(audit!==undefined){
    if(!audit||typeof audit!=="object"||Array.isArray(audit)||
      !CASE_ID.test(audit.caseId||"")||
      !/^[0-9a-f]{64}$/i.test(audit.sourceFingerprint||"")||
      (audit.originalFingerprint!==undefined&&(typeof audit.originalFingerprint!=="string"||!(/^[0-9a-f]{64}$/i.test(audit.originalFingerprint))))||
      !DEVICES.includes(audit.device)||
      !["real","synthetic"].includes(audit.sourceKind)||
      typeof audit.independentTruthVerified!=="boolean"||
      (audit.buildSha!==undefined&&(typeof audit.buildSha!=="string"||!(/^[0-9a-f]{40}$/.test(audit.buildSha)))))
      throw Error("BENCHMARK_AUDIT_INVALID");
    // Random local IDs only: never derive them from names, paths or hashes.
    const caseId=audit.caseId.toLowerCase();
    if(seenCases.has(caseId))throw Error("BENCHMARK_DUPLICATE_CASE");
    seenCases.add(caseId);
    // A keyed HMAC digest of the original local file detects accidentally
    // counting repeated reads under different random case IDs.
    const fingerprint=audit.sourceFingerprint.toLowerCase();
    if(seenFingerprints.has(fingerprint))
      throw Error("BENCHMARK_DUPLICATE_SOURCE");
    seenFingerprints.add(fingerprint);
    // A local registry-assigned random original ID is HMACed separately
    // from file bytes. This catches declared re-scans/rephotos across strata.
    // Missing original identity is descriptive only, never gate evidence.
    if(audit.originalFingerprint!==undefined){
      const original=audit.originalFingerprint.toLowerCase();
      if(seenOriginals.has(original))throw Error("BENCHMARK_DUPLICATE_ORIGINAL");
      seenOriginals.add(original);
    }
    if(audit.independentTruthVerified){
      const second=audit.secondEntry;
      if(!second||typeof second!=="object"||
        second.year!==item.truth.year||
        FIELDS.some(k=>second[k]!==item.truth[k]))
        throw Error("BENCHMARK_TRUTH_DISAGREEMENT");
    }
    auditedReal=audit.sourceKind==="real"&&
      audit.independentTruthVerified===true;
  }
  const transfer=result.eligibleForManualTransfer===true;
  const yearMatch=transfer&&result.year===item.truth.year;
  let exact=0;
  for(const key of FIELDS)if(transfer&&
    Number.isSafeInteger(result.candidates?.[key])&&
    result.candidates[key]===item.truth[key])exact++;
  const whole=yearMatch&&exact===FIELDS.length;
  for(const c of [overall,groups[item.format],
    ...(audit?[devices[audit.device],strata[item.format][audit.device]]:[]),
    ...(audit&&SCOPED_DEVICES.includes(audit.device)?[scoped,scopedGroups[item.format]]:[])]){
   c.slips++;
   if(auditedReal)c.auditedReal++;
   if(audit?.buildSha)c.builds.add(audit.buildSha);else c.buildMissing++;
   if(!audit?.originalFingerprint)c.originalMissing++;
   c.fieldCount+=FIELDS.length;
   c.fieldCorrect+=exact;
   if(yearMatch)c.yearCorrect++;
   if(whole)c.wholeSlipCorrect++;
   if(transfer&&!whole)c.unsafeTransfer++;
   if(!transfer)c.held++;
  }
 }
 const prepare=c=>({
  slipCount:c.slips,
  fieldCount:c.fieldCount,
  fieldCorrect:c.fieldCorrect,
  fieldExactRate:c.fieldCount?c.fieldCorrect/c.fieldCount:null,
  fieldWilson95Lower:wilsonLower(c.fieldCorrect,c.fieldCount),
  yearCorrect:c.yearCorrect,
  fullSlipCorrect:c.wholeSlipCorrect,
  fullSlipExactRate:c.slips?c.wholeSlipCorrect/c.slips:null,
  fullSlipWilson95Lower:wilsonLower(c.wholeSlipCorrect,c.slips),
  unsafeTransferCount:c.unsafeTransfer,
  holdCount:c.held,
  holdRate:c.slips?c.held/c.slips:null,
  independentlyCheckedRealCount:c.auditedReal,
  targetRate:0.995,
  buildMissingCount:c.buildMissing,
  distinctBuildCount:c.builds.size,
  originalIdentityMissingCount:c.originalMissing,
  evaluatedBuildSha:c.buildMissing===0&&c.builds.size===1?[...c.builds][0]:null,
  // These are descriptive numbers, not proof of independent truth
  // provenance, device coverage, or achieved commercial accuracy.
  statisticalTargetMet:c.slips>0&&c.auditedReal===c.slips&&
   c.buildMissing===0&&c.builds.size===1&&c.originalMissing===0&&
   c.unsafeTransfer===0&&
   wilsonLower(c.fieldCorrect,c.fieldCount)>=.995&&
   wilsonLower(c.wholeSlipCorrect,c.slips)>=.995
 });
 const byFormat=Object.fromEntries(FORMATS.map(f=>[f,prepare(groups[f])]));
 const byDevice=Object.fromEntries(DEVICES.map(d=>[d,prepare(devices[d])]));
 const byFormatAndDevice=Object.fromEntries(FORMATS.map(f=>[f,
   Object.fromEntries(DEVICES.map(d=>[d,prepare(strata[f][d])]))]));
 const overallResult=prepare(overall);
 // Accuracy inferred from a single PDF type or only desktop tests is not
 // a scientifically valid 99.5%-across-formats/devices claim.
 overallResult.statisticalTargetMet=
   overallResult.statisticalTargetMet&&
   FORMATS.every(f=>byFormat[f].statisticalTargetMet)&&
   REQUIRED_DEVICES.every(d=>byDevice[d].statisticalTargetMet)&&
   FORMATS.every(f=>REQUIRED_DEVICES.every(
     d=>byFormatAndDevice[f][d].statisticalTargetMet));
 const scopedByFormat=Object.fromEntries(FORMATS.map(f=>[f,prepare(scopedGroups[f])]));
 const scopedOverall=prepare(scoped);
 // Excluded rows are explicit. An unsafe transfer anywhere blocks the
 // limited-scope gate too; unaudited/other-device rows cannot boost it.
 scopedOverall.statisticalTargetMet=scopedOverall.statisticalTargetMet&&
   overall.unsafeTransfer===0&&
   FORMATS.every(f=>scopedByFormat[f].statisticalTargetMet)&&
   SCOPED_DEVICES.every(d=>byDevice[d].statisticalTargetMet)&&
   FORMATS.every(f=>SCOPED_DEVICES.every(d=>byFormatAndDevice[f][d].statisticalTargetMet));
 return {
  schema:"furusato-private-ocr-aggregate/v6",
  requiredDevices:REQUIRED_DEVICES.slice(),
  qualityScope:QUALITY_SCOPE,
  evaluatedMonetaryFields:FIELDS.slice(),
  overall:overallResult,
  byFormat,
  byDevice,
  byFormatAndDevice,
  limitedDeviceScope:{
   requiredDevices:SCOPED_DEVICES.slice(),excludedDevice:"android-chrome",
   androidStatus:devices["android-chrome"].slips===0?"NOT_TESTED":"OUTSIDE_LIMITED_SCOPE",
   excludedRecordCount:overall.slips-scoped.slips,
   overall:scopedOverall,byFormat:scopedByFormat,
   accuracyCertified:false,release:"HOLD"
  },
  sourceTextPersisted:false,sourceValuesIncluded:false,
  accuracyCertified:false,
  // Self-declared independent truth entry and device metadata remain
  // subject to external audit; numerical thresholds never authorize release.
  release:"HOLD_INDEPENDENT_TRUTH_AND_DEVICE_AUDIT_REQUIRED"
 };
}
// Owner-side planning from the same validated records, not imported aggregate
// claims. Future counts assume every additional slip is independently exact.
function planCoverage(records,buildSha){
 if(typeof buildSha!=="string"||!/^[0-9a-f]{40}$/.test(buildSha)||
    !Array.isArray(records)||records.length>MAX_RECORDS)throw Error("COVERAGE_INPUT_INVALID");
 const summary=records.length?summarize(records):null;
 const remainingCapacity=MAX_RECORDS-records.length;
 const minAdditional=(correct,total,perSlip)=>{
  const ok=x=>total+perSlip*x>0&&wilsonLower(correct+perSlip*x,total+perSlip*x)>=.995;
  if(ok(0))return 0;
  if(!ok(remainingCapacity))return null;
  let lo=0,hi=remainingCapacity;
  while(hi-lo>1){const mid=Math.floor((lo+hi)/2);if(ok(mid))hi=mid;else lo=mid;}
  return hi;
 };
 const rows=[];
 for(const format of FORMATS)for(const device of SCOPED_DEVICES){
  const c=summary?.byFormatAndDevice[format][device]??{
   slipCount:0,fullSlipCorrect:0,fieldCount:0,fieldCorrect:0,holdCount:0,
   independentlyCheckedRealCount:0,originalIdentityMissingCount:0,buildMissingCount:0,distinctBuildCount:0};
  const n=c.slipCount,blockers=[];
  if(summary?.overall.unsafeTransferCount)blockers.push("UNSAFE_TRANSFER_REVIEW_REQUIRED");
  if(c.independentlyCheckedRealCount!==n)blockers.push("INDEPENDENT_REAL_EVIDENCE_MISSING");
  if(c.originalIdentityMissingCount)blockers.push("ORIGINAL_IDENTITY_MISSING");
  if(n&&(c.buildMissingCount||c.distinctBuildCount!==1||c.evaluatedBuildSha!==buildSha))
   blockers.push("BUILD_MISMATCH_OR_MISSING");
  const full=minAdditional(c.fullSlipCorrect,n,1);
  const field=minAdditional(c.fieldCorrect,c.fieldCount,4);
  if(full===null||field===null)blockers.push("RECORD_CAPACITY_INSUFFICIENT");
  rows.push({format,device,recordCount:n,fullSlipCorrect:c.fullSlipCorrect,holdCount:c.holdCount,
   additionalExactIfAllFutureExact:blockers.length?null:Math.max(full,field),blockers});
 }
 const candidateTotal=rows.some(x=>x.additionalExactIfAllFutureExact===null)?null:
  rows.reduce((s,x)=>s+x.additionalExactIfAllFutureExact,0);
 const capacityBlocked=rows.some(x=>x.blockers.includes("RECORD_CAPACITY_INSUFFICIENT"))||
  candidateTotal!==null&&candidateTotal>remainingCapacity;
 return {schema:"furusato-private-coverage-plan/v1",evaluatedBuildSha:buildSha,
  requiredDevices:SCOPED_DEVICES.slice(),targetRate:.995,rows,remainingCapacity,
  excludedRecordCount:summary?.limitedDeviceScope.excludedRecordCount??0,
  additionalExactTotal:capacityBlocked?null:candidateTotal,capacityBlocked,
  androidStatus:summary?.limitedDeviceScope.androidStatus??"NOT_TESTED",
  accuracyCertified:false,release:"HOLD"};
}
module.exports={summarize,wilsonLower,FIELDS,FORMATS,planCoverage};
if(require.main===module){
 const maxBytes=64*1024*1024;
 let chunks=[],bytes=0,over=false;
 process.stdin.on("data",chunk=>{
  if(over)return;
  bytes+=chunk.length;
  if(bytes>maxBytes){over=true;chunks=[];return;}
  chunks.push(chunk);
 });
 process.stdin.on("end",()=>{
  try{
   if(over)throw Error("TOO_LARGE");
   const json=JSON.parse(Buffer.concat(chunks,bytes).toString("utf8"));
   console.log(JSON.stringify(summarize(json.records)));
  }catch(_){
   // Never log the input or individual sensitive values.
   console.error("PRIVATE_BENCHMARK_INPUT_INVALID");
   process.exitCode=2;
  }
 });
 process.stdin.on("error",()=>{
  console.error("PRIVATE_BENCHMARK_INPUT_INVALID");
  process.exitCode=2;
 });
}