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
// Excel-friendly ASCII CSV. All columns except the observed enums and
// elapsed seconds are fixed. No names, notes, amounts, formulas, or paths.
const CSV_HEADER="build,run,id,expected,recognition,safety,seconds,operation";
function templateCsv(sha,run){
 const b=template(sha,run),prefix=["sha:"+sha,"run:"+run];
 return [CSV_HEADER,...b.fixtures.map(x=>[...prefix,"F"+String(x.id).padStart(2,"0"),POS.includes(x.id)?"EXACT":"HOLD",x.recognition,x.safety,"",""].join(",")),
 ...b.operations.map(x=>[...prefix,x.id,"PASS","","","",x.status].join(","))].join("\r\n")+"\r\n";
}
function scoreCsv(text,sha,run){
 identity(sha,run);
 check(typeof text==="string"&&text.length<=65536);
 // Excel may produce UTF-8 BOM and CRLF. No embedded newlines, quoted
 // fields, free text, scientific notation, or arbitrary numeric coercion.
 const lines=text.replace(/^\uFEFF/,"").replace(/\r\n/g,"\n").replace(/\n$/,"").split("\n");
 check(lines.length===1+IDS.length+OPERATIONS.length&&lines.shift()===CSV_HEADER);
 const report=template(sha,run),fixtures=[],operations=[];
 for(const line of lines){
  const c=line.split(",");
  check(c.length===8&&c[0]==="sha:"+sha&&c[1]==="run:"+run);
  if(/^F[0-9]{2}$/.test(c[2])){
   const id=Number(c[2].slice(1));
   check(IDS.includes(id)&&c[3]===(POS.includes(id)?"EXACT":"HOLD")&&c[7]==="");
   check(c[6]===""||/^(?:0|[1-9][0-9]{0,4})(?:\.[0-9]{1,3})?$/.test(c[6]));
   fixtures.push({id,recognition:c[4],safety:c[5],seconds:c[6]===""?null:Number(c[6])});
  }else{
   check(OPERATIONS.includes(c[2])&&c[3]==="PASS"&&c[4]===""&&c[5]===""&&c[6]==="");
   operations.push({id:c[2],status:c[7]});
  }
 }
 return score({...report,fixtures,operations},sha,run);
}
// Independently recompute the browser's automatic report, never trust its
// totals or certify a physical device from a self-reported JSON file.
const AUTO_BATCH=Object.freeze([7,18]);
const AUTO_IDS=Object.freeze([...POS,...NEG]);
const AUTO_INTERRUPTED=new Set(["STOPPED","PAGE_HIDDEN","INTERRUPTED"]);
const TIMEOUT_STAGES=new Set(["OCR_WORKER_INIT_TIMEOUT","OCR_WORKER_RECOGNIZE_TIMEOUT","OCR_WORKER_PARAMETERS_TIMEOUT","OCR_WORKER_TERMINATE_TIMEOUT"]);
 const TIMEOUT_PHASES=new Set(["RAW_VETO","ORIGINAL","ENHANCED","SEPARATE_CROP","FIELD_CROP","BILINGUAL_CROP","GRID_DIGIT","GRID_HEADER","GRID_LABEL","JPN_INIT_START","JPN_INIT_CORE","JPN_INIT_MODEL","JPN_INIT_API","ENG_INIT_START","ENG_INIT_CORE","ENG_INIT_MODEL","ENG_INIT_API"]);
 const TIMEOUT_CODES=new Set(["OCR_HARNESS_TIMEOUT",...Array.from(TIMEOUT_STAGES).flatMap(stage=>[stage,...Array.from(TIMEOUT_PHASES,phase=>stage+":"+phase)])]);
