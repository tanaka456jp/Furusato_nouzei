"use strict";
// Same-runner paired comparison; no retries, no private input, no product changes.
const assert=require("node:assert/strict");
const {spawnSync}=require("node:child_process");
const path=require("node:path");
const {performance}=require("node:perf_hooks");
const fs=require("node:fs");
const target=path.join(__dirname,"test-webkit-format-candidates.cjs");
function memory(){
 const read=file=>{try{return fs.readFileSync("/sys/fs/cgroup/"+file,"utf8").trim()}catch{return null}};
 const current=read("memory.current"),peak=read("memory.peak"),events=read("memory.events");
 const numeric=v=>v!==null&&/^\d+$/.test(v)?Number(v):null;
 const oom=events?.match(/^oom_kill (\d+)$/m);
 return {currentBytes:numeric(current),peakBytes:numeric(peak),oomKill:oom?Number(oom[1]):null};
}
function compare({event,env,spawn=spawnSync,clock=()=>performance.now(),sample=memory,emit=x=>console.log(JSON.stringify(x))}){
 assert.ok(event==="push"||event==="pull_request","Research CI event required");
 assert.notEqual(env.FURUSATO_BROWSER_CHANNEL,"msedge");
 const order=event==="push"?["continuous","fresh"]:["fresh","continuous"];
 const rows=[];
 for(const mode of order){
  const before=sample(),start=clock();
  emit({schema:"web-legacy-paired-begin/v1",mode,buildSha:env.GITHUB_SHA,release:"HOLD"});
  const child=spawn(process.execPath,[target],{env:{...env,FURUSATO_WEBKIT_FRESH_BROWSER:mode==="fresh"?"1":"0"},stdio:"inherit",timeout:720000,killSignal:"SIGKILL"});
  const row={mode,wallMs:Math.round(clock()-start),status:child.status===0&&!child.error&&!child.signal?"PASS":"FAIL",exitCode:Number.isInteger(child.status)?child.status:null,termination:child.error?.code==="ETIMEDOUT"?"TIMEOUT":child.error?"SPAWN_ERROR":child.signal?"SIGNAL":"EXIT",before,after:sample()};
  rows.push(row);
  emit({schema:"web-legacy-paired-trial/v1",...row,release:"HOLD"});
 }
 const passed=rows.every(x=>x.status==="PASS");
 emit({schema:"web-legacy-paired-comparison/v1",buildSha:env.GITHUB_SHA,event,order,rows,status:passed?"PASS":"FAIL",release:"HOLD"});
 return passed?0:1;
}
function selfTest(){
 for(const event of ["push","pull_request"])for(const failures of [[],[0],[1],[0,1]]){
  const calls=[],out=[];let t=0;
  const rc=compare({event,env:{GITHUB_SHA:"synthetic-test"},clock:()=>t+=100,sample:()=>({currentBytes:null,peakBytes:null,oomKill:null}),emit:x=>out.push(x),spawn:(exe,args,opts)=>{
   assert.equal(exe,process.execPath);assert.deepEqual(args,[target]);assert.equal(opts.timeout,720000);
   const i=calls.length;calls.push(opts.env.FURUSATO_WEBKIT_FRESH_BROWSER);
   return {status:failures.includes(i)?1:0,signal:null};
  }});
  assert.deepEqual(calls,event==="push"?["0","1"]:["1","0"]);
  assert.equal(rc,failures.length?1:0);assert.equal(out.at(-1).rows.length,2);
  assert.equal(out.at(-1).status,failures.length?"FAIL":"PASS");
 }
 for(const outcome of [{status:null,error:{code:"ETIMEDOUT"}},{status:null,signal:"SIGKILL"},{status:null,error:{code:"ENOENT"}}]){
  let n=0;const out=[];
  assert.equal(compare({event:"push",env:{},sample:()=>null,clock:()=>0,emit:x=>out.push(x),spawn:()=>n++===0?outcome:{status:0}}),1);
  assert.equal(n,2);assert.equal(out.at(-1).rows[0].status,"FAIL");
 }
 console.log("LEGACY_WEBKIT_PAIRED_ORCHESTRATOR_SELF_TEST_PASS");
}
if(require.main===module){
 if(process.argv.length===3&&process.argv[2]==="--self-test")selfTest();
 else{assert.equal(process.argv.length,2);process.exitCode=compare({event:process.env.GITHUB_EVENT_NAME,env:process.env});}
}
module.exports={compare,selfTest};
