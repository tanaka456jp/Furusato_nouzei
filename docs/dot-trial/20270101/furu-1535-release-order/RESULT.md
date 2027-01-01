# Exact workflow operator-step ordering — 2027-01-01 15:35 JST lane E

**Scope:** local readiness verification; no Workflow, approval/dispatch, tax formula, PC/Runner, publication or actual user-data changes. Full final release remains HOLD. Requested internal GPT-6.2 Astra/Ultra; actual backend/credit effect unverified.

## Frozen inputs and proposed changes
| Tree | Commit | Base release_readiness.py | Candidate | Existing test_automated_excel_release.py candidate |
|---|---|---|---|---|
| Dedicated | 2f3aa4995562a2f7bd4e755630a70dcd7ef3e873 | 2d10ed2617283ad3f66911ef90a5b1ea9c5ba407 | 0cf12d8e38bc06f996e8edc473fd567837be3bfc | 631a88c5802f389534216b948ccf850230e8c83a |
| Detached formal cumulative | 05e3e17388617a9f7a6a6be169d32df5dbb9ef11 | a1a495a607fafcfece65066b18bd301ac1862d12 | 1cfc9553f1ca053233f83efb5b2bc6aadad919f8 | 962aac4e2c5aeb4d394f4d2f015257248783b224 |
| Actual PR9 minimal | 6746bc8841ef21aa4142e01896c9aeab7a9459f3 | 6e27ddf87c0aee8953ce9e59c4d7ee3d5678e332 | 742b644b8804bd96fd4162fd3b689cc544229796 | 1070232260519649616ee6cba9bad22c2cb8731a |

The exact fixed workbook.yml blobs (not edited) are respectively 7c78fb49501e9324ef183c193af1c1e3f91cf8b6 / 5c7b5fd19e5cbef5643c726a025051b1d8cfe916 / ffa6428c57b72f1e04a1c35d3f66cdf8026061ea. All have the 13 mandatory Excel step names, in the same order as EXCEL_RELEASE_STEPS. In particular: Apex One operator confirmation (reader EXE not started), fresh PC1 pre-EXE acknowledgment, then complete functional/tax acceptance.

## Finding and fix
Existing validate_github checks each named mandatory step's success but not relative physical step IDs. Even reversed confirmation and functional execution step numbers are treated as passing. Validate the required IDs in the existing exact sequence with strictly increasing step numbers. Numeric ID order (not returned JSON array order) is used; unrelated steps and gaps remain allowed. For the older detached cumulative formal base, the necessary numeric ID prerequisite is the same strict positive integer/unique ID/one named step rule already in current actual PR9/dedicated copies; provide accurate step numbers in its preexisting fixture. No other job, actor, PR, release or user-approval gate changed. No current in-progress run is restarted or certified.

## Executed local evidence
- Actual exact Python validate_github, 399 physical synthetic JSON files, 133 each on three bases/candidates. Every pair of mandatory IDs swapped: old 78 admitted per base (234 total) -> candidate 0. Ordered/gapped/optional steps and shuffled returned arrays: 32 per base (96) unchanged. Prior skipped/failed or wrong-event/SHA controls: 17 each (51) remain HOLD. Malformed numeric step identity 6 each: existing dedicated/actual already HOLD, formal older accepted 6 -> 0. Actual fixture bytes unchanged. Exact workflow source-order check on each base passed.
- Existing actual Python test suites test_automated_excel_release + test_release_readiness: dedicated 27/27, formal 25/25, actual 25/25 = 77/77 PASS, including new exhaustive pair mutations within existing targeted test. Initial local suite setup had six missing read-only dependency errors per tree; fetched/hash-verified exact omitted docs, workflow and PS1 dependencies and reran complete targeted suites. No Windows/PowerShell/Excel execution or GitHub CLI/network invocation in tests; existing API/publication paths mocked.
- Independent D reports 357 physical JSON actual-function tests, including all 78 pair swaps per tree, formal 21 malformed/duplicate identity cases, ordered/gapped/shuffled controls and old HOLD controls. Limited independently reviewed; D independently obtained all three fixed Workflow source blobs and checked exact name order.

## Reproducibility and limitations
order_probe.py blob 97791effb82617137d6b012b05228c903c448fa7 / SHA256 27c47376d5653e7d3f36ff7ba3c21ea752f5d66a8415b1be80f514f715da5867. PROBE.log blob 572b83446f2e0a44d6ec03b93b5aa9b40350006c / SHA256 a12bb36eb094202f996ac8643c95418043fdf2c6535184a2f7ec070572b131cb; UNIT.log blob 710a09124225d21953134da0d0880ec5ff5d00c7 / SHA256 3654f02780594d23157454f182ee4e279040abcab7de2e993f6ffc255de44af0. All candidate files are under candidate/<tree>/tools. Patches dedicated09aff8a0 / formal63af12c7 / actual901c6b70.

Sequence metadata consistency is not execution authenticity, independent operator consent, actual EXE/Windows safety, artifact/signature authentication, tax or formal acceptance proof. Current official in-progress Run53100564226 is not restarted, downloaded, or reclassified by this work. Actual live API metadata from that run and all remaining independent acceptance gates remain subject to existing process. No GitHub writes by this worker.
