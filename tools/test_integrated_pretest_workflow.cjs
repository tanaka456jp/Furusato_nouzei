"use strict";
// Static integration contract only; no Excel, network or runner access.
function checkWorkflow(w) {
  const names=["Prepare integrated candidate and capture pre-parity evidence (REVIEW HOLD only)","Preserve integrated pre-parity receipt before Excel comparison (REVIEW HOLD only)","Read back preserved pre-parity receipt (REVIEW HOLD only)","Integrated candidate XLSM synthetic parity (REVIEW HOLD only)"];
  const must=(v,msg)=>{if(!v)throw Error(msg)};
  const unique=(s,t)=>s.split(t).length===2;
  const step=(name)=>{const key="      - name: "+name+"\n";must(unique(w,key),"Missing or duplicate step "+name);const rest=w.split(key)[1];return rest.split(/\n      - (?:name:|uses:|run:)/)[0];};
  const starts=names.map(n=>w.indexOf("      - name: "+n+"\n"));
  must(starts.every((x,i)=>x>=0&&(i===0||starts[i-1]<x)),"Wrong evidence order");
  const [prep,upload,download,parity]=names.map(step);
  const guard="if: success() && github.event_name == 'pull_request' && github.event.pull_request.number == 9";
  for(const s of [prep,upload,download,parity])must(s.includes(guard)&&!s.includes("continue-on-error"),"Unapproved or fail-open integration step");
  const order=(s,items)=>{let last=-1;for(const item of items){const i=s.indexOf(item,last+1);must(i>last,"Missing or misordered "+item);last=i;}};
  for(const s of [prep,parity]){for(const t of ["$env:RUNNER_NAME -cne 'PC1-Furusato-Excel'","$env:RUNNER_ENVIRONMENT -cne 'self-hosted'","$head = (git rev-parse HEAD).Trim()","$head -cne '${{ github.event.pull_request.head.sha }}'","$env:GITHUB_SHA = $head"])must(s.includes(t),"Missing exact runner/head guard "+t);}
  order(prep,["integrated_excel_review.py stage $integration","prepare_direct_taxable_excel_qa.py $fixtures","'setup.ps1'","integrated_excel_review.py bind $fixtures $book","capture_integration_pretest.py --checked-out-head $head --expected-head","INTEGRATION_PRETEST_CAPTURE_HOLD","INTEGRATION_PRETEST_DIGEST_HOLD","receipt_sha256="]);
  must(prep.includes("INTEGRATION_READER_MUST_NOT_BE_INCLUDED")&&!prep.includes("test_salary_source_free_excel.ps1")&&!prep.includes("test_direct_taxable_excel_research.ps1"),"Preparation runs parity or lacks reader guard");
  const artifact="name: furusato-integration-pretest-${{ github.run_id }}-${{ github.run_attempt }}";
  must(upload.includes("uses: actions/upload-artifact@v4")&&upload.includes(artifact)&&upload.includes("if-no-files-found: error")&&upload.includes("overwrite: false")&&upload.includes("retention-days: 7"),"Artifact not fail-closed");
  const uploadPaths=upload.split("\n").filter(x=>x.trim().startsWith("path:"));
  must(uploadPaths.length===1&&uploadPaths[0].trim()==="path: ${{ runner.temp }}/furusato-${{ github.run_id }}-${{ github.run_attempt }}/integration_pretest_runner_receipt.json","Unexpected upload data");
  must(download.includes("uses: actions/download-artifact@v4")&&download.includes(artifact)&&download.includes("/integration-pretest-roundtrip")&&!/^\s*(run-id|repository|github-token):/m.test(download),"Not same-run readback");
  for(const t of ["steps.integration_pretest_upload.outputs.artifact-id","steps.integration_pretest.outputs.receipt_sha256","INTEGRATION_PRETEST_UPLOAD_HOLD","INTEGRATION_PRETEST_RECEIPT_CHANGED_HOLD","INTEGRATION_PRETEST_SAVED_BYTES_HOLD","$receipt.source_head -cne $head","$receipt.run_id -cne $env:GITHUB_RUN_ID","$receipt.run_attempt -cne $env:GITHUB_RUN_ATTEMPT","$receipt.job_key -cne 'excel'","$receipt.phase -cne 'BEFORE_PARITY'","$receipt.workbook_role -cne 'INTEGRATED_REVIEW_ONLY'","release_decision='HOLD'","reader_exe_executed=$false","macros_enabled=$false"])must(parity.includes(t),"Missing parity guard "+t);
  order(parity,["INTEGRATION_PRETEST_UPLOAD_HOLD","INTEGRATION_PRETEST_RECEIPT_CHANGED_HOLD","INTEGRATION_PRETEST_SAVED_BYTES_HOLD","Get-Content -LiteralPath $savedReceipt","INTEGRATION_PRETEST_IDENTITY_HOLD","$hash = $receipt.workbook_sha256","INTEGRATION_PRETEST_BOOK_CHANGED_HOLD","INTEGRATION_EXCEL_BUSY_HOLD","test_salary_source_free_excel.ps1","INTEGRATION_SALARY_PARITY_HOLD","INTEGRATION_XLSM_CHANGED_HOLD","INTEGRATION_EXCEL_BUSY_HOLD","test_direct_taxable_excel_research.ps1","INTEGRATION_DIRECT_PARITY_HOLD","INTEGRATION_XLSM_CHANGED_HOLD","integration_review_acceptance.json"]);
  must(w.indexOf("Independent PC1 source-only full Excel acceptance (HOLD)")<starts[0]&&starts[3]<w.indexOf("Apex One operator confirmation gate (reader EXE not started)"),"Existing source-only or Apex gate moved");
}

