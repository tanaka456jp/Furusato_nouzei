# A: mortgage filing — missing applied amount in explicit same-year manual scenario

Base: c66cf3a49b4abead7da486afc307a255193ed4ce. Production path under test:
automatic_slip_reference.make_automatic_reference -> compare_mortgage_modes ->
statutory source-year and target-year reconstruction; no mocks.

Before: in an expressly entered first-year 2026 filing-only scenario with a verified
zero pre-mortgage national tax, an explicit applied mortgage credit of 0 yielded
a provisional filing reference while the same scenario with that applied box absent
yielded a generic mortgage HOLD. Independent withholding reconciliation marked
both source cases MATCH; the discrepancy was the batch wrapper's integer guard.

After: in **2026 entry + source + target**, manual scenario true, positive explicit
integer possible credit, zero pre-credit tax on the salary-only source after truncation
to 1,000-yen units and zero integer final withholding, interpret the absent applied
amount as zero **for the national computation only**. Existing checks on source
reconciliation, occupancy, claim count, donation, family deductions and municipality
remain in force. No mutation to input; no one-stop cap and no verified personal cap.
An explicit non-integer/missing possible amount, or positive pre-credit liability
still cannot be inferred. For prior occupancy the existing handling is unchanged;
this work does not resolve the pre-2026 add-back for a zero national taxable basis.

Synthetic regression at the public Python entry point, 32 conditions:
- 15 equivalent inputs: unrounded taxable difference 0,1,499,998,999 yen x three
  municipality classifications, under the existing ordinary municipality assumption.
- 5 positive national pre-credit cases incl. 1,000/1,001 (zero final tax alone rejected).
- 9 missing/invalid/mismatching credit, count or withheld entries.
- 3 no-expansion guards for prior occupancy or an unconfirmed first-year scenario.
Fictional gross 1,900,000 and modelled salary income 1,160,000; no real persons.
For the illustrative case the filing reference remains 2,000 yen, not a verified
donation ceiling; the one-stop field stays empty. The small amount isn't itself
an independently accepted taxpayer calculation.

Native CPython new tests on original product: 4 methods, 15 failing subtests.
Patched product: 4 new methods + 9 existing batch mortgage + 6 existing filing =
19/19 methods. Logs before.txt and after.txt. Standard library only. No network in
test process; no real taxpayers, Excel, Windows, new Actions or independent review.

Original product Git blob df9476a6eaab93b989a77053aa30144821b24c3a
Revised product Git blob 68f15393f0914c1a3b1ada9db1145d5c0c73863b
New regression Git blob ab19cd9b5cdc21a4f9d3f7fa51d6b971b2f0fb5c

Source context:
- Kyoto City housing credit / entry-year final return and resident ceiling:
  https://www.city.kyoto.lg.jp/gyozai/page/0000027932.html
- MOF FY2026 revision / 2026-onward entry, 5% and 97,500-yen maximum:
  https://www.mof.go.jp/tax_policy/tax_reform/outline/fy2026/08taikou_01.html
