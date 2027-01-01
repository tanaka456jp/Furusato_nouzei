# 2027-01-01 14:35 JST — PR9 exact-head PC1 source-only acceptance readback

Repository tanaka456jp/Furusato_nouzei. Read-only observation of project-chat work, not a Dot executed test.
PR #9 draft head 98d86fc41bbc166772d563cff1b2522fcacc5903; main 7c502c997c2851f50398a9a2df831156c8b3ae51. Observed dedicated ec56625ca9290c449beef8bffe42c3ce93400cb4.
Run 53090844392, pull_request, completed failure, exact checkout 98d86fc41bbc166772d563cff1b2522fcacc5903 in Excel job; previous 53090465669 (be0fa431) failed native parse. No new dispatch/attempt by Dot.

| Job | ID | Observed conclusion |
|---|---:|---|
| windows_compat | 164401775888 | SUCCESS |
| static | 164401776141 | SUCCESS |
| document_reader | 164401776206 | SUCCESS |
| excel | 164403149631 | FAILURE |
| ready_to_use_review | 164411030857 | SKIPPED |

Excel step 7 source-only acceptance SUCCESS, step 8–11 pretest capture/readback/isolated candidate parity SUCCESS, step 12 sandbox VBAUpdater SUCCESS, step 13 fixed GAS reference checkout 347aae5756b90c05a10b2ffe6123b0ce09e3fc01 SUCCESS, step 14 41-synthetic-case Excel/GAS source-only comparison SUCCESS. Native log confirms 52 fixtures, 70 statutory split cases, PDF first/hidden/split diagnostics PASS|100|0, saved/reopened/no-overwrite cases and independent staged VBAUpdater QA PASS, 41 observed cases with zero pending. These are source-only diagnostic results, not formal package release acceptance.
Step 15 at 05:19:51 UTC returns APEX_ONE_OPERATOR_CONFIRMATION_REQUIRED_RELEASE_HOLD. Ineligible PR event; reader EXE explicitly NOT launched. Step 16 notification, step 17 full functional/tax acceptance, step 18 desktop display, step 20 PDF layout, step 22/23 mandatory VBAUpdater, step 25 formal parity, step 26 review XLSM all SKIPPED. No release package/physical final acceptance. Do not recast source-only checks as final product qualification.

Prior failure fix on actual PR: verify_excel native syntax and duplicate appended text fixed; local evidence path normalization; dependency corrections in existing workflow supplied by project chat. Root and independent reviewer observed success of the prior failed static/compat jobs. Do not repeat earlier CI runs. Project-chat/PC1 operator alone coordinates the approved exact-head manual acceptance and fresh human confirmation using established AV policy; no AV override, no workflow modifications, no dispatch by Dot.
Actual 11 private slips, formal release, tax acceptance remain HOLD/NOT_RUN. No real customer input read by Dot. This file includes only public-to-owner repository/run metadata and aggregate synthetic results, no local operator details/logs.
