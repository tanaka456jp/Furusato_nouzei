"use strict";
// Separate manual synthetic QA artifact; never modify the automatic site.
const fs=require("node:fs"),path=require("node:path"),os=require("node:os"),crypto=require("node:crypto"),assert=require("node:assert/strict");
const {build}=require("./build-remote-mobile-qa.cjs");
const root=path.resolve(__dirname,"..");
const sha=b=>crypto.createHash("sha256").update(b).digest("hex");
function buildManual(out){
 assert.ok(path.isAbsolute(out)&&out!==root&&!out.startsWith(root+path.sep)&&!fs.existsSync(out));
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),"furusato-manual-"));
 try{
  const stage=path.join(temp,"site");build(stage);
  const m=JSON.parse(fs.readFileSync(path.join(stage,"QA_SITE_MANIFEST.json"),"utf8"));
  const packageManifest=JSON.parse(fs.readFileSync(path.join(root,"MOBILE_QA_MANIFEST.json"),"utf8"));
  const files=new Map();
  for(const e of m.files){
   const b=fs.readFileSync(path.join(stage,e.path));
   assert.equal(b.length,e.size);assert.equal(sha(b),e.sha256);
   if(e.path!=="__qa/mobile-auto.js")files.set(e.path,b);
  }
  for(const e of packageManifest.files.filter(e=>/^qa-fixtures\/0[1-5]-[A-Za-z0-9_.-]+$/.test(e.path))){
   const b=fs.readFileSync(path.join(root,e.path));assert.equal(b.length,e.size);assert.equal(sha(b),e.sha256);
   files.set("__qa/"+e.path,b);
  }
  const fixtures=[...files.keys()].filter(n=>/^__qa\/qa-fixtures\/[0-9]{2}-/.test(n)).sort();
  assert.equal(fixtures.length,37);
  assert.deepEqual(fixtures.map(n=>Number(n.split("/").pop().slice(0,2))),Array.from({length:37},(_,i)=>i+1));
  let html=files.get("index.html").toString("utf8");
  function one(a,b){assert.equal(html.split(a).length,2);html=html.replace(a,b);}
  one("架空資料専用・iPhone OCR自動検証","架空資料専用・iPhone 手動検証");
  one('src="./__qa/mobile-auto.js"','src="./__qa/manual.js"');
  for(const id of ["slipFile","batchPdf"])one('id="'+id+'" type="file"','id="'+id+'" hidden inert tabindex="-1" type="file"');
  files.set("index.html",Buffer.from(html));
  files.set("__qa/remote.css",Buffer.from('#qaProduct[hidden]{display:none!important} input[type=file]{display:none!important} #manualQa{max-width:60rem;margin:1rem auto;padding:1rem} #manualQa button,#manualQa select{margin:.25rem;max-width:100%} #manualStatus{overflow-wrap:anywhere}\n'));
  files.set("__qa/manual.js",fs.readFileSync(path.join(__dirname,"../quality/manual-remote.js")));
  files.set("__qa/manual-fixtures.json",Buffer.from(JSON.stringify(fixtures.map(n=>({path:n,size:files.get(n).length,sha256:sha(files.get(n))})))+"\n"));
  const manifest={schema:"furusato-remote-manual-synthetic-qa/v1",sourceBuildSha:m.sourceBuildSha,sourceRunId:m.sourceRunId,syntheticOnly:true,release:"HOLD",files:[...files].map(([p,b])=>({path:p,size:b.length,sha256:sha(b)})).sort((a,b)=>a.path.localeCompare(b.path))};
  files.set("QA_SITE_MANIFEST.json",Buffer.from(JSON.stringify(manifest,null,2)+"\n"));
  fs.mkdirSync(out);
  for(const [n,b] of files){const p=path.join(out,n);fs.mkdirSync(path.dirname(p),{recursive:true});fs.writeFileSync(p,b,{flag:"wx"});}
  return {status:"REMOTE_MANUAL_SYNTHETIC_QA_BUILT_NOT_DEPLOYED",buildSha:m.sourceBuildSha,runId:m.sourceRunId,files:files.size,fixtures:37,release:"HOLD"};
 }finally{fs.rmSync(temp,{recursive:true,force:true});}
}
module.exports={buildManual};
if(require.main===module){try{assert.equal(process.argv.length,3);console.log(JSON.stringify(buildManual(path.resolve(process.argv[2]))));}catch(e){console.error("REMOTE_MANUAL_SYNTHETIC_QA_BUILD_FAILED");process.exitCode=1;}}
