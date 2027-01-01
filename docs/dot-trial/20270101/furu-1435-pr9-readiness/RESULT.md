# 2027-01-01 14:35 JST — PR9 acceptance-gate independent finding

Repository tanaka456jp/Furusato_nouzei, formal exact head
98d86fc41bbc166772d563cff1b2522fcacc5903, dedicated
ec56625ca9290c449beef8bffe42c3ce93400cb4. Read-only GitHub observations.

## Actual Actions status (not a Dot-executed trial)
Run 53090844392: windows_compat job164401775888 SUCCESS; static
164401776141 SUCCESS; document_reader164401776206 SUCCESS; excel
164403149631 FAILURE; ready_to_use_review164411030857 SKIPPED.
Actual Excel steps 5 and 7–14 succeeded (stale results safety, source-only
synthetic Excel, preserved/readback pre-parity receipt, synthetic integrated
candidate parity, disposable VBAUpdater and 41-case Excel/GAS diagnostic).
These are real source-only tests, NOT final release acceptance.
Step 15 at 2027-01-01 05:19:51 UTC:
`APEX_ONE_OPERATOR_CONFIRMATION_REQUIRED_RELEASE_HOLD`, exit 1.
The observed run event pull_request and refs/pull/9/merge are intentionally
ineligible for the existing workflow_dispatch owner/approved-ref gate.
No EXE launched. Step 16 fresh PC1 operator readiness, 17 complete Excel
functional/tax acceptance, 18 desktop DPI, 20 synthetic final PDF, 22/23
mandatory VBAUpdater, 25 final parity, 26 verified review XLSM all SKIPPED.
Although steps 19/21 artifact upload conclude SUCCESS, logs explicitly
say "No files were found ... No artifacts will be uploaded" and
if-no-files-found ignore. Observed 7 artifacts include pretest receipt
18383335365 and setup diagnostic 18382673099; no actual display/PDF layout
or final ready-to-use artifact. A successful upload step is not a test pass.

Previous run 53090465669 static job164400568479 failed PS parse
tools/verify_excel.ps1; windows_compat164400568845 had PS5.1 syntax
failure and earlier test_unlock_error_after_replace_requires_read_only_reconciliation
FAIL. Current static and Windows compatibility both success and this
specific test explicitly ok in current logs. Do not rerun these earlier
fixed failures solely to repeat evidence.

Next: existing project chat and authorized PC1 operator coordinate the
exact-current official manual acceptance independently, with existing
approved Workflow path, no competing trial, fresh human acknowledgment,
existing APEX/AV security policy untouched. No override, no bypass, no
dispatch or configuration change here. Further owner approvals remain
separate. Real 11 private source slips, final Windows reader execution
and formal release remain HOLD/NOT_RUN.

## Independent formal-only source defect and correction
Current formal `tools/release_readiness.py` a1a495a607fafcfece65066b18bd301ac1862d12
accepted one successful mandatory step even with a duplicate of the same
name that failed/skipped/cancelled; it also did not require unique typed
positive job and step IDs or job completed status. Dedicated exact source
2d10ed2617283ad3f66911ef90a5b1ea9c5ba407 already has the strict guard.
Formal-only candidate
`candidate/tools/release_readiness.py` 6e27ddf87c0aee8953ce9e59c4d7ee3d5678e332
transplants ONLY this job/step block. Formal exact PR9 branch and PR head,
owner actor and triggering_actor identities, workflow_dispatch and
completed-success conditions, runner name/labels and all five jobs remain
exactly unchanged. Each job/step identity must be unambiguous; optional
duplicate display names with distinct IDs remain allowed. No other cumulative
changes, Workflow, PS gate, dispatch or release authority modified.

Test `candidate/tools/test_automated_excel_release.py`
08f028ee500be46c2785e7999c7730d77bfa2c21, base 407a95a9669de9128fdcbc26604931073c6457a5.
Previous test positives supplied bare job/step metadata; updated to
real-shaped IDs and statuses, all prior test expectations preserved,
additional duplicate/malformed cases. Formal test still checks wrong owner
and PR mismatch. Source prefix and suffix byte-identical; donor block
identical to dedicated exact hash.

## Actual offline tests
Independent actual old/new Python function calls:
`evidence/independent_job_gate.py` 2047e8f8e0fb09c9475247ee77c70fba275b8119,
`evidence/independent.log` e063e12017f2b2e81206702cc0163a5efc95b9ba.
494 distinct synthetic conditions: 267 old false accepts -> 0; exact normal
131 retained (including 120 job orderings and 10 optional-step controls);
66 existing mandatory/authority holds retained. Duplicate mandatory104,
invalid step-number91, malformed job identity/status70, invalid attempt2
were the old false positives. Independently reconstructed otherwise-valid
metadata with observed PR event + failed conclusion remains rejected by
both versions; this does not assert authenticity or authorization.

Actual Linux tests 10/10 current updated automated release methods
`evidence/automated-final.log` efea002d88ecaf2a9fc586855901435885723fcd
and 15/15 existing readiness methods
`evidence/readiness-final.log` 7c6701aa3e5d25ce4fb7da41d420b01b459ad879.
Initial temporary closure missing static files (6, then 2 FileNotFound)
and stale display-matrix dependency copy were corrected with exact fixed
GitHub files, and entire affected suites rerun. Final import closure includes
actual PR9 publish d0a8cd1b, record09c257e5, verify release db6489dc,
display matrix310f2e5a, reader notices47741044, brandingc4575325.
Exact Workflow ffa6428c, PS/docs compared/read only. No scripts executed
to configure environment or launch tests on PC1. Existing formal ZIP
data-descriptor/publisher page improvements remain distinct, not
transplanted in this candidate. Root independent review before any adoption.

All actual trial/production publication/Windows acceptance authority remains
HOLD. No GitHub writes, PC/Runner/Actions, additional fees or external
delegation; no real source slips/private customer data read.
