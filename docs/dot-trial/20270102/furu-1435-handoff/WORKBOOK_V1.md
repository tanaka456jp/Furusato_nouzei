# Batch status summary adoption — 2027-01-02 14:35

Bases dedicated 4eb44c10, formal detached 56e4cfa0, PR9-min 3aec985f. GitHub verified baseline builder blobs 87cecb7c/f470e366/5382591a and tests d970db5d/be3c7a33/be3c7a33, hold visibility95fb2dd0. Prior experimental candidate's exact builder bytes 9ff56202/29cf0b94/f5030a15 are reused; no VBA, tax calculation, tax master, approval or Workflow edits.

The previously saved root physical LibreOffice output exists and matches prior expected cached values in all 11 scenarios (including case-variant HOLD, text ID, orphan status/name, missing/erroneous status). Prior independent separate 22-sheet paired workbook, final-output/short.xlsx, also has all 11 expected tuples (7 corrected, 4 controls unchanged); the same D4/F4/G4/H4 formulas are identical across the three lanes. Earlier timeouts are not passes; final output re-read confirms success. No repeat Calc run on these unchanged formulas.

Updated test_workbook exact F4/H4/G4 formula assertions and earlier stale A3 absolute column references; test_batch_hold_visibility exact F4/G4/H4 plus prior CF, scope, freeze, color, protected-data and raw OOXML assertions preserved. Added test_batch_status_summary regression source from the physically tested prior candidate. Dedicated pre-existing source assert required obsolete fso.MoveFolder. A differential run using fixed previous builder and prior COUNTIF checks (only the already-stale A3 address syntax aligned) reproduces the same MoveFolder failure. Current fixed VBA (837a8290) actually uses ClaimExportStage, nonrecursive cleanup, staged complete-file count+size verification, and same-volume Name rename after final collision veto. Replace obsolete command assertion with stronger exact guard/rename ordering, report-clear ordering, stage ownership and nonrecursive cleanup requirements, without modifying VBA. Formal/min retain their original MoveFolder assertions because those source versions still use that path.

Fixed generic baseline workbook copied from exact GitHub blob fb7bbe9e5412a0d094a028be7f2ea799f632a369 and all referenced read-only dependencies (including original VBA/PS/workflow/taxdata files) recovered and hash matched. Actual Python full workbook build and static/OOXML suite:
- dedicated: 34 existing WorkbookTest + HoldVisibility3 + Summary1 = 38/38 PASS
- formal: 35 + 3 + 1 = 39/39 PASS
- min: 35 + 3 + 1 = 39/39 PASS
Initial dedicated selected 4 PASS/1 known stale assertion FAIL, baseline FAIL confirmed, targeted retry 1 PASS, then full final 38/38. No actual VBA/Windows/Excel calculation run. These are workbook/structure tests, not all project or signed release gates.

Read-count semantics are numeric B rows plus exact canonical status. Numeric ID validity/duplicate/negative/fractional values and name authenticity are expressly not certified. Status summary does not itself alter row HOLD or provisional calculation. Existing row color, approval and output safeguards unchanged. Native Excel/Windows/DPI rendering, user/customer data, Web and formal acceptance NOT_RUN/HOLD.

Candidate paths and blobs:
- tools/build_workbook.py 9ff56202ede167df59ecb988fb2e3a9d0a4ceab4 / 29cf0b94532b710c9be8b77adf7b35749986c3c1 / f5030a1540d6d67112b492751ef6e161eb723173
- tools/test_workbook.py 661601eba9ce54a8abaeca6f60e7e3c45487b3b6 / 2109ee3c4d55397c0f325edf6f252b403a2563f9 / same formal
- tools/test_batch_hold_visibility.py 811cce2e892f51e46ff44c8742889f17f6335744 (common)
- tools/test_batch_status_summary.py 7d2c24e5543ab730a4f4c99dadf45ba9994e9b82 (common).
