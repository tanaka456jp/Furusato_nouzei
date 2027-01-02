# A / 2027-01-02 19:35 JST / G30 independently printed source contradiction

## Fixed bases (actual GitHub read)
- Dedicated 0a8fa52d49e41cabab96a133d9a2f552f07a162a.
- Formal detached 416185ea41b3615bcd993e1ce6978d73ad4e6ebb.
- PR9-min detached 5f70f3696522294adaae77f26c38d39f0f177d4f.
- Existing relevant reader, batch, editor, automatic and companion local blobs checked individually against these fixed refs. No active PR9, workflow, Actions, or Windows/Excel operation.

## Defect and narrow change
Native coded single-slip G30 is the paid new-life insurance premium. The coded reader ignored independently printed complete `新生命保険料` or `新生命保険料の金額` labels on the same page, including positive or unreadable evidence against missing/zero/different G30. The R7 official withholding form confirms the latter exact field wording: https://www.nta.go.jp/taxes/tetsuzuki/shinsei/annai/hotei/pdf/r07/01.pdf . This is not a tax-law or formula change. A fictional valid ordinary source with otherwise matching G04/G05/G06/G08/G26/G46/G27, G30=0 and `新生命保険料の金額：12,000円` was formerly given a provisional ¥109,000 donation ceiling and retained on two unchanged edit/recalculate passes. The contradictory premium is not evidence of a safe zero.

Minimal change in `tools/withholding_reader.py`: only the existing native coded single-slip pathway runs an exact explicit line-label veto before output. Optional full form label, colon/tab delimiter, supported ordinary/fullwidth digits, comma grouping, optional terminal 円. Matching amount, a genuine blank/only 円, absent coordinate + explicit zero remain neutral; unrelated remark lines untouched. A positive mismatch or unreadable explicit value removes the disputed G30 and adds existing fatal `UNSUPPORTED_G30_UNPARSED_AMOUNT`. No value inferred, supplied or overwritten; OCR, two-up, structured inputs, no-code ordinary label fallback, G27, prior G13/G29/G32/G43 safeguards, tax calculations unchanged. Dedicated VBA already recognizes this warning (fixed blob 837a8290993ca2053519f0e9dc7451f550d05d3f). Formal/min fixed VBA 1c9c18c13755a864287f0107e67b874484eca461 / df3de2d1d946c237219f83ea7bd2179c9c09b46e retain generic B32 UNSUPPORTED_ review gate. This is static inspection only, not a native VBA execution test.

## Candidate files / Git blob hashes
All local candidates: `furu-jan2-1935-a/{dedicated,formal,pr9}-candidate/tools/`.
- Reader old bf4a82260b65ea54468bb56c1b49e8e7ead70bcb / c993ea1631c1be47536c5236c61b2b608eb72c2c / d6cf10e7a67e0e4c8b6c988d28a6a9c1b61660dc; new 9d1a3db1b3b8b902c9c7045da46e43503ec30feb / 29eabcabb4ad809a77d9967a7f650d0a12d06d52 / a816253d2fcf0b84451fa1a058695bde8d5675f3.
- New common `test_native_life_g30_label.py` 67627e3f7168934a62b7b489e79e53e2496a7dc1.
- Existing `test_withholding_reader.py` registered new test via existing loader, old a767f4c2564faf920fdc21fd767bc1a6f3154d19 / 32460bf3ef74b5bf902a52789920cee8feb10150 / 6c635ea12976befb77c9a205eb61680fcb27c98b; new 108f806fdfccb2d83ad6c45ff35a50684e561747 / 374e894404df0ca3146045e75498183f59de3dd0 / 5a77d7ff855acd82a003c7e1a3b86deaf0c1c003.
- No edits to batch/editor/automatic/VBA/workflow/tax master; companion tests restored at exact remote bytes only.

## Actual Linux physical tests (fictional data)
Per lane, two PDFs with 24 R7/24 R8 pages, 48 individual physical single-page PDF copies, read with production PDFium; temporary local original PDF SHA256 unchanged, actual batch bridge TSV and twice actual unchanged editor recalculation. Candidate vs exact old:
- 22/48 previously erroneous PROVISIONAL ¥109,000 → HOLD on initial import AND both unchanged TSV replay stages; all number/filing/report output fields and disputed premium suppressed (66 stage observations). Same 22 separate single-page original reads AUTO_REFERENCE → HOLD.
- 26/48 blank, zero, known positive, consistent and unrelated remark controls identical complete old/new outputs including both TSV replays and single source reading (no new HOLD).
- All three lanes identical actual result JSON: old 87cdc42a53d2434b6587d169575ca64819ae8739, new be716a48a892937327ccdae548adf856913cd4a1.
- Executable comparison `compare_g30.py` e57edf78053636dd2d5f8a72e168358ccca94881; verified differential `DIFFERENTIAL.json` 37824de2f789c0ba3639250bd0965619b0190f01.
- New regression independently runnable via `PYTHONPATH=.../tools python -m unittest test_native_life_g30_label.NativeLifeG30LabelConflict -v`, actual 1/1 PASS each lane. Product source Python byte compilation passed each lane.
- Scope: no legal interpretation, no broad OCR recognition, no proof for free text/damaged labels/two-up/visibility and geometry outside the exact tested grammar, no change to G31–G34 independently printed labels; current G30 source guard requires fresh verified original, not silent adjustment; no personal data, no Windows or Excel/VBA execution, no Runner/Actions, no actual PR writes or remote push by A. Full suite not claimed here. Existing G29 inherited expectation disagreement is separate and not modified. Independent D review requested on fixed candidate.