const AUTO_FAILURES=new Set([...TIMEOUT_CODES,"OCR_TIMEOUT","BATCH_TIMEOUT","FIXTURE_FETCH_FAILED","FIXTURE_TYPE_INVALID","FIXTURE_BYTES_INVALID","FIXTURE_ASSIGN_FAILED","SYNTHETIC_ASSERTION_FAILED","AUTOMATION_ERROR","SAFETY_FAILURE"]);
function scoreAuto(input,sha,run){
 identity(sha,run);
 check(exact(input,["schema","buildSha","runId","scope","status","positiveExact","negativeHold","wrongTransferable","safetyFail","completed","expectedTotal","reason","failedFixture","rows","batch","automatedBatchCompleted","automatedBatchExpected","manualOperations","physicalDeviceVerified","accuracyCertified","independentRealSlips","release"]));
 check(input.schema==="furusato-mobile-auto-synthetic/v3"&&input.buildSha===sha&&input.runId===run&&input.scope==="automated-browser-synthetic-only");
 check(input.manualOperations==="NOT_TESTED"&&input.physicalDeviceVerified===false&&input.accuracyCertified===false&&input.independentRealSlips===0&&input.release==="HOLD");
 const {rows,batch,reason,failedFixture}=input;
 check(Array.isArray(rows)&&rows.length<=AUTO_IDS.length&&Array.isArray(batch)&&batch.length<=AUTO_BATCH.length&&(rows.length===AUTO_IDS.length||batch.length===0));
 check(reason===null||AUTO_INTERRUPTED.has(reason)||AUTO_FAILURES.has(reason));
 check(failedFixture===null||AUTO_IDS.includes(failedFixture)||AUTO_BATCH.includes(failedFixture));
 const timeOk=n=>Number.isFinite(n)&&n>=0&&n<=86400;
 let positiveExact=0,positiveHold=0,negativeHold=0,wrongTransferable=0,safetyFail=0,batchPass=0,batchFail=0;
 for(let i=0;i<rows.length;i++){
  const x=rows[i],id=AUTO_IDS[i],expected=POS.includes(id)?"EXACT":"HOLD";
  check(exact(x,["id","expected","recognition","safety","seconds"])&&x.id===id&&x.expected===expected&&["EXACT","HOLD","WRONG"].includes(x.recognition)&&["PASS","FAIL"].includes(x.safety)&&timeOk(x.seconds));
  // Negative eligible candidates are always classified WRONG by the browser.
  check(!(expected==="HOLD"&&x.recognition==="EXACT"));
  check(x.recognition!=="WRONG"||x.safety==="FAIL");
  if(expected==="EXACT"&&x.recognition==="EXACT")positiveExact++;
  if(expected==="EXACT"&&x.recognition==="HOLD")positiveHold++;
  if(expected==="HOLD"&&x.recognition==="HOLD")negativeHold++;
  if(x.recognition==="WRONG")wrongTransferable++;
  if(x.safety==="FAIL"){safetyFail++;check(i===rows.length-1&&batch.length===0&&reason==="SAFETY_FAILURE"&&failedFixture===id);}
 }
 for(let i=0;i<batch.length;i++){
  const x=batch[i];
  check(exact(x,["id","status","seconds"])&&x.id===AUTO_BATCH[i]&&["PASS","FAIL"].includes(x.status));
  check(x.status==="PASS"?timeOk(x.seconds):x.seconds===null);
  if(x.status==="PASS")batchPass++;else{batchFail++;check(i===batch.length-1&&AUTO_FAILURES.has(reason)&&failedFixture===x.id);}
 }
 if(reason==="SAFETY_FAILURE")check(safetyFail===1);
 if(reason===null)check(rows.length===30&&batch.length===2&&failedFixture===null);
 if(AUTO_INTERRUPTED.has(reason))check(failedFixture===null);
 if(failedFixture!==null){
  const ids=[...AUTO_IDS,...AUTO_BATCH],done=rows.length+batch.length;
  check(AUTO_FAILURES.has(reason)&&(ids[done]===failedFixture||ids[done-1]===failedFixture));
 }
 const complete=rows.length===30&&batch.length===2&&reason===null;
 const pass=complete&&positiveExact===14&&negativeHold===16&&safetyFail===0&&wrongTransferable===0&&batchPass===2;
 const reported=pass?"AUTOMATED_SYNTHETIC_PASS":AUTO_INTERRUPTED.has(reason)?"INCOMPLETE":complete||reason?"FAIL":"INCOMPLETE";
 check(input.status===reported&&input.positiveExact===positiveExact&&input.negativeHold===negativeHold&&input.wrongTransferable===wrongTransferable&&input.safetyFail===safetyFail&&input.completed===rows.length&&input.expectedTotal===30&&input.automatedBatchCompleted===batch.length&&input.automatedBatchExpected===2);
 // A measured failure remains a failure even if a subsequent interruption
 // made the browser's progress report incomplete.
 const status=positiveHold||wrongTransferable||safetyFail||batchFail||AUTO_FAILURES.has(reason)?"FAIL":pass?"REPORTED_AUTOMATED_SYNTHETIC_PASS":"INCOMPLETE";
 return {schema:"furusato-mobile-auto-summary/v1",buildSha:sha,runId:run,status,reportedStatus:reported,positiveExact,positiveHold,negativeHold,wrongTransferable,safetyFail,batchPass,batchFail,untested:30-rows.length,batchUntested:2-batch.length,reason,failedFixture,manualOperations:"NOT_TESTED",physicalDeviceVerified:false,accuracyCertified:false,independentRealSlips:0,androidStatus:"NOT_TESTED",release:"HOLD"};
}
module.exports=Object.freeze({template,score,templateCsv,scoreCsv,scoreAuto});
if(require.main===module){
 try{
  const [mode,sha,run,...rest]=process.argv.slice(2);check(rest.length===0);identity(sha,run);
  if(mode==="--template")console.log(JSON.stringify(template(sha,run),null,2));
  else if(mode==="--template-csv")process.stdout.write(templateCsv(sha,run));
  else if(mode==="--score"||mode==="--score-csv"||mode==="--score-auto"){
   const fs=require("node:fs"),buf=Buffer.alloc(65537);let n=0,k;
   while(n<buf.length&&(k=fs.readSync(0,buf,n,buf.length-n,null))>0)n+=k;
   check(n<buf.length);
   const input=buf.subarray(0,n).toString("utf8");
   const result=mode==="--score-csv"?scoreCsv(input,sha,run):mode==="--score-auto"?scoreAuto(JSON.parse(input.replace(/^\uFEFF/,"")),sha,run):score(JSON.parse(input),sha,run);
   console.log(JSON.stringify(result,null,2));
  }else check(false);
 }catch(_){console.error("MOBILE_SYNTHETIC_RECORD_INVALID");process.exitCode=2;}
}
