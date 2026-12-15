"use strict";
// Local synthetic QA only. Explicit adapter selection, no firewall or router changes.
const os=require("node:os"),path=require("node:path"),readline=require("node:readline/promises");
const {createReviewServer,privateAddress}=require("./serve-review.cjs");
function candidates(interfaces){
 const result=new Set();
 for(const entries of Object.values(interfaces||{})){
  if(!Array.isArray(entries))continue;
  for(const entry of entries){
   if(entry&&!entry.internal&&(entry.family==="IPv4"||entry.family===4)&&privateAddress(entry.address))result.add(entry.address);
  }
 }
 return [...result].sort((a,b)=>a.localeCompare(b,"en",{numeric:true}));
}
function selectAddress(value,addresses){
 if(typeof value!=="string"||! /^[1-9][0-9]{0,2}$/.test(value))return null;
 const index=Number(value)-1;
 return index<addresses.length?addresses[index]:null;
}
async function main(){
 if(Number(process.versions.node.split(".")[0])<22)throw Error("NODE_VERSION");
 if(process.argv.length!==2)throw Error("ARGUMENTS");
 const addresses=candidates(os.networkInterfaces());
 if(!addresses.length){console.log("No private IPv4 interface. Connect to a trusted local network first.");return;}
 console.log("SYNTHETIC QA ONLY. Never use real tax slips. LAN HTTP is not encrypted.");
 console.log("Choose the PC address for the same trusted network as your iPhone.");
 addresses.forEach((a,i)=>console.log((i+1)+": "+a));
 const input=readline.createInterface({input:process.stdin,output:process.stdout});
 let host,confirm;
 try{
  host=selectAddress((await input.question("Number (or Enter to cancel): ")).trim(),addresses);
  if(!host){console.log("Cancelled.");return;}
  confirm=(await input.question("Use this private network for synthetic QA? Type YES: ")).trim();
 }finally{input.close();}
 if(confirm!=="YES"){console.log("Cancelled.");return;}
 const review=createReviewServer({root:path.resolve(__dirname,"../dist"),host,port:8765,lan:true,autoQa:true});
 const addr=await review.listen();
 console.log("Open this URL in iPhone Safari:");
 console.log("http://"+addr.address+":"+addr.port+"/mobile-auto.html");
 console.log("Keep this window open. Press Ctrl+C to stop. No internet publishing.");
}
module.exports={candidates,selectAddress};
if(require.main===module)main().catch(()=>{console.error("Mobile QA start failed. Check Node.js 22+, package integrity and local network. Do not disable the firewall.");process.exitCode=1;});
