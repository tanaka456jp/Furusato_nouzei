"use strict";
const assert=require("node:assert/strict");
const {mobileMemoryEvent}=require("./mobile-memory-diagnostic.cjs");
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
