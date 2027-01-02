# Review-only exceptions in native withholding-slip remarks

Fixed isolated parent `41251ec6062f3f74c8e260334ad315a33d49b504`. No official workbook, tax calculation, issue, PR, workflow or production configuration is changed by this checkpoint.

## Root cause and limited fix

The native PDF reader could accept ordinary salary, withholding-tax and deduction values even when a nearby remark disclosed an exceptional condition. The old ordinary path reproduced a reference amount for synthetic notices like the special income adjustment provision and treaty exemption, and the remarks of a known two-up slip needed to stay in their own logical person's slot.

The [NTA 2026 withholding slip instructions, item (18)(ホ)(ル)(ワ)](https://www.nta.go.jp/law/jimu-unei/sonota/261020/pdf/0026009-134-065.pdf#page=2) cover 乙欄, income adjustment and treaty exemption. The [NTA remarks guidance, items (4) and (10)](https://www.nta.go.jp/publication/pamph/hotei/tebikihtml/2-3-30.htm) also gives the young-dependent life-insurance provision and treaty/article notation. Known exact legal references and narrow printed variants can now only veto the automatic path. No amount, note text, eligibility, deduction, residence date, or personal identity is inferred or transferred. The fixed diagnostics are `UNSUPPORTED_WITHHOLDING_REMARKS_REVIEW` and, for explicit evidence when a known single slip's remark heading is absent/ambiguous, `UNSUPPORTED_WITHHOLDING_REMARKS_LAYOUT_REVIEW`.

The recognized landscape grid keeps each half constrained by its own slip bounds. Singular native slips use a local heading and limited adjacent body rows; ambiguous heading cases use only narrow body evidence and never assign it to a field. Real, non-generated digit-to-digit PDF whitespace is retained only in the remarks stream so that a normal boundary between a legal number and a following amount does not look like a different continuing legal number. An unlabeled bare printed `所得金額調整控除額` with no entered amount cannot veto by itself. The existing field/G08/G26/two-tier/relief checks are preserved. This does not validate every layout, hand-written/scan/OCR content, or other shorthand such as a bare （調整） note.

## Evidence

- Linux PyMuPDF-generated PDF, real PDFium and existing bridge paths rerun on the fixed blobs: **34/34 PASS**, no skips (7 new remarks tests, 14 previous G26 tests, 13 previous personal-relief tests). Earlier candidate/baseline defects were reproduced separately, including missing/duplicate headings and a visible whitespace boundary. Existing direct unittest runner collects **84** tests; its old module-only discovery collects **50**; collection is not a pass for all 84 or 50.
- Separate D review matched all four candidate blobs, ran the same 34 fixture cases, and passed **79 independent synthetic logical slips plus 4 mixed-layout controls**. Regular and adjacent person's results remain unchanged; exceptions are held from automatic calculation and no raw note is emitted to the bridge.
- Canonical files `tools/two_up_withholding.py` `a13603261800f7936ee5eecfe9188815f0cbba23`, `tools/withholding_reader.py` `ecdf2cdd62790d8df6152b4443b41cfd9f64f630`, `tools/test_native_withholding_remarks.py` `e6e670bc68dd59551a42783cd9b20e667d72a51c`, and test entry `23f7bedfd2a1ae457bc3c0a95c6ad1aeabea94d3`.
- Actual private slips, real Windows/Excel, OCR, all R8 layouts, and formal PR #9 acceptance: **NOT_RUN**. No external data submission or Work/Codex delegation. Requested internal GPT-6.2 Astra / Ultra; actual backend and quota telemetry unavailable.

Next: keep this PDF branch review separate from the pending tax-integration candidate and obtain the existing PC① Excel approval/evidence for the exact promoted commit. Unknown-layout expansion is a separate investigation.
