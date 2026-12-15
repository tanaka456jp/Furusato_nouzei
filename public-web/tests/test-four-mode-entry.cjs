"use strict";
const fs=require("node:fs"),assert=require("node:assert/strict"),path=require("node:path");
const html=fs.readFileSync(path.join(__dirname,"../src/index.html"),"utf8");
const area=html.split('<section class="panel calculation-entry"')[1].split("</section>")[0];
assert.equal((area.match(/class="calculation-entry-card"/g)||[]).length,2);
assert.equal((area.match(/class="calculation-entry-card unavailable"/g)||[]).length,2);
for(const id of ["ocr-title","calc-title"]) {assert.ok(area.includes('href="#'+id+'"'));assert.ok(html.includes('id="'+id+'"'));}
assert.doesNotMatch(area,/<input|<button|<form|<script|https?:/);
assert.match(area,/③ 所得金額[\s\S]*未提供/);
assert.match(area,/④ 課税所得金額[\s\S]*未提供/);
console.log("FOUR_MODE_WEB_NAVIGATION_CONTRACT_PASS; no calculation change");
