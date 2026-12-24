# R8: avoid unnecessary HOLD when unknown under-23 age cannot change relief
2026-12-24 JST 11:35 scheduled Furu development; fixed parent 12df3a961a258a963879d3b779b1f66b69852f9b, main 7c502c997c2851f50398a9a2df831156c8b3ae51, PR9 draft 4c911faf1b23d28625535a249ec526272535d027. No actual customer slip, Excel or Windows, deployment or workflow invocation. Prior V4 PDF/PR9 R2 results not repeated.

## Cause and safety
The old reviewed_family_details raised MORTGAGE_FAMILY_DEDUCTION_REVIEW for any nonzero new ordinary life premium when a general dependent exists and the under-23 flag is unknown in R8. The unknown age can matter, but not always. Existing confirmed_life_deductions already distinguishes equal vs different combined amounts; the earlier blanket check prevented that branch from being reached. In actual local manual bridge, a synthetic ordinary general dependent + 10,000 yen new-life premium held despite explicit age flag 0 and 1 giving identical amount and provisional result. This is a false HOLD in calculation, not an assertion about actual eligibility.

The patch retains count limits, flags, contradictory status, year, all source tax reconciliation, source/target and explicit eligibility rules. It compares both existing R8 national/resident aggregate insurance outcomes; only equality permits proceeding with original unknown flag preserved (not set to 0/1). Unequal or invalid inputs continue to HOLD. No change to statutory tables, tax formula, actual eligibility, or official acceptance. Exact outcomes depend on old/new contracts and other categories, not one premium threshold. At a standalone 20,001 yen the rounded national deductions equal; 20,002 differs. New 10,000 plus old 100,000 differs, while three fully capped categories can make total identical. No inference on actual family status or source/target-year facts.

## Primary official grounds
- NTA, No.1140, https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1140.htm (normal vs under-23, mixed old/new).
- NTA, 令和8年版 源泉徴収のあらまし chapter 4: https://www.nta.go.jp/publication/pamph/gensen/aramashi2026/pdf/04.pdf#page=40
- NTA, R8 insurance deduction form, https://www.nta.go.jp/taxes/tetsuzuki/shinsei/annai/gensen/pdf/2026bun_04_input.pdf (round up fractional yen and total 120,000 cap).
- Kyoto City resident tax, https://www.city.kyoto.lg.jp/gyozai/page/0000028135.html (separate local brackets, overall 70,000).
Only existing 2025/2026 scope; no R9 support inference.

## Fixed candidate
- tools/batch_source_deductions.py old af825648f676663753d373e6800bd0b030805f0e -> feccfeadf24b12c0b23842aba8f93805ba06d2fd
- tools/test_batch_manual_edit.py old 0d99c7424eae63de67bbf15796667c6ac92b3e9d -> 9f0f921655d2a04b8f979c75ff77914936608d8d
- tools/test_automatic_slip_reference.py old 1e49d9ec89a685e77abeed2445dbd512433438ed -> b15127a14f33e6f58da15b9bfb1c5c285cb3592c
- V3 patch SHA256 27cd745d8d5ddec3815dcb78f401c18cee96a9fb613688ed7fb035240cafe9f9, exact cold application --fuzz=0.

Root targeted Linux unittest suite after full dependency staging 109/109 baseline. Two new test functions (15 single-person flag/amount cases inside mixed two-row input, plus two mixed/aggregate cases) both fail on old unmodified product; 112/112 final V3 actual Python (three added functions). All unaffected synthetic neighbors still provisional; unresolved material differences have blank reference amounts, original unknown flag remains blank. Prior setup attempts omitted stashed repo dependencies, were corrected before baseline; no false pass. Test coverage does not prove actual Excel/VBA, PDF reader packaging, Web parity, Windows, actual 11 taxpayers, or independent comprehensive tax liability. Existing approval, distribution HOLD, no external delegation or new costs; internal independent GPT-6.2 Astra Ultra requested, actual backend and shared usage impact unverified.

V1/V2 independent HOLD: small-premium source route could accept G27 numeric-equality impostors (bool True for 1, float 10000.0 for 10000), previously masked by the age HOLD. V3 checks exact int type of G27 before equality in source/target reconcile, preserves missing-zero behavior, and adds actual automatic-source regression of both malformed types. A docstring explicitly distinguishes equal outcomes from proven age. Noninteger G27 no longer produces a reference amount. Do not use V1/V2.

## Final independent D: V3 REVIEWED (synthetic reference scope)
D_oracle.py 9f21da59abca3add46c0f04b9ae6e0409286fc86 and three result JSONs record independent statutory band integration and actual source/bridge paths. 1,800 combinations * ordinary/enhanced = 3,600 national/resident pairs verified. Across 5,400 source/target-year conditions, unnecessary age HOLD 1,208 -> 0, material HOLD 2,272 retained, allowed 1,920 -> 3,128. 72 auto/compact input pairs, 32 manual bridge synthetic persons, 90 invalid count/premium/family/source mismatches still HOLD; final typed-G27 16/16 HOLD vs 16 V1/V2 false references, three legitimate omitted-zero cases retained. Counts overlap; no actual PDF byte extraction or actual persons, no Windows/Excel/Web. Independent scenarios, fixed V3 only. No inference of unknown age.
