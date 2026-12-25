# Native PDF HOLD reason labels v3 (2026-12-22)

Base: 7cf5573653fa12a8f9be5b0a5f5c39f4a362fbe3 (the existing native PDF font safety v8).
Review candidate patch SHA-256: 047bd2120f1413540d693d9f71668759a87527d398a2156eb6bc800e61708b6b (8316 bytes).
This is a display-only change: a fixed allowlist of native reader diagnostic codes identifies the field requiring confirmation in the existing batch output and VBA display. Single field reasons, combined warnings, G26 inner/total review, G46/G47 uncertainty, missing marks, and ambiguous/unavailable Form scope remain HOLD. Unknown diagnostics do not expose arbitrary text. Full EDIT_WARNINGS and existing admission/tax and reference amount logic are unchanged. No customer documents or real amounts.

Fixed source blobs:
- tools/bulk_salary_only.py f991e61c4d562ac0e65c750facac0f5a22a3dc45
- vba/TaxLawUpdater.bas b682f4e38e3d7a5ffe9f12c4898a59dd3190c570
- tools/test_native_hold_reason_labels.py fe485489c09e28ced83588662c7e96f3864df96c

Earlier author verification (18:38–18:41 JST): 39/39 tests (4 new and 35 existing), seven actual synthetic PDF checks using already isolated CI library versions. Independent D review of v3 was REVIEWED for this narrow reason-display scope: 53 rows in each of two font profiles, 106 old/new row pairs identical outside REASON; 19 rows per profile changed reason. 17 actual synthetic PDF rows/profile; other rows were synthetic bridge cases. 5220 allowlist combinations; source-tax/housing priority 27/profile preserved. G26 review leaves limit blank; combined two-up warnings retain MULTIPLE and all EDIT_WARNINGS. VBA mapping reviewed statically only. This is a saved prior reviewed candidate, not a new test run for the 20:32 JST restoration. Patch SHA, exact replay blobs, parent and no overlapping official code change rechecked. Independent reviewer requested GPT-6.2 Astra/Ultra; actual backend/usage unconfirmed. No Work/Codex external delegation. Actual CI Python 3.11, Windows/Excel, customer 11 slips, final tax and formal release remain NOT_RUN/HOLD. No workflow changes, dispatch, merge or distribution. Next: existing project chat reviews fixed commit and runs independent integration/Excel in its approved route; do not duplicate.
