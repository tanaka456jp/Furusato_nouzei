"use strict";
// Read-only local QA server. Never use real slips over LAN HTTP.
const http=require("node:http"),fs=require("node:fs"),path=require("node:path"),net=require("node:net");
const mime=Object.freeze({".html":"text/html; charset=utf-8",".css":"text/css; charset=utf-8",".js":"text/javascript; charset=utf-8",".mjs":"text/javascript; charset=utf-8",".wasm":"application/wasm",".gz":"application/gzip",".txt":"text/plain; charset=utf-8"});
const top=new Set(["index.html","about.html","privacy.html","terms.html","style.css","app.js","engine.js","ocr.js","ocr-review.js","ocr-quality.js","ocr-image-header.js","ocr-layout.js","ocr-perspective.js","ocr-regions.js","pdf-compat.js","pdf-gcodes.js","batch-name.js","batch-core.js","batch.js","resident-levy.js","family-deductions.js","family-tax.js","family-source.js","insurance-deductions.js","other-deductions.js","medical-deductions.js","salary-adjustment.js","robots.txt"]);
function privateAddress(host){
 if(!net.isIPv4(host))return false;
 const [a,b]=host.split(".").map(Number);
 return a===10||(a===172&&b>=16&&b<=31)||(a===192&&b===168);
}
function allowed(name){
 return top.has(name)||/^vendor\/pdf(?:\.worker)?\.mjs$/.test(name)||
 /^vendor\/tesseract\/(?:tesseract\.min\.js|worker\.min\.js|lang\/(?:jpn|eng)\.traineddata\.gz|core\/tesseract-core[\w-]*\.wasm(?:\.js)?)$/.test(name)||
 /^licenses\/[A-Za-z0-9_.-]+\.txt$/.test(name);
}
function createReviewServer({root,host="127.0.0.1",port=8765,lan=false,autoQa=false}){
 if(!(host==="127.0.0.1"&&!lan)&&!(lan===true&&privateAddress(host)))throw Error("REVIEW_BIND_NOT_ALLOWED");
 if(!Number.isInteger(port)||port<0||port>65535)throw Error("REVIEW_PORT_INVALID");
 const base=fs.realpathSync(root);
 for(const name of ["index.html","_headers","robots.txt","vendor/pdf.worker.mjs","vendor/tesseract/lang/jpn.traineddata.gz","vendor/tesseract/lang/eng.traineddata.gz"]){
  const file=path.join(base,name);
  if(!fs.statSync(file).isFile()||!fs.realpathSync(file).startsWith(base+path.sep))throw Error("REVIEW_BUILD_INCOMPLETE");
 }
 // Explicitly enabled only for an integrity-checked synthetic package.
 // No generic file-serving route; never expose user files or the report directory.
 let qa=null;
 if(autoQa===true){
  const packageRoot=path.dirname(base);
  if(base!==path.join(packageRoot,"dist"))throw Error("QA_PACKAGE_ROOT_INVALID");
  require("node:child_process").execFileSync(process.execPath,[path.join(packageRoot,"scripts","verify-mobile-package.cjs"),"--verify"],{stdio:"ignore"});
  const m=JSON.parse(fs.readFileSync(path.join(packageRoot,"MOBILE_QA_MANIFEST.json"),"utf8"));
  const files=new Map(m.files.filter(x=>/^qa-fixtures\/[0-9]{2}-[A-Za-z0-9_.-]+$/.test(x.path)).map(x=>["__qa/"+x.path,x]));
  const add=(url,rel)=>{const f=m.files.find(x=>x.path===rel);if(!f)throw Error("QA_ASSET_MISSING");files.set(url,f);};
  add("__qa/mobile-auto.js","quality/mobile-auto.js");
  add("__qa/template.json","MOBILE_QA_REPORT_TEMPLATE.json");
  const read=rel=>{
   const p=path.join(packageRoot,rel.path);
   if(!fs.lstatSync(p).isFile()||!fs.realpathSync(p).startsWith(packageRoot+path.sep))throw Error("QA_ASSET_INVALID");
   const b=fs.readFileSync(p);
   if(b.length!==rel.size||require("node:crypto").createHash("sha256").update(b).digest("hex")!==rel.sha256)throw Error("QA_ASSET_CHANGED");
   return b;
  };
  const index=m.files.find(x=>x.path==="dist/index.html");
  if(!index)throw Error("QA_INDEX_MISSING");
  qa={files,read,index};
 }
 const headers=Object.freeze({
  "Content-Security-Policy":"default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self'; img-src 'self' data: blob:; font-src 'none'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  "X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY","Referrer-Policy":"no-referrer",
  "Permissions-Policy":"camera=(), microphone=(), geolocation=()","X-Robots-Tag":"noindex, nofollow, noarchive","Cache-Control":"no-store"
 });
 const server=http.createServer({maxHeaderSize:8192,requestTimeout:10000,headersTimeout:10000},(req,res)=>{
  for(const [key,value] of Object.entries(headers))res.setHeader(key,value);
  function deny(status){res.writeHead(status,{"Content-Type":"text/plain; charset=utf-8","Connection":"close"});res.end("Review request refused");}
  const expected=host+":"+server.address().port;
  if(req.headers.host!==expected)return deny(403);
  if(!["GET","HEAD"].includes(req.method)||req.headers["transfer-encoding"]||("content-length" in req.headers&&req.headers["content-length"]!=="0"))return deny(405);
  // No query strings, encoded path segments, traversal, or directory lists.
  if(typeof req.url!=="string"||!/^\/[A-Za-z0-9_./-]*$/.test(req.url)||req.url.split("/").some(x=>x===".."||x==="."))return deny(404);
  const name=req.url==="/"?"index.html":req.url.slice(1);
  if(qa&&(name==="mobile-auto.html"||qa.files.has(name))){
   try{
    let bytes,type;
    if(name==="mobile-auto.html"){
     const html=qa.read(qa.index).toString("utf8");
     if(html.split("</body>").length!==2)throw Error("QA_INDEX_INVALID");
     bytes=Buffer.from(html.replace("</body>",'<script src="/__qa/mobile-auto.js" defer></script></body>'));
     type=mime[".html"];
    }else{
     const entry=qa.files.get(name);bytes=qa.read(entry);
     type=({".js":mime[".js"],".json":"application/json",".pdf":"application/pdf",".png":"image/png",".jpg":"image/jpeg"})[path.extname(entry.path)];
     if(!type)throw Error("QA_TYPE_INVALID");
    }
    res.writeHead(200,{"Content-Type":type,"Content-Length":bytes.length});
    return res.end(req.method==="HEAD"?undefined:bytes);
   }catch(_){return deny(404);}
  }
  if(!allowed(name))return deny(404);
  let file,stat;
  try{
   file=fs.realpathSync(path.join(base,name));stat=fs.statSync(file);
   if(!file.startsWith(base+path.sep)||!stat.isFile())return deny(404);
  }catch(_){return deny(404);}
  res.writeHead(200,{"Content-Type":mime[path.extname(file)]||"application/octet-stream","Content-Length":stat.size});
  if(req.method==="HEAD")return res.end();
  const stream=fs.createReadStream(file);
  stream.on("error",()=>res.destroy());res.on("close",()=>stream.destroy());stream.pipe(res);
 });
 server.on("checkContinue",(req,res)=>{res.writeHead(405,{"Connection":"close"});res.end();});
 return {server,listen:()=>new Promise((resolve,reject)=>{server.once("error",reject);server.listen(port,host,()=>resolve(server.address()));})};
}
module.exports={createReviewServer,privateAddress,allowed};
if(require.main===module){
 const args=process.argv.slice(2),options={root:path.resolve(__dirname,"../dist")};
 if(args[args.length-1]==="--mobile-auto"){args.pop();options.autoQa=true;}
 try{
  if(args.length===2&&args[0]==="--root")options.root=path.resolve(args[1]);
  else if(args.length===4&&args[0]==="--root"&&args[2]==="--lan-synthetic-only"){
   options.root=path.resolve(args[1]);options.lan=true;options.host=args[3];
  }else if(args.length)throw Error("REVIEW_ARGUMENTS_INVALID");
  const instance=createReviewServer(options);
  instance.listen().then(addr=>{
   console.log("SYNTHETIC QA ONLY - NO DEPLOY");
   console.log("http://"+addr.address+":"+addr.port+"/");
   if(options.lan)console.log("LAN HTTP is NOT encrypted. Use fictional files only. Stop with Ctrl+C.");
   if(options.autoQa)console.log("AUTOMATED SYNTHETIC ONLY: http://"+addr.address+":"+addr.port+"/mobile-auto.html");
  }).catch(()=>{console.error("REVIEW_START_FAILED");process.exitCode=1;});
 }catch(_){console.error("REVIEW_START_FAILED: use --root <dist> [--lan-synthetic-only <private IPv4>] [--mobile-auto]");process.exitCode=1;}
}
