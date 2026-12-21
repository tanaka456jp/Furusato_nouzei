# Native withholding PDF: narrow G47 source-reading and pension-remark guards

Base: `4608b2fc3ef118affe597b2c10772ec37f06c330`. This base includes the separate, unchanged zero-national-tax filing work. The candidate contains the two native readers and the synthetic test only; no calculation, Excel, workflow, approval, or release changes.

## Observed problem and scope

- The native statement's G47 is the printed employment-income adjustment; this is not the separate Excel edit-bridge label or the native G73 special-relative field. The single-page reader previously could turn fused, visibly unclear G47 text into an absent optional field. The two-up reader could discard crossing marks with centers outside the amount box. In native synthetic PDFs an untrusted source could then reach a provisional batch result with no G47 warning. No actual taxpayer source or result was used.
- Prior alternatives incorrectly held unrelated text (such as `G47Project` or `G47X31` on separate rows), then relaxed definite malformed numeric tokens on shifted rows. Both are reproduced below; neither workaround should replace the final two-class rule.
- A non-Latin-starting fused suffix (such as digits, signs or question marks), or a single Latin character suggestive of a broken code, is a whole-page **review signal only**. Ordinary multi-character Latin/identifier text belongs to G47 only when independently placed on the same visual glyph row and in the neighboring G46/G47/G48 context. Equal-X code positions do not depend on reading order. If tight glyph bounds are unavailable the wider known word geometry remains conservative. No inferred digit or amount is transferred from a fused word.
- For supported two-up native text, signs/unknown ink crossing the G47 amount-box border can block only their own slip; marks entirely outside, the neighboring cells and a separate trailing portrait are retained. Recognized explicit positive pension amounts in a located remarks field (including yen punctuation and positive man-yen notation) trigger review only. Their value is not transferred to the salary-only calculation.
- G20/G08 malformed or unobserved source-value provenance is a separate unresolved issue. A synthetic provisional calculation is not legal, source, or taxpayer acceptance. Text recognition cannot prove that arbitrary blank-looking source fields carry no image or vector marks.

## Immutable source and tests

| File | Base Git blob | Implemented Git blob |
| --- | --- | --- |
| `tools/withholding_reader.py` | `2ccef53e8b32163fb1c72c56115f381021dd84d3` | `6b722009d7613da29a8d34dca0636135504ffe7e` |
| `tools/two_up_withholding.py` | `3b4cd9e8d1bb49deb3568b1a965305da64f3221e` | `325614ba594a1e147b54c2613acc056773bedd67` |
| `tools/test_native_income_adjustment.py` | new | `d2e09305fe7b3776a980d6fa1c076d78cc161c81` |

Strictly applied and checked against those blobs: cumulative unified-diff SHA-256 `3828cc5054730f8447bbf2a58a7f41bffbe46f28eee8d847603c3f240fb703aa` (44,878 bytes); earlier candidate-to-v4 diff SHA-256 `e0d7e85ee26bdaf0f954074b7101ffae89a205d67c51b0b2a15197696051cd03` (13,311 bytes). The salary-only and separate zero-filing code remains on the pinned base.

- Author Linux runs: 110/110 selected tests, including 19 cases in the native G47 test class; generated PDFs passed through actual local PDFium extraction. Ten tests needing filesystem/VBA were outside this run. Separate synthetic render/extraction matrix: 48 definitely damaged cases held, 36 unrelated rows stayed usable, 15 in-row Latin cases held. Exact glyph overlap was verified in 15 cases (6 lay outside the old midpoint rule). Compared to archived candidates: 12 prior unnecessary holds and 14 genuinely missed holds reproduced before v4.
- Independent D, same exact three blobs and strict cumulative diff, **REVIEWED within this synthetic source-reading scope**: 137 previous contrasts (38 HOLD), all 12 previously unnecessary holds removed, separate 89 new cases (8 old danger cases, 12 large-glyph cases, 54 off-row cases, 15 other cases), 10 neighboring-cell cases and 26 selected mixed/independent tax-A checks. These are separate review groups; they are not an overall Windows result or arithmetically pooled. Real PDFium and generated fixtures only.
- To reproduce the principal class from a locally provisioned checkout: `cd tools && python -B -m unittest test_native_income_adjustment` with the repository's existing PyMuPDF and PDFium dependencies. The tests generate documents in memory. Existing `test_native_personal_relief`, `test_native_basic_amount`, `test_native_g26_included` and `test_native_withholding_remarks` provide neighboring regressions.

**HOLD / NOT_RUN:** customer originals, image OCR acceptance, Excel/VBA operation or interoperability, Windows, runner, and formal PR #9/production acceptance. Source warnings and downstream gates are not relaxed. No update to any formal draft or main, and no Actions were initiated.

Internal setting requested: GPT-6.2 Astra / Ultra. Actual backend selection and shared usage/credit telemetry not observed. No external delegation or extra cost operation performed. Candidate-author read/implementation/local verification elapsed 11:21:14 to 11:25:31 JST; publication is a later distinct step. Pure thinking/work time was not instrumented.
