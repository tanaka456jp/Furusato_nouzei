"use strict";
const fs=require("node:fs"),assert=require("node:assert/strict"),{researchGrid}=require("./direct-input.js");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));
for(const c of cases)assert.deepEqual(researchGrid(c.input,c.municipality),c.expected);
console.log("DIRECT_TAXABLE_PYTHON_JS_GRID_PARITY_PASS "+cases.length+" synthetic cases; no production ceiling");
