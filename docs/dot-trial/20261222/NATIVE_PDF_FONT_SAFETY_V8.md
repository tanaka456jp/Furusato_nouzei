# Native PDF missing-font safety candidate (2026-12-22 JST)

## Scope and reproduction

Dedicated parent: `0e045c2f37738518c79968b9ac713161739c08f2` (source base `1793f43463fedeeaaf6253b8a698d37d06f7a610`). Original failing CI [run 50774266360](https://github.com/tanaka456jp/Furusato_nouzei/actions/runs/50774266360), job 156684307883, checkout `cf7a5ad55c4e6d701a01a8c94e168d281916f5ee`. The PDF layout audit passed there; the reader test command produced 26 failures and 7 errors (including subtests), not 33 separate test methods. Reproduction on isolated Linux without native fallback fonts reproduces the same 33 records. Normal-font baseline 89/89. Font removal is sufficient to reproduce; CI-host font configuration was not directly inspected.

Approved isolated Linux packages: PyMuPDF 1.26.4, pypdfium2 5.15.2. Wheel hashes independently compared to PyPI official metadata before local installation:
- PyMuPDF: `973a6dda61ebd34040e4df3753bf004b669017663fbbfdaa294d44eceba98de0`
- pypdfium2: `dc31aea5b0fb9fefc9b537a65f4113980b2c40798445736a7e6565bc85161e37`

Python 3.12.16, not CI Python 3.11. Child-only PDFium empty font path proves an unembedded Japanese mark disappears while an embedded synthetic twin survives. No system font installation, global package/configuration modification, customer PDF or values.

## Changes

- Positive generated fixtures embed the bundled CJK font; explicit unembedded negative controls remain unembedded. Existing assertions are not relaxed.
- Missing personal-relief marks and explicit exceptional remarks cannot become silently unmarked. G26 lower inclusion evidence is inspected in its owned region; G46/G47 damaged sign/amount observations cannot be adopted from surviving digits alone. Geometry only vetoes; no missing character, amount or tax is reconstructed.
- Form depth/object count guard holds when bounded traversal cannot prove scope. Only an explicitly exposed, trusted direct rectangular clip permits slot exclusion. Uncertain ownership holds the physical page's logical slips, not unrelated physical pages.
- No schema, tax rate, workbook, VBA, dependency lock, workflow or approval change. Ten Python source/test files only. Exact cumulative patch SHA256 `f7df63ea874f699e14c17a39335688516d290a5401a2874ec03c34499928d0e1`, 72799 bytes; zero-fuzz replay; 63 Python files byte-equal to candidate.

| Local isolated test | Result |
|---|---|
| PDF layout audit self-test | PASS |
| Direct reader suite, normal | 96/96 PASS (96.654 s) |
| Direct reader suite, empty-font process | 96/96 PASS (92.060 s) |
| Additional native G46/G47 and family/life consistency | 44/44 PASS (71.882 s) |

Each reader suite includes the dedicated child profile; nested test runs are not counted as independent extra methods in the totals.

## Independent review (limited)

- G26 lower band: 18 affected conditions held under both font profiles, 68/68 opposite-slot controls maintained, half-open boundary 38/38. Prior scoped review.
- G46/G47, exact pinned libraries: 73 synthetic conditions × two profiles × old v6/new v8 = 292 executions. Incorrect target value adoption 27→0; inappropriate reference limit 28→0. Normal opposite slips 55/55 maintained. Unsigned controls 8/8 unchanged and ASCII minus 6/6 rejected. Conservative normal-to-empty HOLD 2→9, because possible missing ink overlaps amount ownership. Independent summary SHA256 `629c9006bcc744756e950addd2e0952c5ae86afba2b4aa96446002b060cde40d`.
- Deep Form addition, exact pinned libraries: 14 synthetic PDF constructs × two profiles, affected slots 34/34 HOLD with no reference, separate physical pages 28/28 preserved. Real object-count boundary 4095/4096/4097/4608 × single/left/right checked. New false readiness not observed. A visually clipped ordinary-font neighboring slip can be held when PDFium reports no usable clip path; the same source rectangle can be exposed or omitted depending on content. Existing visible-text extraction can also read text outside a clip. Do not infer safe ownership from the apparent bounds or award zero-unnecessary-HOLD acceptance.
- Product blobs: `tools/withholding_reader.py` = `a0535d0a2d280cb2d7f2f81b1b03d2c0e404d30e`; `tools/two_up_withholding.py` = `77fe0ddf24c121ed4871b71e58259e3bad02e671`.

Both independent reviewers gave REVIEWED only for the scoped safety correction. Internal GPT-6.2 Astra/Ultra requested; actual backend and shared quota impact not directly auditable. No Work/Codex external delegation, no PC, no Runner/Actions dispatch, no customer data. No claim of general PDF completeness.

## Next / not accepted

Repeat the actual CI with Python 3.11 and pinned dependency environment through existing approved project-chat workflow after review and safe integration. Excel/VBA/Windows/real 11-person test NOT_RUN, main/PR9 not changed, formal acceptance HOLD, unnecessary HOLD zero not proved. Do not automatically rerun a result-unknown operation. Further improvements should establish source ownership or user-facing reason/resolution rather than weaken the veto condition. Existing numerical tax rules unchanged. Release/distribution remains separately approved.
