"use strict";
// Read-only preflight for an approved synthetic-only Vercel QA deployment.
// A pinned manifest from the independently verified CI archive is required.
// No real slips, credentials, POSTs, redirects, or production acceptance.
const assert=require("node:assert/strict"),fs=require("node:fs"),crypto=require("node:crypto");
const hash=b=>crypto.createHash("sha256").update(b).digest("hex");
const hex=/^[a-f0-9]{64}$/;
const policy=Object.freeze({
 "content-security-policy":"default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self'; img-src 'self' data: blob:; font-src 'none'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
 "x-content-type-options":"nosniff","x-frame-options":"DENY",
 "referrer-policy":"no-referrer","permissions-policy":"camera=(), microphone=(), geolocation=()",
 "x-robots-tag":"noindex, nofollow, noarchive","cache-control":"no-store"
});
const denied=["about.html","privacy.html","terms.html","MOBILE_QA_MANIFEST.json","scripts/serve-review.cjs","__qa/qa-fixtures/01-electronic-not-slip.pdf","__qa/qa-fixtures/private.pdf"];
const deploymentMetadata=new Set(["_headers","vercel.json",".nojekyll"]);
function validateOrigin(value){
 const u=new URL(value);
 assert.ok(u.protocol==="https:"&&!u.port&&!u.username&&!u.password&&!u.search&&!u.hash&&u.pathname==="/"&&
 /^furusato-synthetic-mobile-qa(?:-[a-z0-9-]+)?\.vercel\.app$/.test(u.hostname),"Unapproved QA host");
 return u.origin;
}
function validateManifest(bytes,pin,sha,run){
 assert.ok(Buffer.isBuffer(bytes)&&bytes.length<=65536&&hex.test(pin)&&hash(bytes)===pin,"Manifest pin mismatch");
 assert.ok(/^[a-f0-9]{40}$/.test(sha)&&/^[0-9]+$/.test(run));
 const m=JSON.parse(bytes.toString("utf8"));
 assert.equal(m.schema,"furusato-remote-synthetic-qa/v1");
 assert.equal(m.sourceBuildSha,sha);assert.equal(m.sourceRunId,run);
 assert.equal(m.syntheticOnly,true);assert.equal(m.release,"HOLD");
 assert.ok(Array.isArray(m.files)&&m.files.length>32&&m.files.length<=150);
 const names=new Set();let total=0;
 for(const f of m.files){
  assert.ok(typeof f.path==="string"&&/^[A-Za-z0-9_.\/-]+$/.test(f.path)&&
   !f.path.split("/").some(x=>x===""||x==="."||x==="..")&&!names.has(f.path));
  assert.ok(Number.isSafeInteger(f.size)&&f.size>=0&&f.size<=64*1024*1024&&hex.test(f.sha256));
  names.add(f.path);total+=f.size;
 }
 assert.ok(total<=100*1024*1024);
 assert.deepEqual([...names].filter(n=>n.endsWith(".html")).sort(),["404.html","index.html"]);
 assert.equal([...names].filter(n=>/^__qa\/qa-fixtures\/[0-9]{2}-/.test(n)).length,32);
 for(const n of ["index.html","robots.txt","__qa/mobile-auto.js","__qa/template.json",...deploymentMetadata])assert.ok(names.has(n));
 for(const n of denied)assert.ok(!names.has(n));
 return m;
}
async function readBounded(res,size){
 assert.ok(res.body,"Empty response body");
 const reader=res.body.getReader(),chunks=[];let count=0;
 try{
  while(true){const {done,value}=await reader.read();if(done)break;count+=value.byteLength;assert.ok(count<=size,"Response too large");chunks.push(Buffer.from(value));}
  assert.equal(count,size,"Response size mismatch");return Buffer.concat(chunks);
 }finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
}
async function audit({url,manifestBytes,manifestSha256,buildSha,runId},request=fetch){
 const origin=validateOrigin(url),m=validateManifest(manifestBytes,manifestSha256,buildSha,runId);
 async function get(name,status){
  const res=await request(origin+"/"+name,{method:"GET",redirect:"error",cache:"no-store",signal:AbortSignal.timeout(45000)});
  assert.equal(res.redirected,false,"Unexpected redirect");
  assert.equal(res.status,status,"Unexpected HTTP status: "+name);
  return res;
 }
 function headers(res){
  for(const [key,value] of Object.entries(policy))assert.equal(res.headers.get(key),value,"Security header mismatch: "+key);
 }
 const root=await get("",200);headers(root);
 assert.ok(/^text\/html(?:;|$)/i.test(root.headers.get("content-type")||""));
 const entry=m.files.find(f=>f.path==="index.html"),rootBytes=await readBounded(root,entry.size);
 assert.equal(hash(rootBytes),entry.sha256,"Root hash mismatch");
 const html=rootBytes.toString("utf8");
 assert.ok(html.includes('id="qaProduct" hidden inert aria-hidden="true"')&&!/<a\b[^>]*\bhref=/i.test(html));
 const remoteManifest=await get("QA_SITE_MANIFEST.json",200);headers(remoteManifest);
 assert.equal(hash(await readBounded(remoteManifest,manifestBytes.length)),manifestSha256);
 let assets=1;
 for(const f of m.files){
  if(f.path==="index.html"||deploymentMetadata.has(f.path))continue;
  const res=await get(f.path,200);headers(res);
  if(f.path.startsWith("__qa/qa-fixtures/")){
   const type=f.path.endsWith(".pdf")?"application/pdf":f.path.endsWith(".jpg")?"image/jpeg":"image/png";
   assert.equal(res.headers.get("content-type"),type,"Fixture MIME mismatch");
  }
  assert.equal(hash(await readBounded(res,f.size)),f.sha256,"Asset hash mismatch: "+f.path);
  assets++;
 }
 for(const name of denied){const res=await get(name,404);await res.body?.cancel();}
 return {schema:"furusato-remote-host-preflight/v1",status:"STATIC_HTTP_PREFLIGHT_PASS",
  buildSha,runId,verifiedAssets:assets,excludedHostingMetadata:deploymentMetadata.size,deniedRoutes:denied.length,
  browserRunVerified:false,physicalDeviceVerified:false,release:"HOLD"};
}
module.exports={audit};
if(require.main===module){
 (async()=>{
  assert.equal(process.argv.length,7,"Usage: node audit-remote-mobile-https.cjs URL BUILD_SHA RUN_ID MANIFEST_FILE MANIFEST_SHA256");
  const [, ,url,buildSha,runId,file,manifestSha256]=process.argv;
  assert.ok(fs.statSync(file).size<=65536);
  console.log(JSON.stringify(await audit({url,buildSha,runId,manifestBytes:fs.readFileSync(file),manifestSha256})));
 })().catch(()=>{console.error("REMOTE_HTTPS_PREFLIGHT_FAILED");process.exitCode=1;});
}
