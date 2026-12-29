# Test-only reconciliation for reproduced baseline failures

Parent fbf6e2adf90b6b021c1f0b4ee4f526efac47dae7. Product, VBA, tax rules, workflow, Runner, formal and main refs unchanged. Exact tests:
- 7e6d53b550d0aa688a0744b5af823a7fccc838fe (test_withholding_reader.py)
- 8d1873608c73bed03bd076f0e37ee7cff54b2dec (test_native_personal_relief_unavailable.py)
- 1659e98257eacf8535f2f4413f326b47862f6f9a (test_native_font_profile.py).

The broad B2 suite was 129/131; same two issues reproduced at prior e8beb1f4. The old literal double loop assertion is incompatible with earlier checkedAmounts dictionary: one metadata exclusion loop validates raw fields through CheckedSingleBridgeAmount; apply iterates only checkedAmounts. New assertion verifies both stages, not weaker metadata acceptance. D mutation cases 6/6 rejected, static test 1/1.
Under isolated native font search the old test grid intentionally had unembedded CJK names, an independent reason both recipients HOLD after earlier identity witness. The test now preserves both original unembedded-name HOLD cases and adds embedded grid contrast for genuine healthy neighbor. Footer fault remains HOLD; healthy neighbor provisional 34,000 yen; missing-font cases now 64 vs 62. D reran actual 64/64 and independent six spreads/12 logical rows: both missing/embedded names crossed with no/left/right footer injury, exact expected status and warning separation. D LIMITED_REVIEWED, root two prior failed tests now 2/2 PASS (28.711s). No product requirement dropped.

Author now also reports A8 standalone actual 3/3 boundary tests,168 conditions and 4/4 visibility/restoration tests,104 conditions (272 total). Counts overlap across actors and are not added as unique coverage. Root exhaustive final combined run still separately required. Windows, Excel, real 11 slips, tax acceptance, formal integration/release NOT_RUN/HOLD.
