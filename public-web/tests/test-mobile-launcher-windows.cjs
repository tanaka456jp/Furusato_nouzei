"use strict";
// Execute the actual packaged Windows launcher with an empty answer.
// No LAN listener is started and no local adapter address is logged.
const assert=require("node:assert/strict"),cp=require("node:child_process"),path=require("node:path"),fs=require("node:fs");
assert.equal(process.platform,"win32");
assert.ok(Number(process.versions.node.split(".")[0])>=22);
const root=path.resolve(__dirname,"..");
const bytes=fs.readFileSync(path.join(root,"START_MOBILE_QA.cmd"));
assert.ok(bytes.length>0&&bytes.length<4096);
const cmd=process.env.ComSpec||process.env.COMSPEC;
assert.ok(typeof cmd==="string"&&path.isAbsolute(cmd));
const child=cp.spawnSync(cmd,["/d","/c","START_MOBILE_QA.cmd"],{cwd:root,input:"\r\n",encoding:"utf8",timeout:20000,maxBuffer:64*1024,windowsHide:true});
assert.equal(child.error,undefined,"Packaged Windows launcher did not complete");
assert.equal(child.status,0,"Packaged Windows launcher exited unsuccessfully");
assert.ok(/Cancelled\.|No private IPv4 interface\./.test(child.stdout),"Launcher did not confirm safe cancellation");
assert.ok(!/Open this URL in iPhone Safari:|http:\/\//.test(child.stdout),"Cancellation must never bind a LAN listener");
assert.equal(child.stderr.trim(),"","Launcher cancellation emitted an error");
console.log("WINDOWS_PACKAGED_MOBILE_LAUNCHER_CANCEL_PASS; LAN NOT STARTED; physical iPhone NOT_TESTED");
