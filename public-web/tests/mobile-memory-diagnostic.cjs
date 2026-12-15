"use strict";
const fs=require("node:fs");
// Fixed synthetic checkpoint telemetry only; never log arbitrary page messages.
function mobileMemoryEvent(text){
 const match=/^MOBILE_QA_(BEGIN|CHECKPOINT|READ_FAILURE|READ_PHASE|MEMORY_DETAIL) ([0-9]{1,2})(?: ([A-Z_]+|[0-9]{1,2}))?$/.exec(text);
 const batch=/^MOBILE_QA_BATCH_READ_FAILURE (7|18) ([12]) ([A-Z_]+) ([A-Z_]+)$/.exec(text);
 const batchDetail=/^MOBILE_QA_BATCH_MEMORY_DETAIL (7|18) ([12]) (WASM_BOUNDS|WASM_OOM|WASM_GROWTH_DENIED)$/.exec(text);
 if(batchDetail)return {event:"BATCH_MEMORY_DETAIL",id:Number(batchDetail[1]),page:Number(batchDetail[2]),value:batchDetail[3]};
 if(!match&&!batch)return null;
 const codes=new Set(["OCR_WORKER_INIT","OCR_WORKER_RECOGNIZE","OCR_WORKER_RECOGNIZE_IMAGE_READ","OCR_WORKER_RECOGNIZE_FILE_READ","OCR_WORKER_RECOGNIZE_RUNTIME","OCR_WORKER_RECOGNIZE_WASM_MEMORY","OCR_WORKER_RECOGNIZE_WASM_TRAP","OCR_WORKER_RECOGNIZE_WASM_EXCEPTION","OCR_WORKER_RECOGNIZE_JS_TYPE","OCR_WORKER_RECOGNIZE_JS_RANGE","OCR_WORKER_RECOGNIZE_ENCODE","OCR_WORKER_PARAMETERS","OCR_WORKER_TERMINATE","OCR_WORKER_INIT_TIMEOUT","OCR_WORKER_RECOGNIZE_TIMEOUT","OCR_WORKER_PARAMETERS_TIMEOUT","OCR_WORKER_TERMINATE_TIMEOUT","BILINGUAL_RECHECK_FAILED","BATCH_PAGE_READ"]);
 const phases=new Set(["RAW_VETO","ORIGINAL","ENHANCED","SEPARATE_CROP","FIELD_CROP","BILINGUAL_CROP","GRID_DIGIT","GRID_HEADER","GRID_LABEL","JPN_INIT_START","JPN_INIT_CORE","JPN_INIT_MODEL","JPN_INIT_API","ENG_INIT_START","ENG_INIT_CORE","ENG_INIT_MODEL","ENG_INIT_API"]);
 if(batch){
  const [,id,page,code,phase]=batch;
  if(!codes.has(code)||!(phases.has(phase)||phase==="NONE"))return null;
  return {event:"BATCH_READ_FAILURE",id:Number(id),page:Number(page),value:code,phase};
 }
 const [,event,id,value]=match;
 if(event==="BEGIN"&&value!==undefined)return null;
 if(event==="CHECKPOINT"&&(!value||!/^\d{1,2}$/.test(value)))return null;
 if(event==="READ_FAILURE"&&!codes.has(value))return null;
 if(event==="READ_PHASE"&&!phases.has(value))return null;
 if(event==="MEMORY_DETAIL"&&!["WASM_BOUNDS","WASM_OOM","WASM_GROWTH_DENIED"].includes(value))return null;
 return {event,id:Number(id),value:event==="CHECKPOINT"?Number(value):value??null};
}
function mobileMemory(){
 const read=file=>{try{return fs.readFileSync("/sys/fs/cgroup/"+file,"utf8").trim()}catch{return null}};
 const n=v=>v!==null&&/^\d+$/.test(v)?Number(v):null;
 const oom=read("memory.events")?.match(/^oom_kill (\d+)$/m);
 return {currentBytes:n(read("memory.current")),cumulativePeakBytes:n(read("memory.peak")),oomKill:oom?Number(oom[1]):null};
}
// Track only validated synthetic event codes and case counts. A crash may
// occur between navigation and the next BEGIN; do not guess the next ID.
function mobileProgress(){
 let activeId=null,completedSingle=0,completedBatch=0,lastPhase=null;
 const singles=new Set([6,8,9,10,11,12,13,14,15,16,17,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]);
 const batches=new Set([7,18]);
 return {
  observe(event){
   if(!event)return;
   if(event.event==="BEGIN"&&(singles.has(event.id)||batches.has(event.id))){
    activeId=event.id;lastPhase=null;
   }else if(event.event==="CHECKPOINT"&&Number.isInteger(event.id)&&Number.isInteger(event.value)&&event.id>=completedSingle&&event.id<=30&&event.value>=completedBatch&&event.value<=2&&
     (event.id===completedSingle+1&&event.value===completedBatch&&singles.has(activeId)||event.id===completedSingle&&event.value===completedBatch+1&&batches.has(activeId))){
    completedSingle=event.id;completedBatch=event.value;activeId=null;lastPhase=null;
   }else if(event.event==="READ_PHASE"&&activeId!==null&&event.id===activeId)lastPhase=event.value;
   else if(event.event==="BATCH_READ_FAILURE"&&activeId!==null&&event.id===activeId)lastPhase=event.phase==="NONE"?null:event.phase;
  },
  snapshot(){return {activeId,completedSingle,completedBatch,lastReportedFailurePhase:lastPhase};}
 };
}
module.exports={mobileMemoryEvent,mobileMemory,mobileProgress};