function runChecks(w) {
  checkWorkflow(w);
  const mutations=[
    ["skip upload failure",s=>s.replace("        id: integration_pretest_upload\n","        id: integration_pretest_upload\n        continue-on-error: true\n")],
    ["allow missing artifact",s=>s.replace(/(name: furusato-integration-pretest-[^\n]+\n\s+path: [^\n]+\n\s+if-no-files-found: )error/,"$1ignore")],
    ["upload whole directory",s=>s.replace(/(path: \$\{\{ runner.temp \}\}\/furusato-\$\{\{ github.run_id \}\}-\$\{\{ github.run_attempt \}\}\/)integration_pretest_runner_receipt.json/,"$1")],
    ["remove readback",s=>s.replace("Read back preserved pre-parity receipt (REVIEW HOLD only)","Readback removed")],
    ["remove saved bytes guard",s=>s.replace("INTEGRATION_PRETEST_SAVED_BYTES_HOLD","REMOVED")],
    ["remove attempt guard",s=>s.replace("$receipt.run_attempt -cne $env:GITHUB_RUN_ATTEMPT","$false")],
    ["remove initial book guard",s=>s.replace("INTEGRATION_PRETEST_BOOK_CHANGED_HOLD","REMOVED")],
    ["remove mid-parity hash guard",s=>s.replace("throw 'INTEGRATION_XLSM_CHANGED_HOLD'","throw 'REMOVED'")],
    ["remove release HOLD",s=>s.replace("release_decision='HOLD'","release_decision='PASS'")]
  ];
  for(const [name,mutate] of mutations){const bad=mutate(w);if(bad===w)throw Error("Mutation not applied: "+name);let rejected=false;try{checkWorkflow(bad)}catch(e){rejected=true}if(!rejected)throw Error("Mutation accepted: "+name);}
  return 1+mutations.length;
}

const fs = require("node:fs");
const path = require("node:path");
const workflow = fs.readFileSync(path.join(__dirname, "../.github/workflows/workbook.yml"), "utf8");
console.log("INTEGRATION_PRETEST_WORKFLOW_STATIC_PASS cases=" + runChecks(workflow));
