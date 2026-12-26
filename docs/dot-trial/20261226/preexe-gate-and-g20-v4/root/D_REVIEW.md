# D independent offline review — pre-reader operator gate

**Disposition: LIMITED_REVIEWED** for the proposed change's rejection of late local approvals. This is not a Windows/UI timing pass, a confirmed 10-minute job return, authorization to execute the reader, Excel acceptance, approval of any security policy change, or release.

## Observed incident

Independently read the official GitHub job metadata, raw job log, pinned workflow and pinned PowerShell from `tanaka456jp/Furusato_nouzei` (no action dispatched). SHA `49a491c4b9c7d5ed061ff6b0d5145b8b9fc47f90`, run `51796014172`, job `160129750718`. Workflow blob `e9660d55cb80751c3922b53cb51fa67f0fbde074`; old gate blob `5e9f23ad331b785d8daf0eb9b851dd96a88dd79c`.

- Job began 14:02:39Z on Dec 25. Step 14 (41 synthetic comparisons) succeeded. Step 15 (routing/eligibility, not the fresh acknowledgment) succeeded 14:20:26–14:20:28Z.
- Step 16 waited 14:20:28–15:32:50Z (72m22s); the log recorded the fallback warning at 14:20:30.9969999Z and cancellation at 15:32:50.4936459Z. Step 17 (Excel functional/tax acceptance) skipped. No proof of a launch or fresh local consent. Job reported completed at 15:33:26Z.
- GET/POST permissions, HTTP 403, actual visible window, the operator's actions, and who or what cancelled are not established by that warning. The generic catch around Post-Notice also covers exceptions unrelated to permissions. Cancellation elapsed time is consistent with the pinned 90-minute job budget but not independent proof of cause. The baseline's polling deadline is not reached by its local modal catch path.

## Exact candidate

Patch SHA-256 `56fd5f9e66fb31637807984c9841ccc52e2f2925f4a86567a2325a3c59a41a37` applied in a fresh isolated tree, zero fuzz, to the two verified official blobs (test original `04609857c5c3ae9a8cafd3339a5aa9799a5fc7f0`). Result gate blob `9d141f3ecf1e21515d3e218d85451b869e5d9ffa`, test blob `cabc0b0c2afd11744cc54ba6504b6c0725a702a3`.

Ten independent Linux structural groups passed: prefix and suffix byte-equivalence to the fixed original; default/focus/Esc NO; no form-level affirmative assignment; only affirmative widget is the YES button; 600000ms timer and post-return cutoff; stopwatch-before-dialog/post-return order; no automatic click/launch/network/security change added inside the dialog; single modal-result source; two PR checks with 30s pause before local return. No workflow changes. Static suite tokens document the intended control flow, not a WinForms simulation.

## Limits and real acceptance gate

The post-return `>= 600000` cutoff rejects even a queued YES when the UI timer fires late. If a Windows UI worker ceases pumping messages, neither its timer nor ShowDialog can force return at 10 minutes. Thus a hard wall-clock cancellation guarantee is **not** established; making that guarantee requires an independently enforced timeout with tested cancellation/cleanup, separately reviewed. The PR check after the 30s pause remains a point-in-time check, not an atomic check-and-execute guarantee.

Before adopting as a real Windows behavior fix, obtain authorized PC① evidence for unattended expiry, default Enter, Esc, close, explicit YES before cutoff, late input, PR movement during the warning period, and no reader launch on refusal/timeout. Keep Apex One active. No supplied customer documents, PC access, EXE, Runner, Actions, GitHub writes, or external delegates were used by D. The incident was not rerun.
