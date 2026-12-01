"use strict";
// Static, synthetic-only preview. No ordinary product HTML, source data,
// server, uploads, secrets, user files or publication side effects.
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto"),assert=require("node:assert/strict"),cp=require("node:child_process");
const {allowed}=require("./serve-review.cjs");
const root=path.resolve(__dirname,"..");
const metaPolicy="default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self'; img-src 'self' data: blob:; font-src 'none'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'";
function build(out){
 // Output must be a new directory outside the package. Refuse to overwrite.
 assert.ok(path.isAbsolute(out)&&out!==root&&!out.startsWith(root+path.sep)&&!fs.existsSync(out));
 cp.execFileSync(process.execPath,[path.join(root,"scripts/verify-mobile-package.cjs"),"--verify"],{stdio:"ignore"});
 const m=JSON.parse(fs.readFileSync(path.join(root,"MOBILE_QA_MANIFEST.json"),"utf8"));
 const entries=new Map(m.files.map(x=>[x.path,x]));
 const read=name=>{
  const e=entries.get(name);assert.ok(e);
  const p=path.join(root,name);assert.ok(fs.lstatSync(p).isFile()&&fs.realpathSync(p).startsWith(root+path.sep));
  const b=fs.readFileSync(p);assert.equal(b.length,e.size);assert.equal(crypto.createHash("sha256").update(b).digest("hex"),e.sha256);return b;
 };
 const files=new Map();
 const add=(name,bytes)=>{assert.ok(/^[A-Za-z0-9_.\/-]+$/.test(name)&&!name.split("/").some(x=>x===".."||x==="."||x==="")&&!files.has(name));files.set(name,Buffer.from(bytes));};
 for(const e of m.files){
  if(e.path.startsWith("dist/")){
   const n=e.path.slice(5);
   if((allowed(n)&&!n.endsWith(".html")&&n!=="robots.txt")||/^licenses\/(?:pdfjs-LICENSE|tesseract-core-LICENSE|tesseract-js-LICENSE\.md)$/.test(n))add(n,read(e.path));
  }
 }
 const fixtures=m.files.filter(x=>/^qa-fixtures\/[0-9]{2}-[A-Za-z0-9_.-]+$/.test(x.path)&&Number(x.path.slice(12,14))>=6);
 assert.equal(fixtures.length,32);
 for(const e of fixtures)add("__qa/"+e.path,read(e.path));
 let html=read("dist/index.html").toString("utf8");
 const one=(a,b)=>{assert.equal(html.split(a).length,2);html=html.replace(a,b);};
 one("<head>","<head>\n<meta http-equiv=\"Content-Security-Policy\" content=\""+metaPolicy+"\">\n<meta name=\"referrer\" content=\"no-referrer\">");
 assert.equal((html.match(/<title>[^<]+<\/title>/g)||[]).length,1);
 html=html.replace(/<title>[^<]+<\/title>/,"<title>架空資料専用・iPhone OCR自動検証</title>");
 html=html.replace(/<meta name="description"[^>]*>/,'<meta name="description" content="架空資料のみの非正式OCR検証。実原票使用禁止。">');
 // No user-facing product view even before JS runs or if it fails.
 one("</head>",'<link rel="stylesheet" href="./__qa/remote.css">\n</head>');
 one("<body>",'<body>\n<noscript>JavaScriptが必要です。実際の源泉徴収票は使用しないでください。</noscript><div id="qaProduct" hidden inert aria-hidden="true">');
 one("</body>",'</div>\n<script src="./__qa/mobile-auto.js" defer></script>\n</body>');
 // Remove links; internal product DOM remains only for real handler exercise.
 html=html.replace(/(<a\b[^>]*?)\s+href="[^"]*"/g,"$1");
 assert.ok(!/<a\b[^>]*\bhref=/i.test(html));
 for(const match of html.matchAll(/<(?:script|link)\b[^>]*(?:src|href)="([^"]+)"/g))assert.ok(match[1].startsWith("./")&&(files.has(match[1].slice(2))||["./__qa/remote.css","./__qa/mobile-auto.js"].includes(match[1])));
 add("index.html",html);
 add("__qa/remote.css","#qaProduct{display:none!important} #mobileAuto{max-width:46rem;margin:1rem auto;padding:1rem} #autoSummary{white-space:pre-wrap;overflow-wrap:anywhere} #mobileAuto button{margin:.4rem}\\n".replace(/\\n/g,"\n"));
 add("__qa/mobile-auto.js",read("quality/mobile-auto.js"));
 add("__qa/template.json",read("MOBILE_QA_REPORT_TEMPLATE.json"));
 add("robots.txt","User-agent: *\nDisallow: /\n");
 add("_headers","/*\n  Content-Security-Policy: "+metaPolicy+"; frame-ancestors 'none'\n  X-Content-Type-Options: nosniff\n  X-Frame-Options: DENY\n  Referrer-Policy: no-referrer\n  Permissions-Policy: camera=(), microphone=(), geolocation=()\n  X-Robots-Tag: noindex, nofollow, noarchive\n  Cache-Control: no-store\n");
 // Vercel does not interpret the generic _headers file. Translate the
 // same policy into native static hosting configuration; no rewrites,
 // functions, analytics, build hooks or product routes are introduced.
 const genericHeaders=files.get("_headers").toString("utf8").trim().split("\n").slice(1).map(line=>{
  const i=line.indexOf(":");assert.ok(i>0);
  return {key:line.slice(0,i).trim(),value:line.slice(i+1).trim()};
 });
 assert.equal(genericHeaders.length,7);
 add("vercel.json",JSON.stringify({headers:[{source:"/(.*)",headers:genericHeaders}]},null,2)+"\n");
 add("404.html",'<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><title>検証資料なし</title><p>検証資料が見つかりません。</p></html>');
 // GitHub Pages branch publishing may otherwise exclude __qa.
 add(".nojekyll","");
 const summary={schema:"furusato-remote-synthetic-qa/v1",sourceBuildSha:m.buildSha,sourceRunId:m.runId,syntheticOnly:true,release:"HOLD",files:[...files].map(([p,b])=>({path:p,size:b.length,sha256:crypto.createHash("sha256").update(b).digest("hex")})).sort((a,b)=>a.path.localeCompare(b.path))};
 add("QA_SITE_MANIFEST.json",JSON.stringify(summary,null,2)+"\n");
 fs.mkdirSync(out);
 for(const [name,bytes] of files){const p=path.join(out,name);fs.mkdirSync(path.dirname(p),{recursive:true});fs.writeFileSync(p,bytes,{flag:"wx"});}
 return {status:"REMOTE_SYNTHETIC_QA_SITE_BUILT_NOT_DEPLOYED",buildSha:m.buildSha,runId:m.runId,files:files.size,fixtures:fixtures.length,release:"HOLD"};
}
module.exports={build};
if(require.main===module){try{assert.equal(process.argv.length,3);console.log(JSON.stringify(build(path.resolve(process.argv[2]))));}catch(_){console.error("REMOTE_SYNTHETIC_QA_BUILD_FAILED");process.exitCode=1;}}
