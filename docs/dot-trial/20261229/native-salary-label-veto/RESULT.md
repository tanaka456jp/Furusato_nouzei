# Native single-slip coded salary amount versus explicit label (2026-12-29)

Actual synthetic native PDFium reproduction: coordinate G04 3,200,000 versus explicit printed labelled salary 3,300,000 accepted previously, batch display provisional 34,000 yen. G05/G06 likewise. Narrow veto of recognized explicitly labelled values on the code-based PDF single-slip path. Never populate missing coordinate amount from the label, never change tax policy/calculation, leave unaffected field and other person/cohort rows intact. No real taxpayer material.

Exact source blobs:
- Dedicated old f015934cbdbb7ec6cff58a59330fb5e71b693240 -> 695e77ca99118d14db1cbedf4764684f62d185dd.
- Formal a79f8c0 old 86cb56b5c075ec1037cca6da56e75876fb0ef782 -> 9832bfe20adc83c610bca3b69581fef130ae1205.
- Shared new tools/test_native_salary_label_veto.py 1556c30171aa7502c6f5449aeb564fc54a85c4d8.
Identical 11-line insertion per base, no unrelated source hunk. Internal GPT-6.2 Astra/Ultra requested implementation and independent reviewers; actual backend/usage not independently verified.
- Author Linux actual PyMuPDF/PDFium 3/3 each base (36-page aggregate: old21 false provisional 34,000→HOLD, 12 valid unchanged, 3 incomplete no fill); prior related 37/37 dedicated.
- Root independent Japanese native PDF matrix 48 cases per new base. Dedicated old24 bad READY, new24 HOLD, 24 normal preserved, all48 field values and other four values exact; formal new same48/48. Root exact authored test3/3 each (not additive).
- D independent actual 27 PDFs with three field status combinations; each old base26 erroneous READY, each new26/26 HOLD and normal1/1; 108 actual PDFium+TSV path comparisons across old/new, reason codes, affected field omission and valid siblings verified. LIMITED_REVIEWED.
- No OCR, unsupported/unrecognized/split/unseparated labels, visual authenticity, 2-up dictionary route, Windows/Excel actual 11 originals, WEB parity or statutory acceptance certified. All previous safety gates unchanged.
- Existing confirmed minimal formal Windows receipt lock fix 9999ae6b12196c9de35983ebcd421a21ac6c8f95; optional two-change combined detached candidate 1bfb997af2dab419779c21039e4b1cc429cdea5a (tree 71f0d40dec165baeb8fcb4325d3578fc40bfd7d8, parent former). Formal ref/PR9 and workflows unchanged. Prior Windows runs cannot certify new product. Coordinate with existing project chat and do not duplicate tests. Dedicated update includes this non-sensitive note only; no costs or external Work/Codex.
