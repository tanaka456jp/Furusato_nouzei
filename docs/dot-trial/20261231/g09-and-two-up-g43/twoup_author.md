# G43: explicit per-panel spouse-income label veto (limited Linux evidence)

No outside system, person, customer slip, Runner, paid service, or GitHub write was used by this author. Files below are uncommitted candidate blobs, not commits.

| track | input two_up | result two_up | source reader containing the shared single-person rule |
|---|---|---|---|
| dedicated | d2e9bf9868939acfd92bc3376d60c1bee3a37643 | d770d316d73193adb96b8aaf9156ade6d2a0d2cd | dfe312169ea1ea9cf0b26a25ea5908a7e6600858 |
| formal cumulative | 386d9d6f6dcb3b91ef714ea47ca16d02cf7ba809 | d82748a560d3c0dd17fa15f165610298351f8404 | ca5754fad7714599c10e2fccc1ead6ce8ecd1f8d |
| minimal | 381b5258208771a7c8f48a66a41f4933af3fec75 | bf88d610e8d13c903fbb94178696b207788547eb | 379fc3ddc6f5715a8c542f0fb7962df12a5dbd8a |

Added regression tools/test_two_up_spouse_label.py: 7221298cc4adf7a96dcc2d9d8445df535290407a. Replicate in each branch with: cd tools && python -m unittest -q test_two_up_spouse_label test_native_spouse_income_label.

Synthetic native PDFium author probes: 5 physical pages (4 spreads + 1 left-only terminal), 9 logical people per branch. Contradictory labels left, right, terminal, absent G43 vs positive, malformed or cut through seam were refused; printed equal, zero without coded amount, blank optional label, or no label did not populate G43. Actual affected/counterpart fields and warning sets compared as well as G43. All three branches passed. Existing native single-person suite (30 cases) passed on each. No customer data; no change in tax, family, identity, year, or G43 eligibility rules.

C's separate 10-page/19-person actual synthetic PDF, initial import and no-edit replay: 7 former synthetic provisional 34,000-yen figures removed; one existing HOLD preserved with discrepancy specifically identified; 11 persons entirely unchanged. Every preexisting warning retained on all 19. Dedicated additional 17 horizontal seam positions: 16 owner-only holds; one ambiguous first-glyph crossing on both sides held, no cross-person amount accepted. V1 cut-label false-admit and V2 lost warning problems corrected in V3. See independent review record for exact limits.

Scope: explicit standalone detectable native label only. No new OCR or unknown-format certification. Empty printed caption alone is not a zero or a reason to reject. No independent verification of displayed content authenticity, real 11 PDFs, Excel, Windows, actual household relationships or tax qualification; these remain NOT_RUN/HOLD. Do not infer spouse income, age, eligibility or deductions from labels or replace the coded amount. Next: project-chat's nonduplicative PC1 acceptance at a pinned source.

Dedicated follow-up regressions: python -m unittest -q test_two_up_recipient_witness test_native_personal_relief, 23/23 passed in 24.981s.
