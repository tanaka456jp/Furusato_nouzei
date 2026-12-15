"use strict";
const assert=require("node:assert/strict");
const {mobileMemoryEvent,mobileProgress}=require("./mobile-memory-diagnostic.cjs");
const cases=[
  [
    "MOBILE_QA_BEGIN 8",
    {
      "event": "BEGIN",
      "id": 8,
      "value": null
    }
  ],
  [
    "MOBILE_QA_CHECKPOINT 14 7",
    {
      "event": "CHECKPOINT",
      "id": 14,
      "value": 7
    }
  ],
  [
    "MOBILE_QA_READ_FAILURE 8 OCR_WORKER_RECOGNIZE_WASM_MEMORY",
    {
      "event": "READ_FAILURE",
      "id": 8,
      "value": "OCR_WORKER_RECOGNIZE_WASM_MEMORY"
    }
  ],
  [
    "MOBILE_QA_READ_PHASE 8 ORIGINAL",
    {
      "event": "READ_PHASE",
      "id": 8,
      "value": "ORIGINAL"
    }
  ],
  [
    "MOBILE_QA_BATCH_READ_FAILURE 18 1 OCR_WORKER_RECOGNIZE_WASM_MEMORY ORIGINAL",
    {
      "event": "BATCH_READ_FAILURE",
      "id": 18,
      "page": 1,
      "value": "OCR_WORKER_RECOGNIZE_WASM_MEMORY",
      "phase": "ORIGINAL"
    }
  ],
  [
    "MOBILE_QA_BATCH_READ_FAILURE 7 2 BATCH_PAGE_READ NONE",
    {
      "event": "BATCH_READ_FAILURE",
      "id": 7,
      "page": 2,
      "value": "BATCH_PAGE_READ",
      "phase": "NONE"
    }
  ],
  [
    "MOBILE_QA_BATCH_READ_FAILURE 18 3 OCR_WORKER_RECOGNIZE_WASM_MEMORY ORIGINAL",
    null
  ],
  [
    "MOBILE_QA_BATCH_READ_FAILURE 19 1 OCR_WORKER_RECOGNIZE_WASM_MEMORY ORIGINAL",
    null
  ],
  [
    "MOBILE_QA_BATCH_READ_FAILURE 18 1 PRIVATE_SECRET ORIGINAL",
    null
  ],
  [
    "MOBILE_QA_BATCH_READ_FAILURE 18 1 OCR_WORKER_RECOGNIZE_WASM_MEMORY PRIVATE_SECRET",
    null
  ],
  [
    "unrelated OCR text",
    null
  ]
];
for(const [input,expected] of cases)assert.deepEqual(mobileMemoryEvent(input),expected);
console.log("MOBILE_MEMORY_DIAGNOSTIC_SELF_TEST_PASS",cases.length);

const progress=mobileProgress(),observe=s=>progress.observe(mobileMemoryEvent(s));
assert.deepEqual(progress.snapshot(),{activeId:null,completedSingle:0,completedBatch:0,lastReportedFailurePhase:null});
observe("MOBILE_QA_BEGIN 99");assert.equal(progress.snapshot().activeId,null);
observe("MOBILE_QA_BEGIN 6");observe("MOBILE_QA_CHECKPOINT 30 2");assert.equal(progress.snapshot().activeId,6);
observe("MOBILE_QA_READ_PHASE 8 ORIGINAL");assert.equal(progress.snapshot().lastReportedFailurePhase,null);
observe("MOBILE_QA_READ_PHASE 6 ORIGINAL");assert.equal(progress.snapshot().lastReportedFailurePhase,"ORIGINAL");
observe("MOBILE_QA_CHECKPOINT 1 0");
assert.deepEqual(progress.snapshot(),{activeId:null,completedSingle:1,completedBatch:0,lastReportedFailurePhase:null});
observe("MOBILE_QA_BEGIN 17");observe("PRIVATE_SENTINEL");
assert.deepEqual(progress.snapshot(),{activeId:17,completedSingle:1,completedBatch:0,lastReportedFailurePhase:null});
observe("MOBILE_QA_CHECKPOINT 2 0");observe("MOBILE_QA_BEGIN 18");
observe("MOBILE_QA_BATCH_READ_FAILURE 18 1 OCR_WORKER_INIT JPN_INIT_API");
assert.equal(progress.snapshot().lastReportedFailurePhase,"JPN_INIT_API");
observe("MOBILE_QA_CHECKPOINT 2 1");assert.deepEqual(progress.snapshot(),{activeId:null,completedSingle:2,completedBatch:1,lastReportedFailurePhase:null});
console.log("MOBILE_CRASH_PROGRESS_TRACKER_PASS");

for(const value of ["WASM_BOUNDS","WASM_OOM","WASM_GROWTH_DENIED"])
 assert.deepEqual(mobileMemoryEvent("MOBILE_QA_MEMORY_DETAIL 15 "+value),{event:"MEMORY_DETAIL",id:15,value});
assert.equal(mobileMemoryEvent("MOBILE_QA_MEMORY_DETAIL 15 PRIVATE_SENTINEL"),null);
console.log("MOBILE_MEMORY_DETAIL_ALLOWLIST_PASS");

assert.deepEqual(mobileMemoryEvent("MOBILE_QA_BATCH_MEMORY_DETAIL 18 2 WASM_BOUNDS"),{event:"BATCH_MEMORY_DETAIL",id:18,page:2,value:"WASM_BOUNDS"});
for(const s of ["MOBILE_QA_BATCH_MEMORY_DETAIL 18 3 WASM_OOM","MOBILE_QA_BATCH_MEMORY_DETAIL 19 1 WASM_OOM","MOBILE_QA_BATCH_MEMORY_DETAIL 7 1 PRIVATE_SENTINEL"])assert.equal(mobileMemoryEvent(s),null);
console.log("BATCH_MEMORY_DETAIL_ALLOWLIST_PASS");
